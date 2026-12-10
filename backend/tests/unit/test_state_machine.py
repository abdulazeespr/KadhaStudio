"""W1-AC6: the state machine table in spec W1 section 3.2."""

from dataclasses import replace

import pytest

from kadha_studio.core.domain import ProjectStatus as S
from kadha_studio.core.domain import StepName as Step
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.state_machine import (
    ProjectState,
    asset_selected,
    can_run,
    retry,
    script_edited,
    step_failed,
    step_succeeded,
)

HAPPY_PATH = [
    (Step.RESEARCH, S.DRAFT, S.RESEARCHED),
    (Step.SCRIPT, S.RESEARCHED, S.SCRIPTED),
    (Step.VOICEOVER, S.SCRIPTED, S.VOICED),
    (Step.ASSETS, S.VOICED, S.ASSEMBLED),
    (Step.RENDER, S.ASSEMBLED, S.RENDERED),
]


@pytest.mark.parametrize(("step", "before", "after"), HAPPY_PATH)
def test_happy_path_transitions(step: Step, before: S, after: S) -> None:
    assert step_succeeded(ProjectState(status=before), step).status is after


def test_full_happy_path_from_draft() -> None:
    state = ProjectState()
    for step, _, after in HAPPY_PATH:
        state = step_succeeded(state, step)
        assert state.status is after


def test_custom_topic_skips_research() -> None:
    assert step_succeeded(ProjectState(status=S.DRAFT), Step.SCRIPT).status is S.SCRIPTED


@pytest.mark.parametrize("status", [S.SCRIPTED, S.VOICED, S.RENDERED])
def test_research_never_moves_backwards(status: S) -> None:
    assert step_succeeded(ProjectState(status=status), Step.RESEARCH).status is status


def test_new_script_after_voiceover_resets_to_scripted() -> None:
    assert step_succeeded(ProjectState(status=S.RENDERED), Step.SCRIPT).status is S.SCRIPTED


@pytest.mark.parametrize(
    ("step", "status"),
    [
        (Step.VOICEOVER, S.DRAFT),
        (Step.VOICEOVER, S.RESEARCHED),
        (Step.ASSETS, S.SCRIPTED),
        (Step.RENDER, S.VOICED),
        (Step.RENDER, S.DRAFT),
    ],
)
def test_step_cannot_run_too_early(step: Step, status: S) -> None:
    state = ProjectState(status=status)
    assert not can_run(state, step)
    with pytest.raises(KadhaError) as err:
        step_succeeded(state, step)
    assert err.value.code is ErrorCode.INVALID_STATE


@pytest.mark.parametrize("step", list(Step))
def test_no_step_runs_while_failed(step: Step) -> None:
    failed = step_failed(ProjectState(status=S.RENDERED), Step.RENDER, ErrorCode.RENDER_FAILED, "x")
    assert not can_run(failed, step)


@pytest.mark.parametrize("status", [s for s in S if s is not S.FAILED])
def test_any_state_can_fail(status: S) -> None:
    failed = step_failed(
        ProjectState(status=status), Step.VOICEOVER, ErrorCode.PROVIDER_UNAVAILABLE, "503"
    )
    assert failed.status is S.FAILED
    assert failed.failed_step is Step.VOICEOVER
    assert failed.error_code is ErrorCode.PROVIDER_UNAVAILABLE
    assert failed.error_message == "503"


@pytest.mark.parametrize(
    ("step", "resumed"),
    [
        (Step.RESEARCH, S.DRAFT),
        (Step.SCRIPT, S.DRAFT),
        (Step.VOICEOVER, S.SCRIPTED),
        (Step.ASSETS, S.VOICED),
        (Step.RENDER, S.ASSEMBLED),
    ],
)
def test_retry_resumes_from_failed_step(step: Step, resumed: S) -> None:
    failed = step_failed(ProjectState(status=S.SCRIPTED), step, ErrorCode.RENDER_FAILED, "boom")
    state = retry(failed)
    assert state.status is resumed
    assert state.failed_step is step  # kept so the caller knows which event to re-send
    assert state.error_code is None
    assert state.error_message is None
    assert can_run(state, step)


def test_retry_requires_failed() -> None:
    with pytest.raises(KadhaError) as err:
        retry(ProjectState(status=S.SCRIPTED))
    assert err.value.code is ErrorCode.INVALID_STATE


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (S.DRAFT, S.DRAFT),
        (S.RESEARCHED, S.RESEARCHED),
        (S.SCRIPTED, S.SCRIPTED),
        (S.VOICED, S.SCRIPTED),
        (S.ASSEMBLED, S.SCRIPTED),
        (S.RENDERED, S.SCRIPTED),
        (S.FAILED, S.FAILED),
    ],
)
def test_script_edit_invalidates_later_steps(before: S, after: S) -> None:
    assert script_edited(ProjectState(status=before)).status is after


@pytest.mark.parametrize(
    ("failed", "after"),
    [
        (Step.RESEARCH, S.FAILED),
        (Step.SCRIPT, S.FAILED),
        (Step.VOICEOVER, S.SCRIPTED),
        (Step.ASSETS, S.SCRIPTED),
        (Step.RENDER, S.SCRIPTED),
    ],
)
def test_script_edit_clears_a_later_step_failure(failed: Step, after: S) -> None:
    state = step_failed(ProjectState(status=S.VOICED), failed, ErrorCode.RENDER_FAILED, "x")
    edited = script_edited(state)
    assert edited.status is after
    if after is S.SCRIPTED:
        assert edited.error_code is None
        assert edited.failed_step is None


# --- asset_selected (spec W5 3.4.4) ----------------------------------------------------------


def test_asset_selected_moves_rendered_back_to_assembled() -> None:
    assert asset_selected(ProjectState(status=S.RENDERED)) == ProjectState(status=S.ASSEMBLED)
    failed_render = ProjectState(
        status=S.FAILED,
        failed_step=Step.RENDER,
        error_code=ErrorCode.RENDER_FAILED,
        error_message="x",
    )
    assert asset_selected(failed_render) == ProjectState(status=S.ASSEMBLED)
    for status in (S.ASSEMBLED, S.VOICED, S.SCRIPTED):
        assert asset_selected(ProjectState(status=status)) == ProjectState(status=status)
    failed_voice = replace(failed_render, failed_step=Step.VOICEOVER)
    assert asset_selected(failed_voice) == failed_voice
