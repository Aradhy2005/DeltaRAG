from pathlib import Path

from conftest import git
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.vdrd import RequirementDiffResult

PATH = "/api/v1/repositories/demo/analysis/requirements/diff"
BASE = """[project]
name = "synthetic-console"
requires-python = ">=3.10"
dependencies = ["fastapi>=1"]
[project.scripts]
old = "tool:main"
stable = "tool:main"
[build-system]
requires = ["setuptools>=61"]
build-backend = "setuptools.build_meta"
"""


def _commit(root: Path, message: str, *paths: str) -> str:
    git(root, "add", "--", *paths)
    git(root, "commit", "--no-gpg-sign", "-m", message)
    return git(root, "rev-parse", "HEAD")


def test_no_readme_vdrd_api_evolution_and_pinned_provenance(tmp_path: Path) -> None:
    git(tmp_path, "init", "--template=", "--initial-branch=main")
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text(BASE, encoding="utf-8")
    (tmp_path / "tool.py").write_text("def main():\n    pass\n", encoding="utf-8")
    a = _commit(tmp_path, "Synthetic VDRD base", "pyproject.toml", "tool.py")
    manifest.write_text(
        BASE.replace(">=3.10", ">=3.12").replace("old =", "new ="), encoding="utf-8"
    )
    (tmp_path / ".env.template").write_text(
        "SYNTHETIC_TOKEN=fixture-secret-not-for-output\n", encoding="utf-8"
    )
    b = _commit(tmp_path, "Synthetic VDRD target", "pyproject.toml", ".env.template")
    assert not (tmp_path / "README.md").exists()
    (tmp_path / "README.md").write_text(
        "Markdown alone does not change requirements.", encoding="utf-8"
    )
    c = _commit(tmp_path, "Markdown only", "README.md")
    manifest.write_text(BASE, encoding="utf-8")
    app = create_app(
        Settings(environment="test", repository_api_enabled=True, repositories={"demo": tmp_path})
    )
    with TestClient(app) as client:
        request = {"base_revision": a, "target_revision": b}
        response = client.post(PATH, json=request)
        assert response.status_code == 200
        assert "fixture-secret-not-for-output" not in response.text
        assert str(tmp_path) not in response.text
        assert client.post(PATH, json=request).content == response.content
        report = RequirementDiffResult.model_validate_json(response.content)
        assert report.base.commit_sha == a and report.target.commit_sha == b
        assert report.base.summary.complete and not report.target.summary.complete
        assert (report.counts.added, report.counts.removed, report.counts.modified) == (1, 1, 1)
        assert (report.counts.unchanged, report.counts.unresolved) == (5, 1)
        rows = {r.requirement_id: r for r in report.records}
        assert rows["configuration.env"].uncertainty == "UNKNOWN_APPLICABILITY"
        assert rows["configuration.env"].status == "UNRESOLVED"
        runtime = rows["runtime.python"]
        assert runtime.status == "RESOLVED"
        for side, sha, constraint in ((runtime.base, a, ">=3.10"), (runtime.target, b, ">=3.12")):
            req = side.requirements[0]
            assert req.expected_facts[0].constraint == constraint
            assert req.evidence[0].path == "pyproject.toml" and req.evidence[0].commit_sha == sha
            assert req.evidence[0].location == ["project", "requires-python"]
        assert rows["cli.new"].base.absence_confirmed
        assert rows["cli.old"].target.absence_confirmed
        for left, right in ((b, b), (b, c)):
            same = client.post(PATH, json={"base_revision": left, "target_revision": right}).json()
            assert same["counts"]["unchanged"] == 7 and same["counts"]["unresolved"] == 1
            assert same["counts"]["modified"] == 0
        reverse = client.post(PATH, json={"base_revision": b, "target_revision": a}).json()
        assert reverse["counts"]["added"] == reverse["counts"]["removed"] == 1
        limited = client.post(PATH, json=request | {"max_records": 1}).json()
        assert len(limited["records"]) == 1 and limited["omitted_records"] == 8
        assert limited["counts"] == report.counts.model_dump()
        assert client.post(PATH, json=request | {"max_records": 401}).status_code == 422
        assert client.post(PATH, json=request | {"policy_version": "future"}).status_code == 422
        assert client.post(PATH, json=request | {"target_revision": "missing"}).status_code == 404
        assert client.post(PATH, json=request | {"target_revision": "../unsafe"}).status_code == 422
        assert client.post(PATH.replace("/demo/", "/unknown/"), json=request).status_code == 404
        assert (
            "/api/v1/repositories/{repository_id}/analysis/requirements/diff"
            in client.get("/openapi.json").json()["paths"]
        )
