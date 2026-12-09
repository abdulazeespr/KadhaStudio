"""SQL `StepExecutionStore` (PRD section 9.3). Every call commits on its own (spec W2 3.1)."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadha_studio.core.domain import StepName, StepState
from kadha_studio.core.idempotency import StepExecutionRecord
from kadha_studio.db.models import StepExecution


def _to_record(row: StepExecution) -> StepExecutionRecord:
    return StepExecutionRecord(
        project_id=row.project_id,
        step=StepName(row.step),
        input_hash=row.input_hash,
        state=StepState(row.state),
        output_ref=row.output_ref,
        attempts=row.attempts,
        error_code=row.error_code,
        error_message=row.error_message,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


class SqlStepStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def find(
        self, project_id: UUID, step: StepName, input_hash: str
    ) -> StepExecutionRecord | None:
        async with self._sessions() as session:
            row = await session.scalar(
                select(StepExecution).where(
                    StepExecution.project_id == project_id,
                    StepExecution.step == step.value,
                    StepExecution.input_hash == input_hash,
                )
            )
            return _to_record(row) if row else None

    async def save(self, record: StepExecutionRecord) -> None:
        values = {
            "state": record.state.value,
            "output_ref": record.output_ref,
            "attempts": record.attempts,
            "error_code": record.error_code,
            "error_message": record.error_message,
            "started_at": record.started_at,
            "finished_at": record.finished_at,
        }
        statement = (
            insert(StepExecution)
            .values(
                project_id=record.project_id,
                step=record.step.value,
                input_hash=record.input_hash,
                **values,
            )
            .on_conflict_do_update(
                # ON CONFLICT ignores the column's `onupdate`, so set updated_at here.
                index_elements=["project_id", "step", "input_hash"],
                set_={**values, "updated_at": func.now()},
            )
        )
        async with self._sessions() as session:
            await session.execute(statement)
            await session.commit()
