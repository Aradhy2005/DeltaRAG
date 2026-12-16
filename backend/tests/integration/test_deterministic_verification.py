from pathlib import Path

from conftest import git
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.llm import LLMSettings

REPOSITORY = "/api/v1/repositories/facts"


def test_model_disabled_claim_comparison_on_pinned_git_snapshots(tmp_path: Path) -> None:
    repo = tmp_path / "facts"
    repo.mkdir()
    git(repo, "init", "--template=", "--initial-branch=main")
    (repo / "runtime.toml").write_text("[server]\nport = 8000\n", encoding="utf-8")
    (repo / "older.py").write_text("RETRIES = 3\n", encoding="utf-8")
    (repo / "removed.py").write_text("LIMIT = 42\n", encoding="utf-8")
    git(repo, "add", "runtime.toml", "older.py", "removed.py")
    git(repo, "commit", "--no-gpg-sign", "-m", "Synthetic base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "older.py").rename(repo / "newer.py")
    (repo / "removed.py").unlink()
    (repo / "runtime.toml").write_text("[server]\nport = 8080\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "--no-gpg-sign", "-m", "Synthetic target")
    head = git(repo, "rev-parse", "HEAD")
    (repo / "runtime.toml").write_text("[server]\nport = 8000\n", encoding="utf-8")

    settings = Settings(
        environment="test",
        repository_api_enabled=True,
        repositories={"facts": repo},
        llm=LLMSettings(provider="disabled"),
    )
    pair = {"base_revision": base, "head_revision": head}
    with TestClient(create_app(settings)) as client:
        temporal = client.post(
            REPOSITORY + "/analysis/verify", json=pair | {"retrieval_mode": "LEXICAL"}
        )
        assert temporal.status_code == 503
        assert temporal.json()["error"]["code"] == "llm_unavailable"

        endpoint = REPOSITORY + "/analysis/verify/claim"
        configured = {
            "kind": "CONFIGURATION",
            "path": "runtime.toml",
            "selector": "server.port",
            "expected": 8000,
        }
        response = client.post(endpoint, json=pair | {"claim": configured})
        assert response.status_code == 200
        actual = response.json()
        assert actual["transition"] == "NEWLY_CONTRADICTED"
        for key, sha, status in (("base", base, "SUPPORTED"), ("target", head, "CONTRADICTED")):
            result = actual[key]
            assert result["status"] == status
            assert result["commit_sha"] == sha and result["repository_id"] == "facts"
            assert result["evidence"][0]["commit_sha"] == sha
            assert result["evidence"][0]["evidence_type"] == "SOURCE"

        rename = {"kind": "CONSTANT", "path": "newer.py", "selector": "RETRIES", "expected": 3}
        same = client.post(endpoint, json=pair | {"claim": rename})
        assert same.status_code == 200
        assert same.json()["transition"] == "REMAINS_SUPPORTED"
        assert same.json()["base"]["evidence"][0]["path"] == "older.py"
        assert same.json()["target"]["evidence"][0]["path"] == "newer.py"

        removed = {"kind": "CONSTANT", "path": "removed.py", "selector": "LIMIT", "expected": 42}
        missing = client.post(endpoint, json=pair | {"claim": removed})
        assert missing.status_code == 200
        assert missing.json()["transition"] == "CURRENT_SUPPORT_UNKNOWN"
        assert missing.json()["target"]["uncertainty"] == "MISSING_FILE"
        assert missing.json()["target"]["evidence"] == []

        invalid = client.post(endpoint, json=pair | {"head_revision": "missing", "claim": rename})
        assert (
            invalid.status_code == 404 and invalid.json()["error"]["code"] == "revision_not_found"
        )
        traversal = client.post(endpoint, json=pair | {"claim": rename | {"path": "../newer.py"}})
        assert traversal.status_code == 422
        assert (
            "/api/v1/repositories/{repository_id}/analysis/verify/claim"
            in (client.get("/openapi.json").json()["paths"])
        )
