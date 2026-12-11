"""Input and output of the `Renderer` port (PRD section 14)."""

from pydantic import BaseModel, Field

from kadha_studio.core.domain import AssetKind
from kadha_studio.core.voice import SpeakerWord


class AudioPart(BaseModel):
    """One stretch of a scene's voice track: `key` padded or trimmed to `duration_s`."""

    key: str
    duration_s: float = Field(gt=0)


class RenderAsset(BaseModel):
    """The scene's selected, downloaded stock asset."""

    key: str
    kind: AssetKind
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_s: float | None = None


class RenderScene(BaseModel):
    position: int = Field(ge=0)
    duration_s: float = Field(gt=0)
    audio: list[AudioPart] = Field(min_length=1)  # in order; lengths add up to duration_s
    asset: RenderAsset | None = None  # None means the gradient fallback (AST-5)
    on_screen_text: str | None = None
    words: list[SpeakerWord] = []  # checked word timings in scene time (VOX-6, VOX-7)


class RenderPlan(BaseModel):
    project_id: str
    script_version: int = Field(ge=1)
    scenes: list[RenderScene] = Field(min_length=1)
    speaker_colors: dict[str, str] = {}  # caption colors of Story characters (CAP-5)
    output_key: str
    thumbnail_key: str

    @property
    def total_duration_s(self) -> float:
        return sum(scene.duration_s for scene in self.scenes)


class RenderResult(BaseModel):
    output_key: str
    thumbnail_key: str | None
    duration_s: float
