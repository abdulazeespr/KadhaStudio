"""In-memory `StepExecutionStore` for tests. The SQL store lands in week 2."""

from uuid import UUID

from kadha_studio.core.domain import StepName
from kadha_studio.core.idempotency import StepExecutionRecord


class InMemoryStepStore:
    def __init__(self) -> None:
        self.records: dict[tuple[UUID, StepName, str], StepExecutionRecord] = {}

    async def find(
        self, project_id: UUID, step: StepName, input_hash: str
    ) -> StepExecutionRecord | None:
        return self.records.get((project_id, step, input_hash))

    async def save(self, record: StepExecutionRecord) -> None:
        self.records[(record.project_id, record.step, record.input_hash)] = record
