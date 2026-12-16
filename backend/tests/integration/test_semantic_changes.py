from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.changes.semantic_change_service import SemanticChangeService
from app.core.config import Settings
from app.ingestion.exceptions import UnknownRepository
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.schemas.semantic_changes import (
    AnalysisIssueCode,
    AnalysisLimits,
    AnalysisOrigin,
    DiffAssociation,
    EvidenceAvailability,
    FileAnalysisStatus,
    SemanticAnalysisPreview,
    SemanticAnalysisRequest,
)
from app.schemas.semantic_changes import (
    ChangeCategory as Category,
)

REQUEST = SemanticAnalysisRequest(base_revision="base", head_revision="updated")
ENDPOINT = "/api/v1/repositories/demo/changes/analyze"


def _service(root: Path) -> SemanticChangeService:
    return SemanticChangeService(RepositoryService({"demo": root}))


def _commit(root: Path, message: str) -> None:
    git(root, "add", "--all")
    git(root, "commit", "--no-gpg-sign", "-m", message)


@pytest.fixture(scope="module")
def limit_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("analysis-limits")
    git(root, "init", "--template=", "--initial-branch=main")
    (root / "alpha.py").write_bytes(b"X=1\nY=2\n")
    (root / "beta.py").write_bytes(b"Z=3\n")
    _commit(root, "Set initial synthetic values")
    git(root, "tag", "base")
    (root / "alpha.py").write_bytes(b"X=4\nY=5\n")
    (root / "beta.py").write_bytes(b"Z=6\n")
    _commit(root, "Change three synthetic bindings")
    git(root, "tag", "updated")
    return root


