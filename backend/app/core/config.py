from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.providers.llm import LLMSettings
from app.schemas.repository import RepositoryId

type Environment = Literal["development", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DELTARAG_", hide_input_in_errors=True)

    environment: Environment = "development"
    cors_origins: tuple[AnyHttpUrl, ...] = ()
    repository_api_enabled: bool = False
    embedding_concurrency: int = Field(default=1, ge=1, le=4)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    repositories: dict[RepositoryId, Path] = Field(default_factory=dict, repr=False)

    @field_validator("repositories")
    @classmethod
    def validate_repository_paths(cls, repositories: dict[str, Path]) -> dict[str, Path]:
        if any(not path.is_absolute() or ".." in path.parts for path in repositories.values()):
            raise ValueError("Configured repositories require absolute local paths")
        return repositories

    @property
    def serves_local_repositories(self) -> bool:
        return self.repository_api_enabled and self.environment in {"development", "test"}

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: tuple[AnyHttpUrl, ...]) -> tuple[AnyHttpUrl, ...]:
        for origin in origins:
            if (
                "*" in (origin.host or "")
                or origin.path not in (None, "/")
                or origin.username is not None
                or origin.password is not None
                or origin.query is not None
                or origin.fragment is not None
            ):
                raise ValueError("CORS origins must be HTTP(S) origins without user info or paths")
        return origins

    @property
    def allowed_origins(self) -> list[str]:
        origins = []
        for origin in self.cors_origins:
            default_port = 443 if origin.scheme == "https" else 80
            port = f":{origin.port}" if origin.port not in (None, default_port) else ""
            origins.append(f"{origin.scheme}://{origin.host}{port}")
        return origins
