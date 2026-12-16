import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def api_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("DELTARAG_ENVIRONMENT", "test")
    monkeypatch.setenv("DELTARAG_REPOSITORY_API_ENABLED", "false")
    monkeypatch.setenv("DELTARAG_CORS_ORIGINS", '["https://frontend.example"]')
    return Settings()


def test_startup_health_info_and_openapi(
    api_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    with (
        caplog.at_level(logging.INFO, logger="uvicorn.error.deltarag"),
        TestClient(create_app(api_settings)) as client,
    ):
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        info = client.get("/api/v1/info")
        assert info.status_code == 200
        assert info.json() == {
            "name": "DeltaRAG",
            "version": __version__,
            "environment": "test",
        }

        schema = client.get("/openapi.json")
        assert schema.status_code == 200
        assert schema.json()["info"]["version"] == __version__
        assert set(schema.json()["paths"]) == {"/api/v1/health", "/api/v1/info"}
        assert client.get("/docs").status_code == 200

    assert [json.loads(record.message)["event"] for record in caplog.records] == [
        "application_started",
        "application_stopped",
    ]


def test_http_errors_preserve_status_and_allow_header(api_settings: Settings) -> None:
    with TestClient(create_app(api_settings)) as client:
        missing = client.get("/api/v1/missing")
        assert missing.status_code == 404
        assert missing.json() == {"error": {"code": "http_error", "message": "Not Found"}}

        method_not_allowed = client.post("/api/v1/info")
        assert method_not_allowed.status_code == 405
        assert method_not_allowed.headers["allow"] == "GET"
        assert method_not_allowed.json()["error"]["code"] == "http_error"


def test_validation_error_does_not_echo_input(api_settings: Settings) -> None:
    app = create_app(api_settings)

    @app.get("/test/validation")
    async def validation(count: int) -> dict[str, int]:
        return {"count": count}

    with TestClient(app) as client:
        response = client.get("/test/validation", params={"count": "private-input"})

    assert response.status_code == 422
    assert response.json() == {
        "error": {"code": "validation_error", "message": "Request validation failed"}
    }


def test_unexpected_error_sanitizes_response_and_logs(
    api_settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    app = create_app(api_settings)

    @app.get("/test/failure")
    async def failure() -> None:
        raise RuntimeError("private-error-detail")

    with TestClient(app) as client:
        response = client.get("/test/failure", headers={"Origin": "https://frontend.example"})

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error"}
    }
    assert response.headers["access-control-allow-origin"] == "https://frontend.example"
    assert json.loads(caplog.records[-1].message) == {
        "event": "request_failed",
        "exception_type": "RuntimeError",
    }
    assert "private-error-detail" not in caplog.text


def test_cors_allows_only_configured_origin(api_settings: Settings) -> None:
    with TestClient(create_app(api_settings)) as client:
        allowed = client.options(
            "/api/v1/health",
            headers={"Origin": "https://frontend.example", "Access-Control-Request-Method": "GET"},
        )
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "https://frontend.example"
        assert "access-control-allow-credentials" not in allowed.headers

        blocked = client.get("/api/v1/health", headers={"Origin": "https://other.example"})
        assert "access-control-allow-origin" not in blocked.headers
