"""W1-AC7: identical inputs run once; changed inputs and failed runs run again (PRD 9.3)."""

from uuid import uuid4

import pytest

from kadha_studio.adapters.fakes.step_store import InMemoryStepStore
from kadha_studio.core.domain import StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef, run_idempotent


class Counter:
    def __init__(self, fail_times: int = 0) -> None:
        self.calls = 0
        self.fail_times = fail_times

    async def __call__(self) -> OutputRef:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise KadhaError(ErrorCode.PROVIDER_RATE_LIMITED, "429")
        return {"key": f"out-{self.calls}"}


async def test_same_inputs_run_once() -> None:
    store, fn, pid = InMemoryStepStore(), Counter(), uuid4()
    first = await run_idempotent(
        store, project_id=pid, step=StepName.SCRIPT, inputs={"a": 1}, fn=fn
    )
    again = await run_idempotent(
        store, project_id=pid, step=StepName.SCRIPT, inputs={"a": 1}, fn=fn
    )
    assert fn.calls == 1
    assert first == again == {"key": "out-1"}


async def test_changed_inputs_run_again() -> None:
    store, fn, pid = InMemoryStepStore(), Counter(), uuid4()
    await run_idempotent(store, project_id=pid, step=StepName.SCRIPT, inputs={"a": 1}, fn=fn)
    await run_idempotent(store, project_id=pid, step=StepName.SCRIPT, inputs={"a": 2}, fn=fn)
    assert fn.calls == 2


async def test_scoped_by_project_and_step() -> None:
    store, fn = InMemoryStepStore(), Counter()
    p1, p2 = uuid4(), uuid4()
    await run_idempotent(store, project_id=p1, step=StepName.SCRIPT, inputs={}, fn=fn)
    await run_idempotent(store, project_id=p2, step=StepName.SCRIPT, inputs={}, fn=fn)
    await run_idempotent(store, project_id=p1, step=StepName.RESEARCH, inputs={}, fn=fn)
    assert fn.calls == 3


async def test_failed_run_is_recorded_then_retried() -> None:
    store, fn, pid = InMemoryStepStore(), Counter(fail_times=1), uuid4()
    with pytest.raises(KadhaError):
        await run_idempotent(store, project_id=pid, step=StepName.VOICEOVER, inputs={}, fn=fn)

    (record,) = store.records.values()
    assert record.state is StepState.FAILED
    assert record.error_code == "PROVIDER_RATE_LIMITED"
    assert record.attempts == 1

    out = await run_idempotent(store, project_id=pid, step=StepName.VOICEOVER, inputs={}, fn=fn)
    (record,) = store.records.values()
    assert out == {"key": "out-2"}
    assert record.state is StepState.SUCCEEDED
    assert record.attempts == 2
    assert record.error_code is None
    assert record.finished_at is not None


async def test_unexpected_exception_recorded_as_unavailable() -> None:
    store, pid = InMemoryStepStore(), uuid4()

    async def boom() -> OutputRef:
        raise RuntimeError("network down")

    with pytest.raises(RuntimeError):
        await run_idempotent(store, project_id=pid, step=StepName.ASSETS, inputs={}, fn=boom)
    (record,) = store.records.values()
    assert record.error_code == "PROVIDER_UNAVAILABLE"


async def test_returned_output_is_a_copy() -> None:
    store, fn, pid = InMemoryStepStore(), Counter(), uuid4()
    out = await run_idempotent(store, project_id=pid, step=StepName.SCRIPT, inputs={}, fn=fn)
    out["key"] = "mutated"
    again = await run_idempotent(store, project_id=pid, step=StepName.SCRIPT, inputs={}, fn=fn)
    assert again == {"key": "out-1"}
