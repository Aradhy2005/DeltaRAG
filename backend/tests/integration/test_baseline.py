import subprocess
import sys
from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.analysis.baseline_service import BaselineService
from app.core.config import Settings
from app.ingestion.exceptions import UnknownRepository
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.schemas.documentation import IngestionLimits
from app.schemas.impact import (
    BaselineConfiguration,
    BaselinePreview,
    BaselineRequest,
    ImpactClassification,
)
from app.schemas.semantic_changes import AnalysisLimits

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "create_baseline_demo.py"
REQUEST = BaselineRequest(base_revision="base", head_revision="updated")
ENDPOINT = "/api/v1/repositories/demo/analysis/baseline"


@pytest.fixture(scope="module")
def baseline_demo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    destination = tmp_path_factory.mktemp("baseline") / "fixture"
    subprocess.run(
        [sys.executable, str(SCRIPT), str(destination)],
        check=True,
        capture_output=True,
        timeout=30,
    )
    return destination


def _service(path: Path) -> BaselineService:
    return BaselineService(RepositoryService({"demo": path}))


def test_existing_demo_has_no_forced_semantic_matches(demo: Path) -> None:
    result = _service(demo).analyze("demo", REQUEST)
    assert result.summary.complete and result.summary.structured_changes == 6
    assert result.summary.ingested_chunks == 2
    assert not result.candidates and not result.findings
    assert all(
        change.classification == ImpactClassification.NO_MATCH for change in result.unmatched
    )


def test_all_synthetic_scenarios_and_exact_pinned_provenance(baseline_demo: Path) -> None:
    result = _service(baseline_demo).analyze("demo", REQUEST)
    assert result.summary.complete
    assert result.summary.structured_changes == 3
    assert result.summary.ingested_documents == result.summary.ingested_chunks == 7
    assert result.summary.matched_changes == 3 and result.summary.unmatched_changes == 0
    assert result.summary.candidates == result.summary.unique_affected_documents == 4
    assert result.method_id == "B0" and result.method_version == "1.0.0"
    assert {item.documentation.path for item in result.candidates} == {
        "docs/a-explicit-stale.md",
        "docs/c-updated.md",
        "docs/e-removed.md",
        "docs/f-internal.md",
    }
    assert {item.documentation.path: item.classification for item in result.findings} == {
        "docs/a-explicit-stale.md": ImpactClassification.POTENTIAL_OUTDATED_LITERAL,
        "docs/e-removed.md": ImpactClassification.POTENTIAL_OUTDATED_REFERENCE,
    }

    for candidate in result.candidates:
        chunk = candidate.documentation
        raw = subprocess.check_output(
            ["git", "-C", str(baseline_demo), "show", f"{result.head_sha}:{chunk.path}"],
        ).decode()
        assert chunk.source_content == raw[chunk.start_offset : chunk.end_offset]
        for match in candidate.matched_references:
            assert (
                match.evidence.text == raw[match.evidence.start_offset : match.evidence.end_offset]
            )
            assert match.evidence.commit_sha == result.head_sha
        assert (
            candidate.old_source is not None and candidate.old_source.commit_sha == result.base_sha
        )
        if candidate.new_source is not None:
            assert candidate.new_source.commit_sha == result.head_sha


def test_named_revisions_resolve_once_and_ignore_later_and_worktree_content(
    baseline_demo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    future = baseline_demo / "docs" / "future.md"
    future.write_text("TOKEN_EXPIRY_MINUTES defaults to 60.\n", encoding="utf-8")
    git(baseline_demo, "add", "--all")
    git(baseline_demo, "commit", "--no-gpg-sign", "-m", "Add later synthetic documentation")
    source_doc = baseline_demo / "docs" / "a-explicit-stale.md"
    original = source_doc.read_bytes()
    source_doc.write_bytes(b"Only present in the uncommitted working tree.\n")

    service = _service(baseline_demo)
    resolve = service.repositories.resolve_revision
    resolved = []

    def counted(root: Path, revision: str) -> str:
        resolved.append(revision)
        return resolve(root, revision)

    monkeypatch.setattr(service.repositories, "resolve_revision", counted)
    try:
        result = service.analyze("demo", REQUEST)
        assert resolved == ["base", "updated"]
        assert result.head_sha != git(baseline_demo, "rev-parse", "HEAD")
        assert not any(item.documentation.path == "docs/future.md" for item in result.candidates)
        stale = next(
            item
            for item in result.findings
            if item.documentation.path == "docs/a-explicit-stale.md"
        )
        assert stale.documentation.text == "TOKEN_EXPIRY_MINUTES defaults to 60."
        assert source_doc.read_bytes() == b"Only present in the uncommitted working tree.\n"
    finally:
        source_doc.write_bytes(original)


def test_upstream_limits_and_authorization_are_propagated(baseline_demo: Path) -> None:
    service = _service(baseline_demo)
    with pytest.raises(UnknownRepository):
        service.analyze("missing", REQUEST)
    result = service.analyze(
        "demo",
        BaselineRequest(
            base_revision="base",
            head_revision="updated",
            configuration=BaselineConfiguration(
                analysis=AnalysisLimits(max_files=1),
                ingestion=IngestionLimits(max_documents=1),
            ),
        ),
    )
    assert not result.summary.source_complete and not result.summary.documentation_complete
    assert not result.summary.complete
    assert len(result.warnings) >= 3


def test_baseline_endpoint_validation_opt_in_and_preview(baseline_demo: Path) -> None:
    for settings in (
        Settings(environment="test", repository_api_enabled=False),
        Settings(
            environment="production",
            repository_api_enabled=True,
            repositories={"demo": baseline_demo},
        ),
    ):
        with TestClient(create_app(settings)) as client:
            assert client.post(ENDPOINT, json=REQUEST.model_dump()).status_code == 404

    settings = Settings(
        environment="test", repository_api_enabled=True, repositories={"demo": baseline_demo}
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            ENDPOINT,
            json={
                "base_revision": "base",
                "head_revision": "updated",
                "configuration": {
                    "analysis": {"max_response_bytes": 4096},
                    "ingestion": {"max_response_bytes": 4096},
                    "limits": {"max_response_bytes": 4096},
                },
            },
        )
        assert response.status_code == 200 and len(response.content) <= 4096
        parsed = BaselinePreview.model_validate_json(response.content)
        assert parsed.summary.complete and not parsed.preview_complete
        assert parsed.summary.candidates == 4 and parsed.summary.findings == 2
        assert client.post(ENDPOINT, json={"base_revision": "base"}).status_code == 422
        assert (
            client.post(
                ENDPOINT,
                json={
                    "base_revision": "base",
                    "head_revision": "updated",
                    "configuration": {"limits": {"max_comparisons": 0}},
                },
            ).status_code
            == 422
        )
        assert (
            client.post(
                ENDPOINT.replace("/demo/", "/unknown/"), json=REQUEST.model_dump()
            ).status_code
            == 404
        )
        assert (
            "/api/v1/repositories/{repository_id}/analysis/baseline"
            in client.get("/openapi.json").json()["paths"]
        )
