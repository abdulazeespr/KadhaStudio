"""Light pipeline steps that run in the API (PRD section 9.2): research, script, voiceover, assets.

Each step module has `prepare(container, project_id, data) -> (inputs, handler)`. `prepare` only
reads the database; the handler does the provider calls and writes. `run_step` wraps the handler
in the idempotent step runner.
"""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.api.steps import assets, research, script, voiceover
from kadha_studio.core.domain import StepName
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.db.step_runner import StepHandler, check_can_run, run_project_step

Prepare = Callable[[Container, UUID, dict[str, Any]], Awaitable[tuple[Any, StepHandler]]]

LIGHT_STEPS: dict[StepName, Prepare] = {
    StepName.RESEARCH: research.prepare,
    StepName.SCRIPT: script.prepare,
    StepName.VOICEOVER: voiceover.prepare,
    StepName.ASSETS: assets.prepare,
}


async def validate_step(
    container: Container, step: StepName, project_id: UUID, data: dict[str, Any]
) -> None:
    """Raise now (409/404/422) if the step cannot start, instead of failing in the background."""
    await check_can_run(container.sessions, project_id, step)
    await LIGHT_STEPS[step](container, project_id, data)


async def run_step(
    container: Container,
    step: StepName,
    project_id: UUID,
    data: dict[str, Any],
    *,
    final_attempt: bool,
) -> OutputRef:
    await check_can_run(container.sessions, project_id, step)
    inputs, handler = await LIGHT_STEPS[step](container, project_id, data)
    return await run_project_step(
        container.sessions,
        project_id=project_id,
        step=step,
        inputs=inputs,
        handler=handler,
        final_attempt=final_attempt,
    )
