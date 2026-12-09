"""Per-step states for the status response (spec W2 3.4) and scene timing (PRD 14)."""

import pytest

from kadha_studio.core.domain import ProjectStatus, StepName, StepState
from kadha_studio.core.progress import current_step, step_states
from kadha_studio.core.timing import scene_duration

S, R, P, F = StepState.SUCCEEDED, StepState.RUNNING, StepState.PENDING, StepState.FAILED


def test_no_executions_means_all_pending() -> None:
    states = step_states(ProjectStatus.DRAFT, None, {})
    assert set(states.values()) == {P}
    assert list(states) == list(StepName)


def test_latest_execution_states_are_reported() -> None:
    latest = {StepName.RESEARCH: S, StepName.SCRIPT: S, StepName.VOICEOVER: R}
    states = step_states(ProjectStatus.SCRIPTED, None, latest)
    assert states[StepName.VOICEOVER] is R
    assert current_step(states) is StepName.VOICEOVER


def test_steps_above_the_status_read_as_pending_after_an_edit() -> None:
    # The script was edited after rendering: status moved back to SCRIPTED (PRD 9.1).
    latest = dict.fromkeys(StepName, S)
    states = step_states(ProjectStatus.SCRIPTED, None, latest)
    assert states[StepName.RESEARCH] is S
    assert states[StepName.SCRIPT] is S
    assert states[StepName.VOICEOVER] is P
    assert states[StepName.ASSETS] is P
    assert states[StepName.RENDER] is P
    assert current_step(states) is None


def test_research_stays_succeeded_when_a_custom_topic_skipped_it() -> None:
    states = step_states(ProjectStatus.DRAFT, None, {StepName.RESEARCH: S})
    assert states[StepName.RESEARCH] is S


def test_failed_step_is_marked_failed() -> None:
    latest = {StepName.RESEARCH: S, StepName.SCRIPT: F}
    states = step_states(ProjectStatus.FAILED, StepName.SCRIPT, latest)
    assert states[StepName.SCRIPT] is F
    assert states[StepName.RESEARCH] is S
    assert states[StepName.VOICEOVER] is P


@pytest.mark.parametrize(
    ("voice", "expected"), [(0.0, 2.0), (1.0, 2.0), (1.75, 2.0), (1.8, 2.05), (5.0, 5.25)]
)
def test_scene_duration(voice: float, expected: float) -> None:
    assert scene_duration(voice) == pytest.approx(expected)
