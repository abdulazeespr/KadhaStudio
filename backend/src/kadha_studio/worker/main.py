"""Worker: its own Inngest app for heavy media work (FFmpeg render, PRD RND-2).

Never imports `kadha_studio.api` (rule A1). Run with
`uvicorn kadha_studio.worker.main:create_app --factory --port 8001`.
"""

import shutil
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import inngest
import inngest.fast_api
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from kadha_studio.adapters.factory import build_storage
from kadha_studio.config.logging import configure_logging
from kadha_studio.config.settings import AppEnv, Settings, get_settings
from kadha_studio.core.domain import StepName
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.events import STEP_EVENTS
from kadha_studio.db.session import create_engine, create_session_factory
from kadha_studio.db.step_runner import FinalStepError
from kadha_studio.worker.render import WorkerContainer, run_render

WORKER_APP_ID = "kadha-worker"
RETRIES = 1  # RENDER_FAILED is retried once (PRD 9.4)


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


def functions(client: inngest.Inngest, container: Callable[[], WorkerContainer]) -> list[Any]:
    """Inngest functions served by the worker: render."""

    @client.create_function(
        fn_id="render-step",
        name="Pipeline: render",
        trigger=inngest.TriggerEvent(event=STEP_EVENTS[StepName.RENDER]),
        retries=RETRIES,
    )
    async def render(ctx: inngest.Context) -> Any:
        project_id = UUID(str((ctx.event.data or {})["project_id"]))

        async def body() -> dict[str, Any]:
            try:
                return await run_render(
                    container(), project_id, final_attempt=ctx.attempt >= RETRIES
                )
            except FinalStepError as exc:
                raise inngest.NonRetriableError(str(exc)) from exc
            except KadhaError as exc:
                if not exc.retryable:
                    raise inngest.NonRetriableError(f"{exc.code.value}: {exc.message}") from exc
                raise

        return await ctx.step.run(StepName.RENDER.value, body)

    return [render]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.app_env is not AppEnv.LOCAL)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings.database_url) if settings.database_url else None
        app.state.container = (
            WorkerContainer(
                settings=settings,
                sessions=create_session_factory(engine),
                storage=build_storage(settings),
            )
            if engine is not None
            else None
        )
        try:
            yield
        finally:
            if engine is not None:
                await engine.dispose()

    app = FastAPI(
        title="Kadha Studio Worker",
        version="0.0.1",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.container = None

    @app.get("/health")
    async def health() -> JSONResponse:
        ffmpeg = shutil.which("ffmpeg") is not None
        return JSONResponse(
            status_code=200 if ffmpeg else 503,
            content={"status": "ok" if ffmpeg else "unavailable", "checks": {"ffmpeg": ffmpeg}},
        )

    def container() -> WorkerContainer:
        current: WorkerContainer | None = app.state.container
        if current is None:
            raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "DATABASE_URL is not configured")
        return current

    client = build_client(settings)
    inngest.fast_api.serve(app, client, functions(client, container))
    return app
