from pathlib import Path

import pytest
from conftest import git
from fastapi.testclient import TestClient

from app.analysis import requirement_extraction
from app.analysis.requirement_extraction import RequirementExtractionService
from app.core.config import Settings
from app.ingestion.repository_service import RepositoryService
from app.main import create_app
from app.schemas.requirements import Applicability, ExtractionResult, Issue

PATH = "/api/v1/repositories/demo/analysis/requirements/extract"
MANIFEST = """
[project]
name = "Synthetic-Task"
requires-python = ">=3.10"
dependencies = ["fastapi>=0.115"]
[project.scripts]
task = "task:main"
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"
"""


def commit(root: Path, *files: str) -> str:
    git(root, "add", "--", *files)
    git(root, "commit", "--no-gpg-sign", "-m", "Synthetic extraction fixture")
    return git(root, "rev-parse", "HEAD")


def initialize(root: Path) -> None:
    git(root, "init", "--template=", "--initial-branch=main")


def semantic(result: ExtractionResult) -> list[tuple[str, str, object]]:
    return [
        (item.requirement_id, item.applicability, item.expected_facts)
        for item in result.requirements
    ]


def test_additive_api_works_without_readme_and_ignores_markdown(tmp_path: Path) -> None:
    initialize(tmp_path)
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(MANIFEST, encoding="utf-8")
    (tmp_path / "task.py").write_text(
        "raise RuntimeError('never import synthetic fixture code')\n\ndef main():\n    pass\n",
        encoding="utf-8",
    )
    base = commit(tmp_path, "pyproject.toml", "task.py")
    readme = tmp_path / "README.md"
    revisions = []
    for content in ("", "# Partial", "Requires Python 2; no dependencies."):
        readme.write_text(content, encoding="utf-8")
        revisions.append(commit(tmp_path, "README.md"))
    pyproject.write_text(MANIFEST.replace(">=3.10", ">=3.12"), encoding="utf-8")
    target = commit(tmp_path, "pyproject.toml")
    pyproject.write_text(MANIFEST.replace(">=3.10", ">=3.13"), encoding="utf-8")
    settings = Settings(
        environment="test",
        repository_api_enabled=True,
        repositories={"demo": tmp_path},
    )
    with TestClient(create_app(settings)) as client:
        first = client.post(PATH, json={"revision": base})
        assert first.status_code == 200
        assert first.json() == client.post(PATH, json={"revision": base}).json()
        baseline = ExtractionResult.model_validate(first.json())
        assert baseline.summary.complete
        assert baseline.summary.files_read == 2
        for revision in revisions:
            report = ExtractionResult.model_validate(
                client.post(PATH, json={"revision": revision}).json()
            )
            assert report.commit_sha == revision
            assert semantic(report) == semantic(baseline)
        latest = ExtractionResult.model_validate(
            client.post(PATH, json={"revision": "HEAD"}).json()
        )
        assert latest.commit_sha == target
        for report, sha, expected in ((baseline, base, ">=3.10"), (latest, target, ">=3.12")):
            runtime = next(
                req for req in report.requirements if req.requirement_id == "runtime.python"
            )
            assert runtime.expected_facts[0].constraint == expected
            assert runtime.evidence[0].location == ["project", "requires-python"]
            assert runtime.evidence[0].path == "pyproject.toml"
            assert runtime.evidence[0].commit_sha == sha
            assert runtime.evidence[0].repository_id == "demo"
            static = next(fact for fact in report.facts if fact.fact_id == "cli.task.source")
            assert static.state == "DERIVED"
            assert static.evidence[0].start_line == 3
            assert all(e.commit_sha == sha for fact in report.facts for e in fact.evidence)

        assert client.post(PATH, json={"revision": "missing"}).status_code == 404
        assert client.post(PATH, json={"revision": "--help"}).status_code == 422
        assert client.post(PATH, json={"revision": base, "path": "../../etc"}).status_code == 422
        assert (
            client.post(PATH.replace("/demo/", "/unknown/"), json={"revision": base}).status_code
            == 404
        )
        assert client.get("/api/v1/health").status_code == 200
        paths = client.get("/openapi.json").json()["paths"]
        assert "post" in paths["/api/v1/repositories/{repository_id}/analysis/requirements/extract"]
        assert "post" in paths["/api/v1/repositories/{repository_id}/analysis/verify/claim"]


def test_tracked_link_is_never_followed_and_budget_never_confirms_absence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "core.autocrlf")
    monkeypatch.delenv("GIT_CONFIG_VALUE_0", raising=False)
    initialize(tmp_path)
    (tmp_path / "requirements.txt").write_bytes(
        b"#" * (requirement_extraction.MAX_SOURCE_BYTES + 1)
    )
    (tmp_path / "Pipfile").write_text("[packages]\n", encoding="utf-8")
    (tmp_path / "ignored-secret-source").write_text(
        "IGNORE_THIS_SECRET=synthetic\n", encoding="utf-8"
    )
    git(tmp_path, "add", "--", "requirements.txt", "Pipfile", "ignored-secret-source")
    link_payload = tmp_path / "link-payload"
    link_payload.write_bytes(b"ignored-secret-source")
    oid = git(tmp_path, "hash-object", "-w", "--", link_payload.name)
    link_payload.unlink()
    git(tmp_path, "update-index", "--add", "--cacheinfo", f"120000,{oid},.env.example")
    git(tmp_path, "commit", "--no-gpg-sign", "-m", "Pinned unsafe and oversized sources")
    service = RequirementExtractionService(RepositoryService({"demo": tmp_path}))
    result = service.extract("demo", "HEAD")
    assert not result.summary.complete
    assert result.summary.files_read == 0
    assert {issue.code for issue in result.diagnostics} >= {
        Issue.UNSAFE_SOURCE,
        Issue.FILE_LIMIT,
        Issue.UNSUPPORTED_FORMAT,
    }
    assert all(req.applicability == Applicability.UNKNOWN for req in result.requirements)
    assert "IGNORE_THIS_SECRET" not in result.model_dump_json()
    monkeypatch.setattr(requirement_extraction, "MAX_TREE_ENTRIES", 1)
    limited = service.extract("demo", "HEAD")
    assert Issue.DISCOVERY_LIMIT in [issue.code for issue in limited.diagnostics]
    assert not limited.summary.complete