def test_demo_exact_constant_rename_and_working_tree_isolation(
    demo: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = _service(demo)
    result = service.analyze("demo", REQUEST)
    assert result.base_sha == git(demo, "rev-parse", "base")
    assert result.head_sha == git(demo, "rev-parse", "updated")
    assert result.summary.complete and result.summary.changed_source_files == 5
    expiry = next(change for change in result.changes if change.symbol == "TOKEN_EXPIRY_MINUTES")
    assert expiry.change_type == Category.CONSTANT_VALUE_CHANGED
    assert expiry.analysis_origin == AnalysisOrigin.PYTHON_AST
    assert (expiry.old_value, expiry.new_value) == (60, 15)
    assert expiry.old_evidence is not None and expiry.new_evidence is not None
    assert expiry.old_evidence.commit_sha == result.base_sha
    assert expiry.new_evidence.commit_sha == result.head_sha
    assert expiry.old_evidence.excerpt == "TOKEN_EXPIRY_MINUTES = 60"
    assert expiry.new_evidence.excerpt == "TOKEN_EXPIRY_MINUTES = 15"
    assert expiry.old_evidence.start_line == expiry.new_evidence.end_line == 1
    assert expiry.diff_association == DiffAssociation.MATCHED
    assert len(expiry.hunks) == 1
    assert expiry.hunks[0].old_changed_line_overlap and expiry.hunks[0].new_changed_line_overlap
    assert expiry.evidence_availability == EvidenceAvailability.BOTH

    rename = next(change for change in result.changes if change.symbol == "message")
    assert rename.change_type == Category.FUNCTION_BODY_CHANGED
    assert rename.old_evidence is not None and rename.old_evidence.path == "src/old_name.py"
    assert rename.new_evidence is not None and rename.new_evidence.path == "src/new_name.py"
    delete = next(change for change in result.changes if change.symbol == "legacy")
    assert delete.change_type == Category.FUNCTION_REMOVED and delete.new_evidence is None
    assert delete.evidence_availability == EvidenceAvailability.OLD_ONLY

    calls = []
    resolve = service.repositories.resolve_revision

    def resolve_once(root: Path, revision: str) -> str:
        calls.append(revision)
        return resolve(root, revision)

    monkeypatch.setattr(service.repositories, "resolve_revision", resolve_once)
    source = demo / "config" / "auth.py"
    source.write_text("TOKEN_EXPIRY_MINUTES = 999\n", encoding="utf-8")
    assert service.analyze("demo", REQUEST) == result
    assert calls == ["base", "updated"]
    assert "999" in source.read_text(encoding="utf-8")


def test_signature_and_class_changes_with_exact_versioned_evidence(demo: Path) -> None:
    file = demo / "example.py"
    file.write_bytes(
        b"class Service(First):\n"
        b"    @classmethod\n"
        b"    async def login(cls, user, /, limit: int = 1, *, strict=None) -> int:\n"
        b'        """Old docs."""\n'
        b"        return limit\n"
    )
    _commit(demo, "Add separately scoped structural fixture")
    base = git(demo, "rev-parse", "HEAD")
    file.write_bytes(
        b"class Service(Second):\n"
        b"    @classmethod\n"
        b"    async def login(cls, user, /, limit: int = 2, *, strict=None) -> str:\n"
        b'        """New docs."""\n'
        b"        return str(limit)\n"
    )
    _commit(demo, "Change signature, class base, docstring and body")
    result = _service(demo).analyze(
        "demo", SemanticAnalysisRequest(base_revision=base, head_revision="HEAD")
    )
    assert result.summary.complete and result.summary.changed_source_files == 1
    assert {change.change_type for change in result.changes} == {
        Category.CLASS_BASE_CHANGED,
        Category.PARAMETER_DEFAULT_CHANGED,
        Category.RETURN_ANNOTATION_CHANGED,
        Category.DOCSTRING_CHANGED,
        Category.FUNCTION_BODY_CHANGED,
    }
    limit = next(
        change
        for change in result.changes
        if change.change_type == Category.PARAMETER_DEFAULT_CHANGED
    )
    assert limit.qualified_name == "Service.login" and limit.parent_scope == "Service"
    assert limit.old_evidence is not None and limit.old_evidence.excerpt == "1"
    assert limit.new_evidence is not None and limit.new_evidence.excerpt == "2"
    assert limit.new_evidence.start_line == 3 and limit.diff_association == DiffAssociation.MATCHED


def test_invalid_python_unsupported_language_and_duplicate_bindings_are_partial(demo: Path) -> None:
    (demo / "broken.py").write_bytes(b"def good(): pass\n")
    (demo / "unrelated.py").write_bytes(b"# Old comment\nVALUE=1\n")
    (demo / "dup.py").write_bytes(b"def name(): pass\ndef name(): pass\nVALUE=1\n")
    _commit(demo, "Prepare partial analysis cases")
    base = git(demo, "rev-parse", "HEAD")
    (demo / "broken.py").write_bytes(b"def broken(:\n")
    (demo / "dup.py").write_bytes(b"def name(): return 1\ndef name(): pass\nVALUE=2\n")
    (demo / "unrelated.py").write_bytes(b"# New comment\nVALUE = 1\n")
    (demo / "unsupported.js").write_bytes(b"function demo() { return 1; }\n")
    (demo / "new.py").write_bytes(b"VALUE=2\n")
    (demo / "bad_encoding.py").write_bytes(b"# coding: latin-1\nX = '\xff'\n")
    _commit(demo, "Add malformed, non-Python and valid edits")
    result = _service(demo).analyze(
        "demo", SemanticAnalysisRequest(base_revision=base, head_revision="HEAD")
    )
    assert not result.summary.complete
    assert result.summary.partial_files == 1 and result.summary.skipped_files == 3
    assert result.summary.unsupported_files == 1 and result.summary.non_structural_files == 1
    files = {file.new_path: file for file in result.files}
    assert files["broken.py"].status == FileAnalysisStatus.SKIPPED
    assert files["broken.py"].issues[0].code == AnalysisIssueCode.INVALID_SYNTAX
    assert files["broken.py"].issues[0].side == "head"
    assert files["unsupported.js"].issues[0].code == AnalysisIssueCode.UNSUPPORTED_LANGUAGE
    assert files["bad_encoding.py"].issues[0].code == AnalysisIssueCode.INVALID_ENCODING
    assert files["dup.py"].issues[0].ambiguous_names == ["name"]
    assert {change.change_type for change in result.changes} == {
        Category.CONSTANT_ADDED,
        Category.CONSTANT_VALUE_CHANGED,
    }


@pytest.mark.parametrize(
    ("limits", "expected"),
    [
        (AnalysisLimits(max_files=1), AnalysisIssueCode.FILE_LIMIT),
        (AnalysisLimits(max_file_bytes=1), AnalysisIssueCode.FILE_SIZE_LIMIT),
        (AnalysisLimits(max_source_bytes=1), AnalysisIssueCode.SOURCE_BYTES_LIMIT),
        (AnalysisLimits(max_ast_nodes=1), AnalysisIssueCode.AST_LIMIT),
        (AnalysisLimits(max_symbols=1), AnalysisIssueCode.SYMBOL_LIMIT),
        (AnalysisLimits(max_changes=1), AnalysisIssueCode.CHANGE_LIMIT),
    ],
)
def test_limits_report_incomplete_without_making_up_evidence(
    limit_repository: Path,
    limits: AnalysisLimits,
    expected: AnalysisIssueCode,
) -> None:
    result = _service(limit_repository).analyze(
        "demo", REQUEST.model_copy(update={"limits": limits})
    )
    assert not result.summary.complete
    assert expected in {issue.code for file in result.files for issue in file.issues}
    assert len(result.changes) <= limits.max_changes


def test_diff_unavailable_keeps_structural_evidence(
    demo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.changes.change_service.MAX_PATCH_BYTES", 1)
    result = _service(demo).analyze("demo", REQUEST)
    change = next(change for change in result.changes if change.symbol == "TOKEN_EXPIRY_MINUTES")
    assert result.summary.complete and change.diff_association == DiffAssociation.UNAVAILABLE
    assert change.old_evidence is not None and change.new_evidence is not None
    assert not change.hunks


def test_opt_in_authorization_and_bounded_preview(demo: Path) -> None:
    with pytest.raises(UnknownRepository):
        _service(demo).analyze("unknown", REQUEST)
    for settings in (
        Settings(environment="test", repository_api_enabled=False),
        Settings(
            environment="production", repository_api_enabled=True, repositories={"demo": demo}
        ),
    ):
        with TestClient(create_app(settings)) as client:
            assert client.post(ENDPOINT, json=REQUEST.model_dump()).status_code == 404

    settings = Settings(
        environment="test", repository_api_enabled=True, repositories={"demo": demo}
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            ENDPOINT,
            json={
                "base_revision": "base",
                "head_revision": "updated",
                "limits": {"max_response_bytes": 4096},
            },
        )
        assert response.status_code == 200 and len(response.content) <= 4096
        body = SemanticAnalysisPreview.model_validate_json(response.content)
        assert body.summary.complete and not body.preview_complete
        assert body.summary.changes > len(body.changes) > 0
        assert client.post(ENDPOINT, json={"base_revision": "base"}).status_code == 422
        assert (
            client.post(
                ENDPOINT,
                json={
                    "base_revision": "base",
                    "head_revision": "updated",
                    "path": str(demo),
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
        openapi = client.get("/openapi.json").json()
        assert "/api/v1/repositories/{repository_id}/changes/analyze" in openapi["paths"]
