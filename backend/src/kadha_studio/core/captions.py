"""Caption cues from word timings (CAP-1, CAP-5, spec W6 4.2). Pure functions, no I/O.

Remotion draws the cues and highlights the spoken word; the FFmpeg fallback burns them as
static ASS text. Times are relative to the scene start.
"""

from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from kadha_studio.core.lines import NARRATOR
from kadha_studio.core.voice import SpeakerWord

MAX_CUE_WORDS = 3
MAX_CUE_CHARS = 24
BRIDGE_GAP_S = 0.5
NARRATOR_COLOR = "#FFFFFF"


class CueWord(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    start_s: float
    end_s: float


class CaptionCue(BaseModel):
    model_config = ConfigDict(frozen=True)

    start_s: float
    end_s: float
    speaker: str
    color: str
    words: list[CueWord]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


def _fits(group: Sequence[SpeakerWord], word: SpeakerWord) -> bool:
    if not group:
        return True
    if word.speaker != group[0].speaker or len(group) >= MAX_CUE_WORDS:
        return False
    return len(" ".join([*(w.word for w in group), word.word])) <= MAX_CUE_CHARS


def _groups(words: Sequence[SpeakerWord]) -> list[list[SpeakerWord]]:
    groups: list[list[SpeakerWord]] = []
    for word in words:
        if groups and _fits(groups[-1], word):
            groups[-1].append(word)
        else:
            groups.append([word])
    return groups


def color_for(speaker: str, speaker_colors: Mapping[str, str]) -> str:
    """Narrator captions stay white; a character uses its `caption_color` (CAP-5)."""
    if speaker == NARRATOR:
        return NARRATOR_COLOR
    return speaker_colors.get(speaker, NARRATOR_COLOR)


def build_caption_cues(
    words: Sequence[SpeakerWord], speaker_colors: Mapping[str, str] | None = None
) -> list[CaptionCue]:
    """At most 3 words and 24 characters per cue; a cue never mixes two speakers.

    A cue is extended to the next one when the pause between them is under 0.5 s, so the
    captions do not flicker.
    """
    colors = speaker_colors or {}
    groups = _groups([w for w in words if w.word.strip()])
    cues: list[CaptionCue] = []
    for index, group in enumerate(groups):
        end = group[-1].end_s
        if index + 1 < len(groups):
            next_start = groups[index + 1][0].start_s
            if 0 <= next_start - end < BRIDGE_GAP_S:
                end = next_start
        cues.append(
            CaptionCue(
                start_s=round(group[0].start_s, 3),
                end_s=round(end, 3),
                speaker=group[0].speaker,
                color=color_for(group[0].speaker, colors),
                words=[
                    CueWord(text=w.word, start_s=round(w.start_s, 3), end_s=round(w.end_s, 3))
                    for w in group
                ],
            )
        )
    return cues
