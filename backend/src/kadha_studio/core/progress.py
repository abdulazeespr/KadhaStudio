"""Per-step state for the status response (PRD section 11, spec W2 section 3.4)."""

from collections.abc import Mapping

from kadha_studio.core.domain import ProjectStatus, StepName, StepState
from kadha_studio.core.state_machine import RESULT_STATUS, rank


def step_states(
    status: ProjectStatus,
    failed_step: StepName | None,
    latest: Mapping[StepName, StepState],
) -> dict[StepName, StepState]:
    """Each step's state from its latest execution and the project status.

    A succeeded step whose result lies above the current status was invalidated by a later
    edit (PRD 9.1), so it reads as pending. Research never invalidates.
    """
    states: dict[StepName, StepState] = {}
    for step in StepName:
        state = latest.get(step, StepState.PENDING)
        if status is ProjectStatus.FAILED:
            if step is failed_step:
                state = StepState.FAILED
        elif (
            state is StepState.SUCCEEDED
            and step is not StepName.RESEARCH
            and rank(status) < rank(RESULT_STATUS[step])
        ):
            state = StepState.PENDING
        states[step] = state
    return states


def current_step(states: Mapping[StepName, StepState]) -> StepName | None:
    return next((step for step in StepName if states.get(step) is StepState.RUNNING), None)
