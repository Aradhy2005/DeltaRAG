from fastapi import APIRouter

from app.schemas.system import HealthResponse, InfoResponse


def system_router(info: InfoResponse) -> APIRouter:
    router = APIRouter(tags=["system"])

    @router.get("/health", summary="Check API liveness")
    async def health() -> HealthResponse:
        return HealthResponse()

    @router.get("/info", summary="Get public API metadata")
    async def application_info() -> InfoResponse:
        return info

    return router
