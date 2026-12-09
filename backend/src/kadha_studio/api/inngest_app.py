"""Inngest client and functions for the light pipeline steps (PRD section 9.2)."""

from collections.abc import Callable
from typing import Any
from uuid import UUID

import inngest

from kadha_studio.api.container import Container
from kadha_studio.api.steps import LIGHT_STEPS, run_step
from kadha_studio.config.settings import Settings
from kadha_studio.core.domain import StepName
from kadha_studio.core.errors import KadhaError
from kadha_studio.core.events import STEP_EVENTS
from kadha_studio.db.step_runner import FinalStepError

API_APP_ID = "kadha-api"
RETRIES = 2  # 3 attempts in all (PRD 9.4)


def build_client(settings: Settings) -> inngest.Inngest:
    return inngest.Inngest(
        app_id=API_APP_ID,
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


def _step_function(
    client: inngest.Inngest, step: StepName, container: Callable[[], Container]
) -> Any:
    @client.create_function(
        fn_id=f"{step.value}-step",
        name=f"Pipeline: {step.value}",
        trigger=inngest.TriggerEvent(event=STEP_EVENTS[step]),
        retries=RETRIES,
    )
    async def function(ctx: inngest.Context) -> Any:
        data = dict(ctx.event.data or {})
        project_id = UUID(str(data["project_id"]))

        async def body() -> dict[str, Any]:
            try:
                return await run_step(
                    container(), step, project_id, data, final_attempt=ctx.attempt >= RETRIES
                )
            except FinalStepError as exc:
                raise inngest.NonRetriableError(str(exc)) from exc
            except KadhaError as exc:
                if not exc.retryable:
                    raise inngest.NonRetriableError(f"{exc.code.value}: {exc.message}") from exc
                raise

        return await ctx.step.run(step.value, body)

    return function


def functions(client: inngest.Inngest, container: Callable[[], Container]) -> list[Any]:
    """Inngest functions served by the API: research, script, voiceover, assets."""
    return [_step_function(client, step, container) for step in LIGHT_STEPS]
