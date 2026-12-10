"""Scene voice assembly (W5-AC8, VOX-7)."""

import pytest

from kadha_studio.core.ports import WordTiming
from kadha_studio.core.voice import (
    LINE_GAP_S,
    LineAudio,
    assemble_scene,
    audio_parts,
    even_timings,
)


def line(speaker: str, duration: float, *words: tuple[str, float, float]) -> LineAudio:
    return LineAudio(
        speaker=speaker,
        duration_s=duration,
        word_timings=[WordTiming(word=w, start_s=s, end_s=e) for w, s, e in words],
    )


def test_two_speakers_in_order_with_a_gap() -> None:
    scene = assemble_scene(
        [
            line("narrator", 1.2, ("Night", 0.0, 0.5), ("fell.", 0.5, 1.1)),
            line("c1", 0.8, ("Run!", 0.1, 0.7)),
        ]
    )
    assert [(p.speaker, p.start_s) for p in scene.lines] == [("narrator", 0.0), ("c1", 1.35)]
    assert [(w.word, w.start_s, w.end_s, w.speaker) for w in scene.words] == [
        ("Night", 0.0, 0.5, "narrator"),
        ("fell.", 0.5, 1.1, "narrator"),
        ("Run!", 1.45, 2.05, "c1"),
    ]
    assert scene.duration_s == round(1.2 + LINE_GAP_S + 0.8, 3)
    starts = [w.start_s for w in scene.words]
    assert starts == sorted(starts)


def test_one_line_has_no_gap() -> None:
    scene = assemble_scene([line("narrator", 2.0, ("Hi.", 0.0, 0.4))])
    assert scene.duration_s == 2.0
    assert scene.lines[0].start_s == 0.0


def test_no_lines() -> None:
    scene = assemble_scene([])
    assert (scene.lines, scene.words, scene.duration_s) == ([], [], 0.0)


def test_even_timings_spread_words_over_the_duration() -> None:
    timings = even_timings("one two three four", 2.0)
    assert [(t.word, t.start_s, t.end_s) for t in timings] == [
        ("one", 0.0, 0.5),
        ("two", 0.5, 1.0),
        ("three", 1.0, 1.5),
        ("four", 1.5, 2.0),
    ]
    assert even_timings("   ", 2.0) == []
    assert even_timings("word", 0.0) == []


def test_audio_parts_place_each_line_at_its_start() -> None:
    """The voice track agrees with the word timings: line 2 starts at 1.2 + 0.15 s."""
    parts = audio_parts(
        [("a.mp3", line("narrator", 1.2)), ("b.mp3", line("c1", 0.8))], scene_duration_s=2.4
    )
    assert parts == [("a.mp3", 1.35), ("b.mp3", 1.05)]
    assert sum(length for _, length in parts) == pytest.approx(2.4)


def test_one_line_fills_the_scene() -> None:
    assert audio_parts([("a.mp3", line("narrator", 2.0))], scene_duration_s=2.25) == [
        ("a.mp3", 2.25)
    ]
    assert audio_parts([], scene_duration_s=2.0) == []
