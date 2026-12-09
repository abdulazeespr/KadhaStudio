"""Idempotent step execution (PRD section 9.3, rule A3).

A step that already succeeded for the same inputs returns its stored output and makes no
provider call. Paid provider calls must happen inside `fn`.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from pydantic import BaseModel

from kadha_studio.core.domain import StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.hashing import input_hash

OutputRef = dict[str, Any]


class StepExecutionRecord(BaseModel):
    project_id: UUID
    step: StepName
    input_hash: str
    state: StepState
    output_ref: OutputRef | None = None
    attempts: int = 0
    error_code: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class StepExecutionStore(Protocol):
    """Persistence for `StepExecution` rows. Unique on (project_id, step, input_hash)."""

    async def find(
        self, project_id: UUID, step: StepName, input_hash: str
    ) -> StepExecutionRecord | None: ...

    async def save(self, record: StepExecutionRecord) -> None: ...


def _now() -> datetime:
    return datetime.now(UTC)


async def run_idempotent(
    store: StepExecutionStore,
    *,
    project_id: UUID,
    step: StepName,
    inputs: Any,
    fn: Callable[[], Awaitable[OutputRef]],
) -> OutputRef:
    digest = input_hash(inputs)
    record = await store.find(project_id, step, digest)
    if record is not None and record.state is StepState.SUCCEEDED:
        return dict(record.output_ref or {})

    previous_attempts = record.attempts if record else 0
    base = record or StepExecutionRecord(
        project_id=project_id, step=step, input_hash=digest, state=StepState.PENDING
    )
    record = base.model_copy(
        update={
            "state": StepState.RUNNING,
            "attempts": previous_attempts + 1,
            "error_code": None,
            "error_message": None,
            "started_at": _now(),
            "finished_at": None,
        }
    )
    await store.save(record)

    try:
        output = await fn()
    except Exception as exc:
        code = exc.code if isinstance(exc, KadhaError) else ErrorCode.PROVIDER_UNAVAILABLE
        await store.save(
            record.model_copy(
                update={
                    "state": StepState.FAILED,
                    "error_code": code.value,
                    "error_message": str(exc)[:2000],
                    "finished_at": _now(),
                }
            )
        )
        raise

    await store.save(
        record.model_copy(
            update={"state": StepState.SUCCEEDED, "output_ref": output, "finished_at": _now()}
        )
    )
    return dict(output)
