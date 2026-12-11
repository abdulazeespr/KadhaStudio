"""Static ASS captions for the FFmpeg fallback renderer (RND-8, spec W6 4.6). Pure.

Same cues as Remotion, without motion or the spoken-word highlight. Text is escaped so braces
and backslashes show as typed (CAP-4).
"""

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from kadha_studio.core.captions import NARRATOR_COLOR, CaptionCue

FONT = "Noto Sans"
ON_SCREEN_TEXT_S = 3.0
WORD_JOINER = chr(0x2060)  # U+2060 WORD JOINER

_HEADER = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, \
Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, \
Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,{FONT},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,\
-1,0,0,0,100,100,0,0,1,6,0,2,60,60,576,1
Style: Top,{FONT},60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,\
-1,0,0,0,100,100,0,0,3,4,0,8,60,60,230,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


class AssScene(BaseModel):
    model_config = ConfigDict(frozen=True)

    start_s: float  # scene start in the video
    duration_s: float
    cues: list[CaptionCue]
    on_screen_text: str | None


def ass_time(seconds: float) -> str:
    """`H:MM:SS.cc` (centiseconds)."""
    centis = max(0, round(seconds * 100))
    hours, rest = divmod(centis, 360_000)
    minutes, rest = divmod(rest, 6_000)
    secs, cs = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def escape_ass(text: str) -> str:
    """Braces are escaped; a backslash gets a word joiner so `\\N` and `\\h` stay literal."""
    flat = " ".join(text.split())
    return flat.replace("\\", "\\" + WORD_JOINER).replace("{", "\\{").replace("}", "\\}")


def ass_colour(hex_color: str) -> str:
    """`#RRGGBB` to the ASS `&HBBGGRR&` order."""
    rgb = hex_color.lstrip("#").upper()
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def _event(start: float, end: float, style: str, text: str) -> str:
    return f"Dialogue: 0,{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{text}"


def build_ass(scenes: Sequence[AssScene]) -> str:
    events: list[str] = []
    for scene in scenes:
        if scene.on_screen_text:
            end = scene.start_s + min(ON_SCREEN_TEXT_S, scene.duration_s)
            events.append(_event(scene.start_s, end, "Top", escape_ass(scene.on_screen_text)))
        for cue in scene.cues:
            text = escape_ass(cue.text)
            if cue.color.upper() != NARRATOR_COLOR:
                text = "{\\c" + ass_colour(cue.color) + "}" + text
            events.append(
                _event(scene.start_s + cue.start_s, scene.start_s + cue.end_s, "Caption", text)
            )
    return _HEADER + "\n".join(events) + "\n"
