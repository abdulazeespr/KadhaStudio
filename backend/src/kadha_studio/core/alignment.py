"""Character-level alignment to word timings (spec W5 3.3.2, PRD section 12 `ElevenLabsTts`).

ElevenLabs returns one start and end time per character. A word is a run of non-space
characters: it starts at its first character's start and ends at its last character's end.
Punctuation stays attached to its word.
"""

from collections.abc import Sequence

from kadha_studio.core.ports import WordTiming


def words_from_characters(
    characters: Sequence[str], starts: Sequence[float], ends: Sequence[float]
) -> list[WordTiming]:
    if not len(characters) == len(starts) == len(ends):
        raise ValueError(
            f"Alignment lengths differ: {len(characters)} characters, "
            f"{len(starts)} starts, {len(ends)} ends"
        )
    words: list[WordTiming] = []
    current: list[str] = []
    start = end = 0.0
    for char, char_start, char_end in zip(characters, starts, ends, strict=True):
        if char.isspace():
            if current:
                words.append(_word(current, start, end))
                current = []
            continue
        if not current:
            start = char_start
        current.append(char)
        end = char_end
    if current:
        words.append(_word(current, start, end))
    return words


def _word(chars: list[str], start: float, end: float) -> WordTiming:
    return WordTiming(word="".join(chars), start_s=round(start, 3), end_s=round(max(start, end), 3))
