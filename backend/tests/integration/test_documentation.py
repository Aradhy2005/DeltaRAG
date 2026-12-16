from hashlib import sha256
from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.exceptions import UnknownRepository
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.schemas.documentation import (
    ChunkingConfiguration,
    ChunkStrategy,
    DocumentationIngestionPreview,
    DocumentationIngestionRequest,
    IngestionLimits,
    SkipReason,
)


def test_documentation_uses_exact_base_and_head_evidence(
    demo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repositories = RepositoryService({"demo": demo})
    ingestion = DocumentationService(repositories)
    base = ingestion.ingest("demo", DocumentationIngestionRequest(revision="base"))
    head = ingestion.ingest("demo", DocumentationIngestionRequest(revision="updated"))
    [before] = base.chunks
    after = next(chunk for chunk in head.chunks if chunk.path == "docs/authentication.md")
    assert base.commit_sha != head.commit_sha
    assert before.commit_sha == base.commit_sha and after.commit_sha == head.commit_sha
    assert (
        before.content_hash
        == after.content_hash
        == sha256(before.source_content.encode()).hexdigest()
    )
    assert before.location_id == after.location_id
    assert before.chunk_id != after.chunk_id
    assert before.heading_path == ()
    assert (before.start_line, before.end_line) == (1, 1)
    assert before.source_content == "Authentication tokens remain valid for one hour.\n"
    assert before.source_content in before.retrieval_text
    [section] = base.sections
    assert section.source_content == before.source_content and section.ordinal == 1
    assert "docs/release notes.md" not in {chunk.path for chunk in base.chunks}
    assert "docs/release notes.md" in {chunk.path for chunk in head.chunks}
    demodoc = demo / "docs" / "authentication.md"
    demodoc.write_text("Uncommitted version", encoding="utf-8")
    assert ingestion.ingest("demo", DocumentationIngestionRequest(revision="base")) == base
    assert ingestion.ingest("demo", DocumentationIngestionRequest(revision="updated")) == head

    altered_config = ingestion.ingest(
        "demo",
        DocumentationIngestionRequest(
            revision="base",
            strategy=ChunkStrategy.FIXED_SIZE,
        ),
    )
    assert altered_config.chunks[0].chunk_id != before.chunk_id
    assert altered_config.chunks[0].content_hash == before.content_hash
    resized = ingestion.ingest(
        "demo",
        DocumentationIngestionRequest(
            revision="base",
            chunking=ChunkingConfiguration(target_chars=600),
        ),
    )
    assert resized.chunks[0].source_content == before.source_content
    assert resized.chunks[0].chunk_id != before.chunk_id

    git(demo, "branch", "moving", "base")
    original = repositories.resolve_revision
    seen = []

    def move_branch(root: Path, revision: str) -> str:
        seen.append(revision)
        pinned = original(root, revision)
        git(demo, "branch", "-f", "moving", "updated")
        return pinned

    monkeypatch.setattr(repositories, "resolve_revision", move_branch)
    moving = ingestion.ingest("demo", DocumentationIngestionRequest(revision="moving"))
    assert seen == ["moving"] and moving.commit_sha == base.commit_sha
    assert moving.chunks == base.chunks
    assert demodoc.read_text(encoding="utf-8") == "Uncommitted version"


def test_discovers_beyond_first_page_and_reports_unsupported_documents(demo: Path) -> None:
    (demo / "README").write_bytes(b"Root README\n")
    (demo / "docs" / "nested").mkdir()
    unicode_doc = "# Développeur\r\n\r\n## Étape\r\n\r\nÉvidence 😊\r\n"
    (demo / "docs" / "nested" / "café.MARKDOWN").write_bytes(unicode_doc.encode())
    (demo / "docs" / "empty.md").touch()
    (demo / "docs" / "binary.md").write_bytes(b"\0data")
    (demo / "docs" / "manual.pdf").write_bytes(b"%PDF")
    (demo / "docs" / "page.html").write_text("<html>ignored</html>", encoding="utf-8")
    (demo / "docs" / "invalid-map.md").write_bytes(b"a\rb")
    (demo / "docs" / "vendor").mkdir()
    (demo / "docs" / "vendor" / "reference.md").write_bytes(b"Vendor text\n")
    (demo / "aaa").mkdir()
    for index in range(225):
        (demo / "aaa" / f"{index:03}.py").touch()
    git(demo, "add", "--all")
    blob = git(demo, "rev-parse", "HEAD:docs/authentication.md")
    head = git(demo, "rev-parse", "HEAD")
    git(demo, "update-index", "--add", "--cacheinfo", f"120000,{blob},docs/link.md")
    git(demo, "update-index", "--add", "--cacheinfo", f"160000,{head},docs/submodule.md")
    git(demo, "commit", "--no-gpg-sign", "-m", "Add documentation discovery fixtures")

    ingestion = DocumentationService(RepositoryService({"demo": demo}))
    result = ingestion.ingest("demo", DocumentationIngestionRequest(revision="HEAD"))
    assert result.summary.discovered_documents == 12
    assert result.summary.processed_documents == 4
    assert result.summary.skipped_documents == 8
    assert result.summary.skip_counts == {
        SkipReason.BINARY_CONTENT: 1,
        SkipReason.EMPTY_DOCUMENT: 1,
        SkipReason.UNSUPPORTED_OBJECT: 2,
        SkipReason.UNSUPPORTED_FORMAT: 2,
        SkipReason.EXCLUDED_DIRECTORY: 1,
        SkipReason.PROVENANCE_UNAVAILABLE: 1,
    }
    assert not result.summary.complete
    assert any(chunk.path == "README" for chunk in result.chunks)
    nested = [chunk for chunk in result.chunks if chunk.path == "docs/nested/café.MARKDOWN"]
    assert [chunk.heading_path for chunk in nested] == [("Développeur",), ("Développeur", "Étape")]
    assert [(chunk.start_line, chunk.end_line) for chunk in nested] == [(1, 2), (3, 5)]
    assert "".join(chunk.source_content for chunk in nested) == unicode_doc
    for chunk in nested:
        assert unicode_doc[chunk.start_offset : chunk.end_offset] == chunk.source_content

    included = ingestion.ingest(
        "demo",
        DocumentationIngestionRequest(
            revision="HEAD",
            excluded_directories=(),
        ),
    )
    assert any(chunk.path == "docs/vendor/reference.md" for chunk in included.chunks)


@pytest.mark.parametrize(
    ("limits", "reason", "processed"),
    [
        (IngestionLimits(max_documents=1), SkipReason.DOCUMENT_LIMIT, 1),
        (IngestionLimits(max_file_bytes=10), SkipReason.FILE_SIZE_LIMIT, 0),
        (IngestionLimits(max_source_bytes=50), SkipReason.SOURCE_BYTES_LIMIT, 1),
        (IngestionLimits(max_chunks=1), SkipReason.CHUNK_LIMIT, 1),
    ],
)
def test_processing_limits_report_incomplete_ingestion(
    demo: Path,
    limits: IngestionLimits,
    reason: SkipReason,
    processed: int,
) -> None:
    result = DocumentationService(RepositoryService({"demo": demo})).ingest(
        "demo",
        DocumentationIngestionRequest(revision="updated", limits=limits),
    )
    assert result.summary.discovered_documents == 2
    assert result.summary.processed_documents == processed
    assert result.summary.skip_counts == {reason: 2 - processed}
    assert not result.summary.complete
    assert len(result.chunks) == result.summary.chunks == processed


def test_oversized_document_is_atomic_under_chunk_limit(demo: Path) -> None:
    (demo / "README.md").write_bytes(b"y" * 500)
    git(demo, "add", "--all")
    git(demo, "commit", "--no-gpg-sign", "-m", "Large document needs several chunks")
    result = DocumentationService(RepositoryService({"demo": demo})).ingest(
        "demo",
        DocumentationIngestionRequest(
            revision="HEAD",
            chunking=ChunkingConfiguration(target_chars=128, max_chars=155, overlap_chars=0),
            limits=IngestionLimits(max_chunks=2),
        ),
    )
    assert result.summary.processed_documents == 2 and not result.summary.complete
    assert result.summary.skip_counts == {SkipReason.CHUNK_LIMIT: 1}
    assert not any(item.path == "README.md" for item in [*result.chunks, *result.sections])


def test_api_preview_respects_bytes_and_preserves_complete_summary(demo: Path) -> None:
    (demo / "docs" / "résumé.md").write_bytes(("😊 Evidence " * 440).encode())
    git(demo, "add", "--all")
    git(demo, "commit", "--no-gpg-sign", "-m", "Long Unicode Markdown for preview")
    with TestClient(
        create_app(
            Settings(
                environment="test",
                repository_api_enabled=True,
                repositories={"demo": demo},
            )
        )
    ) as client:
        path = "/api/v1/repositories/demo/documentation/ingest"
        response = client.post(
            path, json={"revision": "HEAD", "limits": {"max_response_bytes": 4096}}
        )
        assert response.status_code == 200
        assert len(response.content) <= 4096
        body = DocumentationIngestionPreview.model_validate_json(response.content)
        assert body.summary.complete and not body.preview_complete
        assert body.summary.chunks > len(body.chunks) and body.skip_details_complete
        assert body.chunks and body.chunks[0].path == "docs/authentication.md"
        assert (
            "/api/v1/repositories/{repository_id}/documentation/ingest"
            in client.get(
                "/openapi.json",
            ).json()["paths"]
        )
        assert (
            client.post(path, json={"revision": "base", "strategy": "unknown"}).status_code == 422
        )
        assert (
            client.post(
                path,
                json={
                    "revision": "base",
                    "chunking": {"target_chars": 500, "max_chars": 200},
                },
            ).status_code
            == 422
        )
        assert client.post(path, json={"revision": "base", "file": str(demo)}).status_code == 422
        missing = client.post(path.replace("/demo/", "/missing/"), json={"revision": "base"})
        assert (
            missing.status_code == 404 and missing.json()["error"]["code"] == "repository_not_found"
        )


def test_ingestion_requires_authorization_and_opt_in(demo: Path) -> None:
    with pytest.raises(UnknownRepository):
        DocumentationService(RepositoryService({"demo": demo})).ingest(
            str(demo),
            DocumentationIngestionRequest(revision="base"),
        )
    for environment in ("test", "production"):
        settings = Settings(
            environment=environment,
            repository_api_enabled=environment == "production",
            repositories={"demo": demo},
        )
        with TestClient(create_app(settings)) as client:
            assert (
                client.post(
                    "/api/v1/repositories/demo/documentation/ingest",
                    json={"revision": "base"},
                ).status_code
                == 404
            )
