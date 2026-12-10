"""Test harness: the API with fake providers and an inline event sender (spec W2 3.2).

Events run their step handler at once, inside the request, as the final Inngest attempt
would. Only tests import both `api` and `worker`; the package itself never does (rule A1).
"""

from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from kadha_studio.adapters.factory import Providers
from kadha_studio.adapters.fakes import FakeLlm, FakeSearch, FakeStock, FakeStorage, FakeTts
from kadha_studio.api.container import Container
from kadha_studio.api.health import HealthChecks
from kadha_studio.api.main import create_app
from kadha_studio.api.steps import LIGHT_STEPS, run_step
from kadha_studio.config.settings import Settings
from kadha_studio.core.domain import StepName
from kadha_studio.core.events import STEP_EVENTS

Handler = Callable[[dict[str, Any]], Awaitable[Any]]


@dataclass
class InlineEvents:
    handlers: dict[str, Handler] = field(default_factory=dict)
    sent: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)

    async def send(self, name: str, data: dict[str, Any]) -> None:
        self.sent.append((name, data))
        handler = self.handlers.get(name)
        if handler is None:
            return
        try:
            await handler(data)
        except Exception as exc:  # Inngest would record the failed run; the request succeeds.
            self.errors.append(exc)


@dataclass
class Harness:
    client: TestClient
    app: FastAPI
    events: InlineEvents
    providers: Providers
    settings: Settings

    @property
    def container(self) -> Container:
        container: Container = self.app.state.container
        return container


def fake_providers(storage_dir: Path, *, llm: FakeLlm | None = None) -> Providers:
    return Providers(
        llm=llm or FakeLlm(),
        search=FakeSearch(),
        tts=FakeTts(),
        stock=FakeStock(),
        storage=FakeStorage(storage_dir),
    )


async def _ok() -> None:
    return None


def _light_handler(container: Container, step: StepName) -> Handler:
    async def handle(data: dict[str, Any]) -> Any:
        return await run_step(
            container, step, UUID(str(data["project_id"])), data, final_attempt=True
        )

    return handle


@contextmanager
def api_harness(
    database_url: str,
    storage_dir: Path,
    *,
    providers: Providers | None = None,
    **settings_overrides: Any,
) -> Iterator[Harness]:
    # Tests share one database, so usage from other tests counts towards today's limits.
    # The limit is high unless a test sets its own.
    values: dict[str, Any] = {"daily_tts_character_limit": 10_000_000} | settings_overrides
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=database_url,
        local_storage_dir=storage_dir,
        **values,
    )
    providers = providers or fake_providers(storage_dir)
    events = InlineEvents()
    app = create_app(
        settings,
        health_checks=HealthChecks(database=_ok, storage=_ok),
        events=events,
        providers=providers,
    )
    with TestClient(app) as client:
        container: Container = app.state.container
        for step in LIGHT_STEPS:
            events.handlers[STEP_EVENTS[step]] = _light_handler(container, step)
        yield Harness(client, app, events, providers, settings)
