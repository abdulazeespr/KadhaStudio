"""Props of the Remotion `KadhaScene` composition (PRD 14, spec W6 4.3). Pure, no I/O.

The Zod schema in `apps/renderer/src/schema.ts` has the same shape; a contract test checks the
fixture JSON written from these models against it.
"""

from pydantic import BaseModel, ConfigDict, Field

from kadha_studio.core.captions import CaptionCue
from kadha_studio.core.domain import AssetKind

ACCENT_COLOR = "#FACC15"
GRADIENT = ("#1F2937", "#111827")


class Theme(BaseModel):
    model_config = ConfigDict(frozen=True)

    accent: str = ACCENT_COLOR
    background_top: str = GRADIENT[0]
    background_bottom: str = GRADIENT[1]


class PropsAsset(BaseModel):
    model_config = ConfigDict(frozen=True)

    file: str  # a file name inside the Remotion public folder of the job
    kind: AssetKind
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_s: float | None = None  # videos only


class SceneProps(BaseModel):
    model_config = ConfigDict(frozen=True)

    asset: PropsAsset | None
    duration_s: float = Field(gt=0)
    cues: list[CaptionCue]
    on_screen_text: str | None
    fade_in: bool
    theme: Theme = Theme()


def build_scene_props(
    *,
    index: int,
    duration_s: float,
    cues: list[CaptionCue],
    on_screen_text: str | None,
    asset: PropsAsset | None,
) -> SceneProps:
    """Every scene after the first fades in (PRD 14); blank on-screen text is dropped."""
    text = on_screen_text.strip() if on_screen_text else None
    return SceneProps(
        asset=asset,
        duration_s=duration_s,
        cues=cues,
        on_screen_text=text or None,
        fade_in=index > 0,
    )


def props_json(props: SceneProps) -> str:
    """Stable JSON for the props file and the segment cache key."""
    return props.model_dump_json(exclude_none=False)
