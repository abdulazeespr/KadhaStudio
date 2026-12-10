"""Input and output of the `Renderer` port (PRD section 14)."""

from pydantic import BaseModel, Field

from kadha_studio.core.domain import AssetKind


class AudioPart(BaseModel):
    """One stretch of a scene's voice track: `key` padded or trimmed to `duration_s`."""

    key: str
    duration_s: float = Field(gt=0)


class RenderScene(BaseModel):
    position: int = Field(ge=0)
    duration_s: float = Field(gt=0)
    audio: list[AudioPart] = Field(min_length=1)  # in order; lengths add up to duration_s
    asset_key: str | None  # None means the solid-colour fallback (AST-5)
    asset_kind: AssetKind | None
    on_screen_text: str | None = None


class RenderPlan(BaseModel):
    project_id: str
    script_version: int = Field(ge=1)
    scenes: list[RenderScene] = Field(min_length=1)
    captions_key: str | None = None  # ASS captions arrive in week 6
    output_key: str
    thumbnail_key: str | None = None

    @property
    def total_duration_s(self) -> float:
        return sum(scene.duration_s for scene in self.scenes)


class RenderResult(BaseModel):
    output_key: str
    thumbnail_key: str | None
    duration_s: float
