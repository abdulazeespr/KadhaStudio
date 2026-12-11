"""Scene props (W6-AC3). The fixtures are also the renderer's Zod contract test input.

Update after an intended change: `UPDATE_SNAPSHOTS=1 uv run pytest tests/unit/test_scene_props.py`,
then run `npm test` in `apps/renderer`.
"""

from pathlib import Path

import pytest

from kadha_studio.core.captions import CaptionCue, build_caption_cues
from kadha_studio.core.domain import AssetKind
from kadha_studio.core.scene_props import PropsAsset, SceneProps, build_scene_props
from kadha_studio.core.voice import SpeakerWord
from tests.support.golden import as_json, assert_golden

FIXTURES = Path(__file__).parents[1] / "fixtures" / "scene_props"


def cues(text: str, step: float = 0.35) -> list[CaptionCue]:
    words = [
        SpeakerWord(
            word=w, start_s=round(i * step, 3), end_s=round(i * step + 0.3, 3), speaker="narrator"
        )
        for i, w in enumerate(text.split())
    ]  # fmt: skip
    return build_caption_cues(words)


def fixtures() -> dict[str, SceneProps]:
    return {
        "video": build_scene_props(
            index=0,
            duration_s=4.25,
            cues=cues("An octopus has three hearts and blue blood."),
            on_screen_text="3 hearts",
            asset=PropsAsset(
                file="media-0123456789abcdef.mp4",
                kind=AssetKind.VIDEO,
                width=1080,
                height=1920,
                duration_s=12.0,
            ),
        ),
        "image": build_scene_props(
            index=1,
            duration_s=3.0,
            cues=cues("Two pump blood to the gills."),
            on_screen_text="  ",
            asset=PropsAsset(
                file="media-fedcba9876543210.jpg", kind=AssetKind.IMAGE, width=1200, height=1800
            ),
        ),
        "no_asset": build_scene_props(
            index=2,
            duration_s=4.0,
            cues=cues('Braces {like} this, a \\back\\slash, "quotes" and 🐙 emoji.'),
            on_screen_text="{Text} \\N safe 🐙",
            asset=None,
        ),
    }


@pytest.mark.parametrize("name", ["video", "image", "no_asset"])
def test_golden_props(name: str) -> None:
    props = fixtures()[name]
    assert_golden(FIXTURES / f"{name}.json", as_json(props.model_dump(mode="json")))


def test_first_scene_does_not_fade_in_and_blank_text_is_dropped() -> None:
    props = fixtures()
    assert not props["video"].fade_in
    assert props["image"].fade_in
    assert props["image"].on_screen_text is None
