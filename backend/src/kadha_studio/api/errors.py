"""Error envelope (PRD section 11): {"error": {"code", "message", "details"}}."""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kadha_studio.core.errors import ErrorCode, KadhaError

log = structlog.get_logger(__name__)

HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.QUOTA_EXCEEDED: 429,
    ErrorCode.INVALID_STATE: 409,
    ErrorCode.NOT_FOUND: 404,
}
DEFAULT_STATUS = 502


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str
    details: dict[str, Any] = {}


class ErrorEnvelope(BaseModel):
    error: ErrorBody


def error_response(
    code: ErrorCode, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    body = ErrorEnvelope(error=ErrorBody(code=code, message=message, details=details or {}))
    return JSONResponse(
        status_code=HTTP_STATUS.get(code, DEFAULT_STATUS), content=body.model_dump(mode="json")
    )


async def _kadha_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, KadhaError)
    log.warning("request_failed", code=exc.code.value, message=exc.message)
    return error_response(exc.code, exc.message, exc.details)


async def _validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    errors = [
        {"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")}
        for e in exc.errors()
    ]
    return error_response(ErrorCode.VALIDATION_ERROR, "Invalid request", {"errors": errors})


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(KadhaError, _kadha_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
