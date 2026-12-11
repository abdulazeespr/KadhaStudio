"""Scene voice assembly (VOX-7, spec W5 3.2.6). Pure functions, no I/O.

Each line of a scene is synthesized on its own. The scene's audio is the lines in order with
a 0.15 s gap between them. Word timings move into scene time and carry their speaker, so
captions can color dialogue by speaker (CAP-5). The renderer joins the audio files.
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from kadha_studio.core.hashing import input_hash
from kadha_studio.core.ports import WordTiming

LINE_GAP_S = 0.15


class LineAudio(BaseModel):
    """One synthesized line, with timings relative to the line's own start."""

    model_config = ConfigDict(frozen=True)

    speaker: str
    duration_s: float
    word_timings: list[WordTiming]


class PlacedLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    line_index: int
    speaker: str
    start_s: float
    duration_s: float


class SpeakerWord(BaseModel):
    model_config = ConfigDict(frozen=True)

    word: str
    start_s: float
    end_s: float
    speaker: str


class SceneVoice(BaseModel):
    model_config = ConfigDict(frozen=True)

    lines: list[PlacedLine]
    words: list[SpeakerWord]
    duration_s: float


def assemble_scene(lines: Sequence[LineAudio], gap_s: float = LINE_GAP_S) -> SceneVoice:
    """Place `lines` one after another with `gap_s` between them, in scene time."""
    placed: list[PlacedLine] = []
    words: list[SpeakerWord] = []
    cursor = 0.0
    for index, line in enumerate(lines):
        if index:
            cursor += gap_s
        placed.append(
            PlacedLine(
                line_index=index,
                speaker=line.speaker,
                start_s=round(cursor, 3),
                duration_s=line.duration_s,
            )
        )
        words.extend(
            SpeakerWord(
                word=t.word,
                start_s=round(cursor + t.start_s, 3),
                end_s=round(cursor + t.end_s, 3),
                speaker=line.speaker,
            )
            for t in line.word_timings
        )
        cursor += line.duration_s
    return SceneVoice(lines=placed, words=words, duration_s=round(cursor, 3))


def even_timings(text: str, duration_s: float) -> list[WordTiming]:
    """Spread the words of `text` evenly over `duration_s` (used when a provider gives none)."""
    words = text.split()
    if not words or duration_s <= 0:
        return []
    step = duration_s / len(words)
    return [
        WordTiming(word=w, start_s=round(i * step, 3), end_s=round((i + 1) * step, 3))
        for i, w in enumerate(words)
    ]


TIMING_TOLERANCE_S = 0.05


def timings_valid(timings: Sequence[WordTiming], duration_s: float) -> bool:
    """VOX-6: at least one word, `0 <= start <= end`, starts never go back, inside the audio."""
    if not timings:
        return False
    previous_start = 0.0
    for t in timings:
        if t.start_s < previous_start or t.start_s > t.end_s:
            return False
        previous_start = t.start_s
    return timings[-1].end_s <= duration_s + TIMING_TOLERANCE_S


def checked_timings(
    timings: Sequence[WordTiming], text: str, duration_s: float
) -> tuple[list[WordTiming], bool]:
    """Timings to use and whether they are estimated (VOX-6, spec W6 4.1)."""
    if timings_valid(timings, duration_s):
        return list(timings), False
    return even_timings(text, duration_s), True


def voice_text_hash(text: str, language: str, requested_model: str) -> str:
    """Cache key part for one line (VOX-2, spec W5 3.2.3).

    Uses the requested model, not the one used after a fallback, so a fallen-back line is
    still found on the next run and the rejected model is not tried again.
    """
    return input_hash({"text": text, "language": language, "model": requested_model})


def audio_parts(
    lines: Sequence[tuple[str, LineAudio]], scene_duration_s: float, gap_s: float = LINE_GAP_S
) -> list[tuple[str, float]]:
    """A scene's voice track as consecutive (storage key, length) parts (VOX-7).

    Each line runs until the next line starts (its audio plus the gap); the last line runs to
    the end of the scene. Padding or trimming every part to its length places each line where
    `assemble_scene` says it starts, so the audio and the word timings agree.
    """
    if not lines:
        return []
    placed = assemble_scene([line for _, line in lines], gap_s).lines
    starts = [p.start_s for p in placed] + [max(scene_duration_s, placed[-1].start_s)]
    return [
        (key, round(starts[i + 1] - starts[i], 3))
        for i, (key, _) in enumerate(lines)
        if starts[i + 1] - starts[i] > 0
    ]
