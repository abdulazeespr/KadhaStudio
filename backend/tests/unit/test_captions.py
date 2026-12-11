"""Caption cues (W6-AC2, CAP-1, CAP-5)."""

from kadha_studio.core.captions import build_caption_cues
from kadha_studio.core.ports import WordTiming
from kadha_studio.core.voice import LineAudio, SpeakerWord, assemble_scene
from tests.support.golden import SNAPSHOTS, as_json, assert_golden


def words(speaker: str, *items: tuple[str, float, float]) -> list[SpeakerWord]:
    return [SpeakerWord(word=w, start_s=s, end_s=e, speaker=speaker) for w, s, e in items]


def test_at_most_three_words_per_cue() -> None:
    cues = build_caption_cues(
        words("narrator", ("a", 0, 0.2), ("b", 0.2, 0.4), ("c", 0.4, 0.6), ("d", 0.6, 0.8))
    )
    assert [c.text for c in cues] == ["a b c", "d"]


def test_at_most_24_characters_per_cue() -> None:
    cues = build_caption_cues(
        words("narrator", ("Extraordinary", 0, 0.5), ("octopuses", 0.5, 1), ("swim", 1, 1.2))
    )
    assert [c.text for c in cues] == ["Extraordinary octopuses", "swim"]
    assert all(len(c.text) <= 24 for c in cues)


def test_a_long_word_is_a_cue_of_its_own() -> None:
    cues = build_caption_cues(words("narrator", ("Pneumonoultramicroscopic-x", 0, 1), ("ok", 1, 2)))
    assert [c.text for c in cues] == ["Pneumonoultramicroscopic-x", "ok"]


def test_a_cue_never_mixes_speakers() -> None:
    cues = build_caption_cues(
        [*words("narrator", ("Night", 0, 0.5)), *words("asha", ("Run!", 0.6, 1.0))]
    )
    assert [(c.speaker, c.text) for c in cues] == [("narrator", "Night"), ("asha", "Run!")]


def test_short_pauses_are_bridged_and_long_ones_kept() -> None:
    cues = build_caption_cues(
        words(
            "narrator",
            ("a", 0, 0.2), ("b", 0.2, 0.4), ("c", 0.4, 0.6),  # next cue starts 0.3 s later
            ("d", 0.9, 1.1), ("e", 1.1, 1.3), ("f", 1.3, 1.5),  # next cue starts 1 s later
            ("g", 2.5, 2.8),
        )
    )  # fmt: skip
    assert [(c.start_s, c.end_s) for c in cues] == [(0, 0.9), (0.9, 1.5), (2.5, 2.8)]


def test_narrator_is_white_and_characters_use_their_color() -> None:
    cues = build_caption_cues(
        [*words("narrator", ("Hi", 0, 0.3)), *words("asha", ("Hey", 0.5, 0.8))],
        {"asha": "#F472B6", "narrator": "#000000"},
    )
    assert [c.color for c in cues] == ["#FFFFFF", "#F472B6"]


def test_blank_words_are_skipped() -> None:
    assert build_caption_cues(words("narrator", (" ", 0, 0.2))) == []


def test_golden_two_speaker_scene() -> None:
    scene = assemble_scene(
        [
            LineAudio(
                speaker="narrator",
                duration_s=2.0,
                word_timings=[
                    WordTiming(word=w, start_s=i * 0.3, end_s=i * 0.3 + 0.28)
                    for i, w in enumerate(
                        ["The", "storm", "reached", "the", "harbour", "at", "dusk."]
                    )
                ],
            ),
            LineAudio(
                speaker="asha",
                duration_s=1.0,
                word_timings=[
                    WordTiming(word="Get", start_s=0.0, end_s=0.2),
                    WordTiming(word="inside,", start_s=0.2, end_s=0.5),
                    WordTiming(word="now!", start_s=0.55, end_s=0.9),
                ],
            ),
        ]
    )
    cues = build_caption_cues(scene.words, {"asha": "#F472B6"})
    assert_golden(
        SNAPSHOTS / "captions" / "two_speakers.json",
        as_json([c.model_dump() for c in cues]),
    )
