import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import Settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DELTARAG_ENVIRONMENT", raising=False)
    monkeypatch.delenv("DELTARAG_CORS_ORIGINS", raising=False)

    settings = Settings()

    assert settings.environment == "development"
    assert settings.allowed_origins == []


def test_settings_load_environment_and_normalize_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DELTARAG_ENVIRONMENT", "staging")
    monkeypatch.setenv(
        "DELTARAG_CORS_ORIGINS",
        '["https://example.test:443/", "http://localhost:3000", "http://[::1]:3000"]',
    )

    settings = Settings()

    assert settings.environment == "staging"
    assert settings.allowed_origins == [
        "https://example.test",
        "http://localhost:3000",
        "http://[::1]:3000",
    ]


def test_invalid_environment_omits_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DELTARAG_ENVIRONMENT", "unrecognized-value")
    monkeypatch.delenv("DELTARAG_CORS_ORIGINS", raising=False)

    with pytest.raises(ValidationError) as error:
        Settings()

    assert "environment" in str(error.value)
    assert "unrecognized-value" not in str(error.value)


def test_malformed_cors_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DELTARAG_CORS_ORIGINS", "https://example.test")

    with pytest.raises(SettingsError, match="cors_origins"):
        Settings()


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "http://*",
        "https://*.example.test",
        "file:///tmp",
        "https://user@example.test",
        "https://example.test/path",
        "https://example.test/?query=1",
        "https://example.test/#fragment",
    ],
)
def test_rejects_invalid_cors_origins(monkeypatch: pytest.MonkeyPatch, origin: str) -> None:
    monkeypatch.setenv("DELTARAG_CORS_ORIGINS", f'["{origin}"]')
    monkeypatch.setenv("DELTARAG_ENVIRONMENT", "test")

    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(("repository_id", "absolute"), [("demo", False), ("../demo", True)])
def test_rejects_invalid_repository_configuration(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    repository_id: str,
    absolute: bool,
) -> None:
    path = str(tmp_path) if absolute else "relative"
    monkeypatch.setenv("DELTARAG_REPOSITORIES", json.dumps({repository_id: path}))
    with pytest.raises(ValidationError):
        Settings()
