"""Daily limit check (VOX-3) and the UTC day boundary."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.usage import check_daily_limit
from kadha_studio.core.voice import voice_text_hash
from kadha_studio.db.usage import start_of_day


@pytest.mark.parametrize(("used", "needed"), [(0, 100), (90, 10), (500, 0)])
def test_within_the_limit_passes(used: float, needed: float) -> None:
    check_daily_limit(used=used, needed=needed, limit=100, what="voice character")


def test_over_the_limit_is_quota_exceeded_with_details() -> None:
    with pytest.raises(KadhaError) as caught:
        check_daily_limit(used=90, needed=11, limit=100, what="voice character")
    error = caught.value
    assert error.code is ErrorCode.QUOTA_EXCEEDED
    assert not error.retryable
    assert error.details == {"limit": 100, "used": 90, "needed": 11, "remaining": 10}
    assert "10 of 100 left" in error.message


def test_start_of_day_is_utc_midnight() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    local = datetime(2026, 12, 11, 2, 0, tzinfo=ist)  # still 10 Dec in UTC
    assert start_of_day(local) == datetime(2026, 12, 10, tzinfo=UTC)


def test_text_hash_depends_on_text_language_and_requested_model() -> None:
    base = voice_text_hash("Hello.", "en", "eleven_v4")
    assert base == voice_text_hash("Hello.", "en", "eleven_v4")
    assert base != voice_text_hash("Hello!", "en", "eleven_v4")
    assert base != voice_text_hash("Hello.", "ml", "eleven_v4")
    assert base != voice_text_hash("Hello.", "en", "eleven_multilingual_v2")
