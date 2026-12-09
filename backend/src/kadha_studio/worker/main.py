"""Worker: its own Inngest app for heavy media work (FFmpeg render, PRD RND-2).

Never imports `kadha_studio.api` (rule A1). Run with
`uvicorn kadha_studio.worker.main:create_app --factory --port 8001`.
"""

import shutil
from typing import Any

import inngest
import inngest.fast_api
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from kadha_studio.config.logging import configure_logging
from kadha_studio.config.settings import AppEnv, Settings, get_settings

WORKER_APP_ID = "kadha-worker"


def build_client(settings: Settings) -> inngest.Inngest:
    return inngest.Inngest(
        app_id=WORKER_APP_ID,
        is_production=not settings.inngest_dev,
        event_key=(
            settings.inngest_event_key.get_secret_value() if settings.inngest_event_key else None
        ),
        signing_key=(
            settings.inngest_signing_key.get_secret_value()
            if settings.inngest_signing_key
            else None
        ),
    )


def functions() -> list[Any]:
    """Inngest functions served by the worker: render (week 2+)."""
    return []


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.app_env is not AppEnv.LOCAL)
    app = FastAPI(title="Kadha Studio Worker", version="0.0.1", docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health() -> JSONResponse:
        ffmpeg = shutil.which("ffmpeg") is not None
        return JSONResponse(
            status_code=200 if ffmpeg else 503,
            content={"status": "ok" if ffmpeg else "unavailable", "checks": {"ffmpeg": ffmpeg}},
        )

    inngest.fast_api.serve(app, build_client(settings), functions())
    return app
