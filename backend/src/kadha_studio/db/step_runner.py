"""Runs one pipeline step for a project (spec W2 section 3.1).

Checks the status, runs the step idempotently (PRD 9.3), and moves the project status: forward
on success, to `FAILED` when the failure is final. Shared by the API and the worker.
"""

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadha_studio.core.domain import StepName
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef, run_idempotent
from kadha_studio.core.state_machine import (
    ProjectState,
    ensure_can_run,
    step_failed,
    step_succeeded,
)
from kadha_studio.db.projects import apply_state, get_project, state_of
from kadha_studio.db.step_store import SqlStepStore

log = structlog.get_logger(__name__)

Sessions = async_sessionmaker[AsyncSession]
StepHandler = Callable[[], Awaitable[OutputRef]]


class FinalStepError(Exception):
    """The step failed for good; the project is now `FAILED`. Callers must not retry."""

    def __init__(self, error: KadhaError) -> None:
        super().__init__(f"{error.code.value}: {error.message}")
        self.error = error


def as_kadha_error(exc: Exception) -> KadhaError:
    if isinstance(exc, KadhaError):
        return exc
    return KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, f"{type(exc).__name__}: {exc}")


async def _update_state(
    sessions: Sessions, project_id: UUID, change: Callable[[ProjectState], ProjectState]
) -> ProjectState:
    async with sessions() as session:
        project = await get_project(session, project_id, lock=True)
        new_state = change(state_of(project))
        apply_state(project, new_state)
        await session.commit()
        return new_state


async def check_can_run(sessions: Sessions, project_id: UUID, step: StepName) -> None:
    async with sessions() as session:
        ensure_can_run(state_of(await get_project(session, project_id)), step)


async def run_project_step(
    sessions: Sessions,
    *,
    project_id: UUID,
    step: StepName,
    inputs: Any,
    handler: StepHandler,
    final_attempt: bool,
) -> OutputRef:
    bound = log.bind(project_id=str(project_id), step=step.value)
    await check_can_run(sessions, project_id, step)
    try:
        output = await run_idempotent(
            SqlStepStore(sessions), project_id=project_id, step=step, inputs=inputs, fn=handler
        )
    except Exception as exc:
        error = as_kadha_error(exc)
        if final_attempt or not error.retryable:
            await _update_state(
                sessions,
                project_id,
                lambda state: step_failed(state, step, error.code, error.message[:2000]),
            )
            bound.warning("step_failed", code=error.code.value, final=True)
            raise FinalStepError(error) from exc
        bound.warning("step_failed", code=error.code.value, final=False)
        raise
    await _update_state(sessions, project_id, lambda state: step_succeeded(state, step))
    bound.info("step_succeeded")
    return output
