"""Project rows and their mapping to the core state machine."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.core.domain import ProjectStatus, StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.state_machine import ProjectState
from kadha_studio.db.models import Project, Scene, Script, StepExecution


def state_of(project: Project) -> ProjectState:
    return ProjectState(
        status=ProjectStatus(project.status),
        failed_step=StepName(project.failed_step) if project.failed_step else None,
        error_code=ErrorCode(project.error_code) if project.error_code else None,
        error_message=project.error_message,
    )


def apply_state(project: Project, state: ProjectState) -> None:
    project.status = state.status.value
    project.failed_step = state.failed_step.value if state.failed_step else None
    project.error_code = state.error_code.value if state.error_code else None
    project.error_message = state.error_message


async def get_project(session: AsyncSession, project_id: UUID, *, lock: bool = False) -> Project:
    query = select(Project).where(Project.id == project_id)
    if lock:
        query = query.with_for_update()
    project = await session.scalar(query)
    if project is None:
        raise KadhaError(ErrorCode.NOT_FOUND, f"Project {project_id} not found")
    return project


async def latest_script(session: AsyncSession, project_id: UUID) -> Script | None:
    script: Script | None = await session.scalar(
        select(Script)
        .where(Script.project_id == project_id)
        .order_by(Script.version.desc())
        .limit(1)
    )
    return script


async def scenes_of(session: AsyncSession, script_id: UUID) -> list[Scene]:
    rows = await session.scalars(
        select(Scene).where(Scene.script_id == script_id).order_by(Scene.position)
    )
    return list(rows)


async def require_script(session: AsyncSession, project_id: UUID) -> tuple[Script, list[Scene]]:
    script = await latest_script(session, project_id)
    if script is None:
        raise KadhaError(ErrorCode.INVALID_STATE, "The project has no script yet")
    return script, await scenes_of(session, script.id)


async def running_step(session: AsyncSession, project_id: UUID) -> StepName | None:
    """The step whose latest execution is still running, if any."""
    rows = await session.execute(
        select(StepExecution.step, StepExecution.state)
        .where(StepExecution.project_id == project_id)
        .order_by(StepExecution.updated_at.desc())
    )
    latest: dict[str, str] = {}
    for step, state in rows:
        latest.setdefault(step, state)
    return next(
        (StepName(step) for step, state in latest.items() if state == StepState.RUNNING.value),
        None,
    )


async def ensure_editable(session: AsyncSession, project_id: UUID) -> None:
    """Script edits wait for running steps, which read the script (ADR 0003)."""
    step = await running_step(session, project_id)
    if step is not None:
        raise KadhaError(
            ErrorCode.INVALID_STATE,
            f"Wait for the {step.value} step to finish before editing",
            details={"running_step": step.value},
        )
