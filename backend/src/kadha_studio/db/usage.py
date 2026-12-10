"""Usage records and today's totals (PRD section 8 `UsageRecord`, VOX-3)."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.core.domain import UnitType
from kadha_studio.db.models import UsageRecord

TTS_OPERATION = "tts.synthesize"


def start_of_day(now: datetime | None = None) -> datetime:
    """Midnight UTC of `now` (the daily limits reset then)."""
    now = now or datetime.now(UTC)
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


async def used_today(
    session: AsyncSession, *, operation: str, unit_type: UnitType, now: datetime | None = None
) -> float:
    total = await session.scalar(
        select(func.coalesce(func.sum(UsageRecord.units), 0.0)).where(
            UsageRecord.operation == operation,
            UsageRecord.unit_type == unit_type.value,
            UsageRecord.created_at >= start_of_day(now),
        )
    )
    return float(total or 0.0)


def usage_record(
    *, project_id: UUID, provider: str, operation: str, units: float, unit_type: UnitType
) -> UsageRecord:
    return UsageRecord(
        project_id=project_id,
        provider=provider,
        operation=operation,
        units=units,
        unit_type=unit_type.value,
    )
