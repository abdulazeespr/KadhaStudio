"""W2-AC7: golden argument lists for the pure FFmpeg command builders (PRD 14)."""

from pathlib import Path

from kadha_studio.adapters.ffmpeg.commands import (
    build_audio_cmd,
    build_concat_cmd,
    build_final_cmd,
    build_segment_cmd,
    concat_list,
)
from kadha_studio.core.domain import AssetKind

BASE = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]
COVER = (
    "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
    "setsar=1,fps=30,format=yuv420p"
)
SEGMENT_OUT = [
    "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
    "-r", "30", "-video_track_timescale", "15360",
]  # fmt: skip


def test_video_segment_loops_and_cover_crops() -> None:
    cmd = build_segment_cmd(
        source=Path("/w/a.mp4"), kind=AssetKind.VIDEO, duration_s=5.25, output=Path("/w/s.mp4")
    )
    assert cmd == [
        *BASE, "-stream_loop", "-1", "-i", "/w/a.mp4", "-t", "5.250", "-vf", COVER,
        *SEGMENT_OUT, "/w/s.mp4",
    ]  # fmt: skip


def test_image_segment_holds_the_image() -> None:
    cmd = build_segment_cmd(
        source=Path("/w/a.png"), kind=AssetKind.IMAGE, duration_s=2, output=Path("/w/s.mp4")
    )
    assert cmd == [
        *BASE, "-loop", "1", "-framerate", "30", "-i", "/w/a.png", "-t", "2.000", "-vf", COVER,
        *SEGMENT_OUT, "/w/s.mp4",
    ]  # fmt: skip


def test_missing_asset_uses_a_solid_colour() -> None:
    cmd = build_segment_cmd(source=None, kind=None, duration_s=3, output=Path("/w/s.mp4"))
    assert cmd == [
        *BASE, "-f", "lavfi", "-i", "color=c=0x1f2937:s=1080x1920:r=30", "-t", "3.000",
        "-vf", "setsar=1,format=yuv420p", *SEGMENT_OUT, "/w/s.mp4",
    ]  # fmt: skip


def test_concat_stream_copies() -> None:
    cmd = build_concat_cmd(list_file=Path("/w/list.txt"), output=Path("/w/v.mp4"))
    assert cmd == [
        *BASE, "-f", "concat", "-safe", "0", "-i", "/w/list.txt", "-c", "copy", "/w/v.mp4",
    ]  # fmt: skip


def test_concat_list_escapes_quotes() -> None:
    assert concat_list([Path("/w/a.mp4"), Path("/w/it's.mp4")]) == (
        "file '/w/a.mp4'\nfile '/w/it'\\''s.mp4'\n"
    )


def test_audio_pads_each_scene_to_its_duration() -> None:
    cmd = build_audio_cmd(
        inputs=[(Path("/w/0.wav"), 5.25), (Path("/w/1.wav"), 2.0)], output=Path("/w/a.wav")
    )
    graph = (
        "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "apad=whole_dur=5.250,atrim=0:5.250[a0];"
        "[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "apad=whole_dur=2.000,atrim=0:2.000[a1];"
        "[a0][a1]concat=n=2:v=0:a=1[aout]"
    )
    assert cmd == [
        *BASE, "-i", "/w/0.wav", "-i", "/w/1.wav", "-filter_complex", graph,
        "-map", "[aout]", "/w/a.wav",
    ]  # fmt: skip


def test_final_pass_matches_the_output_spec() -> None:
    cmd = build_final_cmd(
        video=Path("/w/v.mp4"), audio=Path("/w/a.wav"), duration_s=26.25, output=Path("/w/o.mp4")
    )
    assert cmd == [
        *BASE, "-i", "/w/v.mp4", "-i", "/w/a.wav", "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        "-t", "26.250", "-movflags", "+faststart", "/w/o.mp4",
    ]  # fmt: skip


def test_ffmpeg_binary_is_configurable() -> None:
    cmd = build_concat_cmd(list_file=Path("l"), output=Path("o"), ffmpeg="/opt/ffmpeg")
    assert cmd[0] == "/opt/ffmpeg"
