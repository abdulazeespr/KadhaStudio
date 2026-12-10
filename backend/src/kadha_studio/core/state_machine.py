"""Project status state machine (PRD section 9.1, spec W1 section 3.2).

Pure functions over an immutable `ProjectState`. Persistence is the caller's job.
"""

from dataclasses import dataclass, replace

from kadha_studio.core.domain import ProjectStatus, StepName
from kadha_studio.core.errors import ErrorCode, KadhaError

_RANK: dict[ProjectStatus, int] = {
    ProjectStatus.DRAFT: 0,
    ProjectStatus.RESEARCHED: 1,
    ProjectStatus.SCRIPTED: 2,
    ProjectStatus.VOICED: 3,
    ProjectStatus.ASSEMBLED: 4,
    ProjectStatus.RENDERED: 5,
}

REQUIRED_STATUS: dict[StepName, ProjectStatus] = {
    StepName.RESEARCH: ProjectStatus.DRAFT,
    StepName.SCRIPT: ProjectStatus.DRAFT,  # a custom topic skips research
    StepName.VOICEOVER: ProjectStatus.SCRIPTED,
    StepName.ASSETS: ProjectStatus.VOICED,
    StepName.RENDER: ProjectStatus.ASSEMBLED,
}

RESULT_STATUS: dict[StepName, ProjectStatus] = {
    StepName.RESEARCH: ProjectStatus.RESEARCHED,
    StepName.SCRIPT: ProjectStatus.SCRIPTED,
    StepName.VOICEOVER: ProjectStatus.VOICED,
    StepName.ASSETS: ProjectStatus.ASSEMBLED,
    StepName.RENDER: ProjectStatus.RENDERED,
}


@dataclass(frozen=True, slots=True)
class ProjectState:
    status: ProjectStatus = ProjectStatus.DRAFT
    failed_step: StepName | None = None
    error_code: ErrorCode | None = None
    error_message: str | None = None


def rank(status: ProjectStatus) -> int:
    """Position in the happy path. `FAILED` has no rank."""
    if status is ProjectStatus.FAILED:
        raise KadhaError(ErrorCode.INVALID_STATE, "FAILED has no rank")
    return _RANK[status]


def can_run(state: ProjectState, step: StepName) -> bool:
    if state.status is ProjectStatus.FAILED:
        return False
    return rank(state.status) >= rank(REQUIRED_STATUS[step])


def ensure_can_run(state: ProjectState, step: StepName) -> None:
    if not can_run(state, step):
        raise KadhaError(
            ErrorCode.INVALID_STATE,
            f"Step '{step}' cannot run while the project is {state.status}",
            details={"status": state.status.value, "step": step.value},
        )


def step_succeeded(state: ProjectState, step: StepName) -> ProjectState:
    ensure_can_run(state, step)
    target = RESULT_STATUS[step]
    if step is StepName.RESEARCH and rank(state.status) > rank(target):
        target = state.status  # research never moves a project backwards
    return ProjectState(status=target)


def step_failed(state: ProjectState, step: StepName, code: ErrorCode, message: str) -> ProjectState:
    return ProjectState(
        status=ProjectStatus.FAILED, failed_step=step, error_code=code, error_message=message
    )


def retry(state: ProjectState) -> ProjectState:
    """Leave FAILED so the failed step can run again."""
    if state.status is not ProjectStatus.FAILED or state.failed_step is None:
        raise KadhaError(
            ErrorCode.INVALID_STATE,
            "Only a failed project can be retried",
            details={"status": state.status.value},
        )
    resumed = REQUIRED_STATUS[state.failed_step]
    return replace(state, status=resumed, error_code=None, error_message=None)


def script_edited(state: ProjectState) -> ProjectState:
    """An edit after voiceover invalidates voiceover, assets and render.

    A failure in one of those later steps is cleared too: the edit replaces the input that
    failed, so the project is `SCRIPTED` again (ADR 0003). Other failures stay.
    """
    if state.status is ProjectStatus.FAILED:
        if state.failed_step is not None and rank(RESULT_STATUS[state.failed_step]) > rank(
            ProjectStatus.SCRIPTED
        ):
            return ProjectState(status=ProjectStatus.SCRIPTED)
        return state
    if rank(state.status) > rank(ProjectStatus.SCRIPTED):
        return ProjectState(status=ProjectStatus.SCRIPTED)
    return state


def asset_selected(state: ProjectState) -> ProjectState:
    """Swapping a scene's footage changes the render input (AST-2, spec W5 3.4.4).

    A rendered video is out of date, so `RENDERED` goes back to `ASSEMBLED`. A failed render
    is cleared the same way, since the swap may be the fix. Other states stay.
    """
    if state.status is ProjectStatus.RENDERED:
        return ProjectState(status=ProjectStatus.ASSEMBLED)
    if state.status is ProjectStatus.FAILED and state.failed_step is StepName.RENDER:
        return ProjectState(status=ProjectStatus.ASSEMBLED)
    return state
