"""Character alignment to word timings (W5-AC9).

Update the golden file after an intended change:
`UPDATE_SNAPSHOTS=1 uv run pytest tests/unit/test_alignment.py`.
"""

import json
import os
from pathlib import Path

import pytest

from kadha_studio.core.alignment import words_from_characters
from kadha_studio.core.ports import WordTiming

GOLDEN = Path(__file__).parent / "snapshots" / "alignment" / "punctuation_and_spaces.json"


def evenly(text: str, step: float = 0.05) -> tuple[list[str], list[float], list[float]]:
    chars = list(text)
    return chars, [i * step for i in range(len(chars))], [(i + 1) * step for i in range(len(chars))]


def test_golden_punctuation_and_spaces() -> None:
    text = "  Hello,  world! It's 3 o'clock —\tsee?\n🙂 "
    words = words_from_characters(*evenly(text))
    actual = json.dumps([w.model_dump() for w in words], indent=2, ensure_ascii=False) + "\n"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(actual, encoding="utf-8")
    assert GOLDEN.exists(), f"No golden file {GOLDEN.name}; run with UPDATE_SNAPSHOTS=1"
    assert actual == GOLDEN.read_text(encoding="utf-8")


def test_words_keep_text_and_order() -> None:
    words = words_from_characters(*evenly("Hi, there."))
    assert words == [
        WordTiming(word="Hi,", start_s=0.0, end_s=0.15),
        WordTiming(word="there.", start_s=0.2, end_s=0.5),
    ]


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_empty_or_blank_alignment_has_no_words(text: str) -> None:
    assert words_from_characters(*evenly(text)) == []


def test_mismatched_lengths_raise() -> None:
    with pytest.raises(ValueError, match="lengths differ"):
        words_from_characters(["a", "b"], [0.0], [0.1, 0.2])


def test_end_never_before_start() -> None:
    (word,) = words_from_characters(["a", "b"], [0.5, 0.6], [0.4, 0.45])
    assert word.end_s >= word.start_s
