"""VOX-6 (W6-AC1): invalid word timings become even ones, flagged as estimated."""

import pytest

from kadha_studio.core.ports import WordTiming
from kadha_studio.core.voice import checked_timings, even_timings, timings_valid


def timings(*words: tuple[str, float, float]) -> list[WordTiming]:
    return [WordTiming(word=w, start_s=s, end_s=e) for w, s, e in words]


VALID = timings(("One", 0.0, 0.4), ("two", 0.4, 0.8), ("three.", 0.9, 1.5))


def test_valid_timings_pass_unchanged() -> None:
    assert checked_timings(VALID, "One two three.", 1.5) == (VALID, False)


def test_a_little_past_the_end_is_tolerated() -> None:
    assert timings_valid(timings(("Hi", 0.0, 1.04)), 1.0)


@pytest.mark.parametrize(
    "bad",
    [
        [],
        timings(("One", 0.5, 0.4)),  # ends before it starts
        timings(("One", -0.1, 0.4)),  # negative
        timings(("One", 0.5, 0.8), ("two", 0.2, 0.6)),  # goes backwards
        timings(("One", 0.0, 0.4), ("two", 0.4, 2.0)),  # past the audio
    ],
)
def test_invalid_timings_are_estimated(bad: list[WordTiming]) -> None:
    result, estimated = checked_timings(bad, "One two three.", 1.5)
    assert estimated
    assert result == even_timings("One two three.", 1.5)
