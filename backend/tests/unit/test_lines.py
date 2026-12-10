"""Scene line helpers (spec W5 3.1, ADR 0005 §4)."""

import pytest
from pydantic import ValidationError

from kadha_studio.core.lines import (
    NARRATOR,
    Line,
    lines_from_json,
    lines_to_json,
    narration_of,
    single_line,
    single_problems,
)


def test_single_line_is_one_stripped_narrator_line() -> None:
    assert single_line("  Hello there. ") == (Line(speaker=NARRATOR, text="Hello there."),)


def test_narration_joins_lines_and_dicts() -> None:
    lines = [Line(speaker=NARRATOR, text="One."), Line(speaker="c1", text=" Two. ")]
    assert narration_of(lines) == "One. Two."
    assert narration_of(lines_to_json(lines)) == "One. Two."
    assert narration_of([]) == ""


def test_json_round_trip() -> None:
    lines = (Line(speaker=NARRATOR, text=r"A {brace} and \ backslash 🙂"),)
    assert lines_from_json(lines_to_json(lines)) == lines


def test_single_problems() -> None:
    assert single_problems(single_line("Fine.")) == []
    assert single_problems([]) != []
    assert single_problems(single_line("a") + single_line("b")) != []
    assert single_problems([Line(speaker="c1", text="Hi.")]) != []


def test_line_needs_speaker_and_text() -> None:
    with pytest.raises(ValidationError):
        Line(speaker="", text="Hi.")
    with pytest.raises(ValidationError):
        Line(speaker=NARRATOR, text="")
