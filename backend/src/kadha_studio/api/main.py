"""FastAPI application factory. Run with `uvicorn kadha_studio.api.main:create_app --factory`."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import inngest.fast_api
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from kadha_studio.adapters.factory import Providers, build_providers, build_storage
from kadha_studio.api import assets, health, projects, storyboard, voices
from kadha_studio.api.container import Container
from kadha_studio.api.errors import install_error_handlers
from kadha_studio.api.events import EventSender, InngestEventSender
from kadha_studio.api.inngest_app import build_client, functions
from kadha_studio.config.logging import configure_logging
from kadha_studio.config.settings import AppEnv, Settings, get_settings
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import StorageProvider
from kadha_studio.db.session import create_engine, create_session_factory, ping

API_PREFIX = "/api/v1"


def default_health_checks(app: FastAPI, settings: Settings) -> health.HealthChecks:
    storage: StorageProvider = build_storage(settings)

    async def check_database() -> None:
        engine = getattr(app.state, "engine", None)
        if engine is None:
            raise RuntimeError("DATABASE_URL is not configured")
        await ping(engine)

    async def check_storage() -> None:
        await storage.exists(health.PROBE_KEY)

    return health.HealthChecks(database=check_database, storage=check_storage)


def create_app(
    settings: Settings | None = None,
    *,
    health_checks: health.HealthChecks | None = None,
    events: EventSender | None = None,
    providers: Providers | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.app_env is not AppEnv.LOCAL)
    client = build_client(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = create_engine(settings.database_url) if settings.database_url else None
        app.state.container = (
            Container(
                settings=settings,
                sessions=create_session_factory(app.state.engine),
                providers=providers or build_providers(settings),
                events=events or InngestEventSender(client),
            )
            if app.state.engine is not None
            else None
        )
        try:
            yield
        finally:
            if app.state.engine is not None:
                await app.state.engine.dispose()

    app = FastAPI(
        title="Kadha Studio API",
        version="0.0.1",
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    app.state.health_checks = health_checks or default_health_checks(app, settings)
    app.state.container = None

    # GET /health for container probes (OPS-4) and /api/v1/health for the typed client.
    app.include_router(health.router, include_in_schema=False)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(projects.router, prefix=API_PREFIX)
    app.include_router(storyboard.router, prefix=API_PREFIX)
    app.include_router(voices.router, prefix=API_PREFIX)
    app.include_router(assets.router, prefix=API_PREFIX)

    def container() -> Container:
        current: Container | None = app.state.container
        if current is None:
            raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "DATABASE_URL is not configured")
        return current

    inngest.fast_api.serve(app, client, functions(client, container))
    return app
