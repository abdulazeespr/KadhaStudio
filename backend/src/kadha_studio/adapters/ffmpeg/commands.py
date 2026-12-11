"""Pure FFmpeg command builders (PRD section 14). They return argument lists and run nothing."""

from collections.abc import Sequence
from pathlib import Path

from kadha_studio.core.domain import AssetKind

WIDTH, HEIGHT, FPS = 1080, 1920, 30
FALLBACK_COLOUR = "0x1f2937"

_BASE = ("-hide_banner", "-nostdin", "-loglevel", "error", "-y")
_COVER = (
    f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,"
    f"crop={WIDTH}:{HEIGHT},setsar=1,fps={FPS},format=yuv420p"
)
# Every segment uses identical settings so the concat demuxer can stream-copy them.
_SEGMENT_OUTPUT = (
    "-an",
    "-c:v",
    "libx264",
    "-preset",
    "medium",
    "-crf",
    "18",
    "-pix_fmt",
    "yuv420p",
    "-r",
    str(FPS),
    "-video_track_timescale",
    "15360",
)


def _seconds(value: float) -> str:
    return f"{value:.3f}"


def build_segment_cmd(
    *,
    source: Path | None,
    kind: AssetKind | None,
    duration_s: float,
    output: Path,
    ffmpeg: str = "ffmpeg",
) -> list[str]:
    """One silent 1080x1920 30 fps segment: cover-crop and loop a clip, hold an image, or a
    solid colour when the scene has no asset (AST-5)."""
    if source is None or kind is None:
        inputs = ["-f", "lavfi", "-i", f"color=c={FALLBACK_COLOUR}:s={WIDTH}x{HEIGHT}:r={FPS}"]
        video_filter = "setsar=1,format=yuv420p"
    elif kind is AssetKind.VIDEO:
        inputs = ["-stream_loop", "-1", "-i", str(source)]
        video_filter = _COVER
    else:
        inputs = ["-loop", "1", "-framerate", str(FPS), "-i", str(source)]
        video_filter = _COVER
    return [
        ffmpeg,
        *_BASE,
        *inputs,
        "-t",
        _seconds(duration_s),
        "-vf",
        video_filter,
        *_SEGMENT_OUTPUT,
        str(output),
    ]


def concat_list(paths: Sequence[Path]) -> str:
    """Body of a concat demuxer list file. Single quotes are escaped for its syntax."""
    lines = []
    for path in paths:
        escaped = str(path).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    return "\n".join(lines) + "\n"


def build_concat_cmd(*, list_file: Path, output: Path, ffmpeg: str = "ffmpeg") -> list[str]:
    return [
        ffmpeg,
        *_BASE,
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-c",
        "copy",
        str(output),
    ]


def build_audio_cmd(
    *, inputs: Sequence[tuple[Path, float]], output: Path, ffmpeg: str = "ffmpeg"
) -> list[str]:
    """Concatenate scene voiceovers, padding or trimming each to its scene duration."""
    args = [ffmpeg, *_BASE]
    filters = []
    for index, (path, duration_s) in enumerate(inputs):
        args += ["-i", str(path)]
        seconds = _seconds(duration_s)
        filters.append(
            f"[{index}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"apad=whole_dur={seconds},atrim=0:{seconds}[a{index}]"
        )
    labels = "".join(f"[a{index}]" for index in range(len(inputs)))
    filters.append(f"{labels}concat=n={len(inputs)}:v=0:a=1[aout]")
    return [*args, "-filter_complex", ";".join(filters), "-map", "[aout]", str(output)]


def filter_path(path: Path) -> str:
    """A path as a filter option value: backslash, colon and quote escaped."""
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def build_final_cmd(
    *,
    video: Path,
    audio: Path,
    duration_s: float,
    output: Path,
    captions: Path | None = None,
    fonts_dir: Path | None = None,
    ffmpeg: str = "ffmpeg",
) -> list[str]:
    """Mux and encode to the PRD section 14 output settings.

    With `captions`, burn that ASS file using only the fonts in `fonts_dir` (FFmpeg fallback,
    RND-8). The Remotion renderer draws captions into the frames and passes none.
    """
    burn: list[str] = []
    if captions is not None:
        ass = f"ass=filename={filter_path(captions)}"
        if fonts_dir is not None:
            ass += f":fontsdir={filter_path(fonts_dir)}"
        burn = ["-vf", ass]
    return [
        ffmpeg,
        *_BASE,
        "-i",
        str(video),
        "-i",
        str(audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        *burn,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(FPS),
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-t",
        _seconds(duration_s),
        "-movflags",
        "+faststart",
        str(output),
    ]


def build_thumbnail_cmd(*, video: Path, output: Path, ffmpeg: str = "ffmpeg") -> list[str]:
    """A JPEG of the first frame (RND-7)."""
    return [ffmpeg, *_BASE, "-i", str(video), "-frames:v", "1", "-q:v", "3", str(output)]
