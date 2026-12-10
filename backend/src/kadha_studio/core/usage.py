"""Daily usage limits (PRD section 15, VOX-3). Pure checks; the database sums the usage."""

from kadha_studio.core.errors import ErrorCode, KadhaError


def check_daily_limit(*, used: float, needed: float, limit: int, what: str) -> None:
    """Raise `QUOTA_EXCEEDED` if `needed` more units would take today's total past `limit`."""
    if needed <= 0 or used + needed <= limit:
        return
    remaining = max(0, int(limit - used))
    raise KadhaError(
        ErrorCode.QUOTA_EXCEEDED,
        f"Daily {what} limit reached: this needs {int(needed)}, {remaining} of {limit} left today",
        details={"limit": limit, "used": int(used), "needed": int(needed), "remaining": remaining},
    )
