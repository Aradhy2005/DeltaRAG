import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from app import __version__
from app.api.errors import handle_http_error, handle_unexpected_error, handle_validation_error
from app.api.repositories import handle_repository_error, repository_router
from app.api.system import system_router
from app.core.config import Settings
from app.ingestion.exceptions import RepositoryError
from app.ingestion.repository_service import RepositoryService
from app.schemas.system import InfoResponse

logger = logging.getLogger("uvicorn.error").getChild("deltarag")


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else Settings()
    info = InfoResponse(name="DeltaRAG", version=__version__, environment=config.environment)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(json.dumps({"event": "application_started", **info.model_dump()}))
        try:
            yield
        finally:
            logger.info(json.dumps({"event": "application_stopped"}))

    app = FastAPI(title=info.name, version=info.version, lifespan=lifespan)
    app.exception_handler(HTTPException)(handle_http_error)
    app.exception_handler(RequestValidationError)(handle_validation_error)
    if config.serves_local_repositories:
        app.exception_handler(RepositoryError)(handle_repository_error)
        app.include_router(
            repository_router(
                RepositoryService(config.repositories),
                embedding_concurrency=config.embedding_concurrency,
                llm=config.llm,
            ),
            prefix="/api/v1",
        )
    app.middleware("http")(handle_unexpected_error)
    if config.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=config.allowed_origins,
            allow_methods=["GET", "POST"] if config.serves_local_repositories else ["GET"],
        )
    app.include_router(system_router(info), prefix="/api/v1")
    return app
