"""Render builders (W6-AC4): Remotion command, thumbnail, caption burn, ASS captions."""

from pathlib import Path

from kadha_studio.adapters.ffmpeg.ass import (
    WORD_JOINER,
    AssScene,
    ass_colour,
    ass_time,
    build_ass,
    escape_ass,
)
from kadha_studio.adapters.ffmpeg.commands import (
    build_final_cmd,
    build_thumbnail_cmd,
    filter_path,
)
from kadha_studio.adapters.remotion.commands import (
    build_remotion_cmd,
    bundle_hash,
    media_file_name,
)
from kadha_studio.core.captions import CaptionCue, CueWord
from tests.support.golden import SNAPSHOTS, assert_golden

BASE = ["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]


def test_remotion_command() -> None:
    cmd = build_remotion_cmd(
        cli="/app/renderer/node_modules/.bin/remotion",
        serve_dir=Path("/w/serve"),
        props_file=Path("/w/props_0.json"),
        output=Path("/w/segment_0.mp4"),
        concurrency=2,
    )
    assert cmd == [
        "/app/renderer/node_modules/.bin/remotion", "render", "/w/serve", "KadhaScene",
        "/w/segment_0.mp4", "--props=/w/props_0.json", "--codec=h264", "--crf=18",
        "--pixel-format=yuv420p", "--muted", "--concurrency=2", "--log=error",
    ]  # fmt: skip


def test_media_name_depends_only_on_the_storage_key() -> None:
    key = "projects/p/assets/pexels-1.mp4"
    assert media_file_name(key) == media_file_name(key)
    assert media_file_name(key).endswith(".mp4")
    assert media_file_name(key) != media_file_name("projects/p/assets/pexels-2.mp4")


def test_bundle_hash_follows_code_but_not_public_files(tmp_path: Path) -> None:
    (tmp_path / "public").mkdir()
    (tmp_path / "index.html").write_text("<html>")
    (tmp_path / "bundle.js").write_text("a")
    first = bundle_hash(tmp_path)
    (tmp_path / "public" / "font.ttf").write_bytes(b"x")
    assert bundle_hash(tmp_path) == first
    (tmp_path / "bundle.js").write_text("b")
    assert bundle_hash(tmp_path) != first


def test_thumbnail_is_the_first_frame() -> None:
    assert build_thumbnail_cmd(video=Path("/w/o.mp4"), output=Path("/w/t.jpg")) == [
        *BASE, "-i", "/w/o.mp4", "-frames:v", "1", "-q:v", "3", "/w/t.jpg",
    ]  # fmt: skip


def test_final_pass_burns_captions_with_bundled_fonts_only() -> None:
    cmd = build_final_cmd(
        video=Path("/w/v.mp4"),
        audio=Path("/w/a.wav"),
        duration_s=3,
        output=Path("/w/o.mp4"),
        captions=Path("/w/c.ass"),
        fonts_dir=Path("/app/assets/fonts"),
    )
    index = cmd.index("-vf")
    assert cmd[index + 1] == "ass=filename=/w/c.ass:fontsdir=/app/assets/fonts"
    assert cmd.index("-map") < index < cmd.index("-c:v")


def test_filter_path_escapes_special_characters() -> None:
    assert filter_path(Path("/w/it's:a\\b")) == "/w/it\\'s\\:a\\\\b"


def test_ass_helpers() -> None:
    assert ass_time(3725.456) == "1:02:05.46"
    assert ass_colour("#F472B6") == "&HB672F4&"
    assert escape_ass("{x} a\\Nb\nc") == "\\{x\\} a\\" + WORD_JOINER + "Nb c"


def cue(
    start: float, end: float, text: str, speaker: str = "narrator", color: str = "#FFFFFF"
) -> CaptionCue:
    return CaptionCue(
        start_s=start,
        end_s=end,
        speaker=speaker,
        color=color,
        words=[CueWord(text=w, start_s=start, end_s=end) for w in text.split()],
    )


def test_golden_ass() -> None:
    ass = build_ass(
        [
            AssScene(
                start_s=0,
                duration_s=4.25,
                cues=[cue(0, 1.2, "An octopus has"), cue(1.2, 2.0, "{three} hearts")],
                on_screen_text="3 hearts",
            ),
            AssScene(
                start_s=4.25,
                duration_s=2.0,
                cues=[cue(0.1, 1.0, "Run!", "asha", "#F472B6")],
                on_screen_text=None,
            ),
        ]
    )
    assert_golden(SNAPSHOTS / "render" / "captions.ass", ass)
