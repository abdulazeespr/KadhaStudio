"""OPS-4: GET /health checks database and storage (spec W1 section 3.5)."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

log = structlog.get_logger(__name__)

CHECK_TIMEOUT_S = 3.0
PROBE_KEY = "health/probe"

Check = Callable[[], Awaitable[None]]
CheckResult = Literal["ok", "error"]


@dataclass(frozen=True, slots=True)
class HealthChecks:
    database: Check
    storage: Check


class HealthResponse(BaseModel):
    status: Literal["ok", "unavailable"]
    checks: dict[str, CheckResult]


async def _run(name: str, check: Check) -> CheckResult:
    try:
        await asyncio.wait_for(check(), timeout=CHECK_TIMEOUT_S)
    except Exception as exc:
        # Log the type and message only; never echo details to the client (NFR-4).
        log.warning("health_check_failed", check=name, error=type(exc).__name__, reason=str(exc))
        return "error"
    return "ok"


router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
    operation_id="getHealth",
)
async def health(request: Request) -> JSONResponse:
    checks: HealthChecks = request.app.state.health_checks
    database, storage = await asyncio.gather(
        _run("database", checks.database), _run("storage", checks.storage)
    )
    results: dict[str, CheckResult] = {"database": database, "storage": storage}
    healthy = all(v == "ok" for v in results.values())
    body = HealthResponse(status="ok" if healthy else "unavailable", checks=results)
    return JSONResponse(status_code=200 if healthy else 503, content=body.model_dump())
