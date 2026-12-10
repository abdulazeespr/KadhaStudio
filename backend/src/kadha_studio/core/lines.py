"""Scene lines (ADR 0005 §4, spec W5 3.1).

A scene's spoken text is a list of lines, each with a speaker: `narrator` or a character id.
A Single scene has exactly one narrator line; `narration` is the line texts joined with spaces.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

NARRATOR = "narrator"
MAX_LINES = 6
MAX_LINE_CHARS = 2000


class Line(BaseModel):
    model_config = ConfigDict(frozen=True)

    speaker: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=MAX_LINE_CHARS)


def single_line(text: str) -> tuple[Line, ...]:
    """The one narrator line of a Single scene."""
    return (Line(speaker=NARRATOR, text=text.strip()),)


def narration_of(lines: Iterable[Line | Mapping[str, Any]]) -> str:
    """The line texts joined with spaces (what the API calls `narration`)."""
    texts = (line.text if isinstance(line, Line) else str(line["text"]) for line in lines)
    return " ".join(t.strip() for t in texts if t.strip())


def lines_from_json(raw: Sequence[Mapping[str, Any]]) -> tuple[Line, ...]:
    return tuple(Line.model_validate(item) for item in raw)


def lines_to_json(lines: Iterable[Line]) -> list[dict[str, Any]]:
    return [line.model_dump() for line in lines]


def single_problems(lines: Sequence[Line]) -> list[str]:
    """Why `lines` cannot belong to a Single scene; empty when they can."""
    if len(lines) != 1:
        return [f"A Single scene has exactly one line, not {len(lines)}"]
    problems: list[str] = []
    if lines[0].speaker != NARRATOR:
        problems.append(f"A Single scene's line is spoken by {NARRATOR!r}")
    if not lines[0].text.strip():
        problems.append("A line cannot be empty")
    return problems
