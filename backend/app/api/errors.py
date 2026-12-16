import json
import logging
from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

logger = logging.getLogger("uvicorn.error").getChild("deltarag")


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


async def handle_http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    try:
        message = HTTPStatus(exc.status_code).phrase
    except ValueError:
        message = "HTTP request failed"
    response = error_response(exc.status_code, "http_error", message)
    if exc.headers:
        response.headers.update(exc.headers)
    return response


async def handle_validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
    return error_response(422, "validation_error", "Request validation failed")


async def handle_unexpected_error(request: Request, call_next: RequestResponseEndpoint) -> Response:
    try:
        return await call_next(request)
    except Exception as exc:
        logger.error(json.dumps({"event": "request_failed", "exception_type": type(exc).__name__}))
        return error_response(500, "internal_error", "Internal server error")
