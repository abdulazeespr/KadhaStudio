"""W2-AC6: the SQL step store behaves like the in-memory one (PRD 9.3)."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from kadha_studio.core.domain import FIXED_USER_ID, StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.hashing import input_hash
from kadha_studio.core.idempotency import run_idempotent
from kadha_studio.db.models import Project
from kadha_studio.db.session import create_session_factory
from kadha_studio.db.step_store import SqlStepStore

Body = Callable[[SqlStepStore, UUID], Awaitable[None]]


def run(url: str, body: Body) -> None:
    async def main() -> None:
        engine = create_async_engine(url)
        sessions = create_session_factory(engine)
        project_id = uuid4()
        async with sessions() as session:
            session.add(Project(id=project_id, user_id=FIXED_USER_ID, title="t"))
            await session.commit()
        try:
            await body(SqlStepStore(sessions), project_id)
        finally:
            await engine.dispose()

    asyncio.run(main())


def test_missing_record_is_none(migrated_url: str) -> None:
    async def body(store: SqlStepStore, project_id: UUID) -> None:
        assert await store.find(project_id, StepName.SCRIPT, "nope") is None

    run(migrated_url, body)


def test_run_once_for_same_inputs_again_for_new_inputs(migrated_url: str) -> None:
    async def body(store: SqlStepStore, project_id: UUID) -> None:
        calls = 0

        async def fn() -> dict[str, Any]:
            nonlocal calls
            calls += 1
            return {"n": calls}

        kwargs = {"project_id": project_id, "step": StepName.SCRIPT, "fn": fn}
        assert await run_idempotent(store, inputs={"a": 1}, **kwargs) == {"n": 1}  # type: ignore[arg-type]
        assert await run_idempotent(store, inputs={"a": 1}, **kwargs) == {"n": 1}  # type: ignore[arg-type]
        assert await run_idempotent(store, inputs={"a": 2}, **kwargs) == {"n": 2}  # type: ignore[arg-type]
        record = await store.find(project_id, StepName.SCRIPT, input_hash({"a": 1}))
        assert record is not None
        assert record.state is StepState.SUCCEEDED
        assert record.attempts == 1
        assert record.finished_at is not None

    run(migrated_url, body)


def test_failed_run_is_recorded_and_retried(migrated_url: str) -> None:
    async def body(store: SqlStepStore, project_id: UUID) -> None:
        attempts = 0

        async def flaky() -> dict[str, Any]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, "down")
            return {"ok": True}

        kwargs = {"project_id": project_id, "step": StepName.RESEARCH, "inputs": {}, "fn": flaky}
        with pytest.raises(KadhaError):
            await run_idempotent(store, **kwargs)  # type: ignore[arg-type]
        failed = await store.find(project_id, StepName.RESEARCH, input_hash({}))
        assert failed is not None
        assert failed.state is StepState.FAILED
        assert failed.error_code == "PROVIDER_UNAVAILABLE"

        assert await run_idempotent(store, **kwargs) == {"ok": True}  # type: ignore[arg-type]
        done = await store.find(project_id, StepName.RESEARCH, input_hash({}))
        assert done is not None
        assert done.state is StepState.SUCCEEDED
        assert done.attempts == 2
        assert done.error_code is None

    run(migrated_url, body)
