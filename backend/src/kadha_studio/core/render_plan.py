"""Input and output of the `Renderer` port (PRD section 14).

Week 1 defines the shape only. The FFmpeg renderer that consumes it arrives in weeks 2 and 6.
"""

from pydantic import BaseModel, Field

from kadha_studio.core.domain import AssetKind


class RenderScene(BaseModel):
    position: int = Field(ge=0)
    duration_s: float = Field(gt=0)
    audio_key: str
    asset_key: str | None  # None means the solid-colour fallback (AST-5)
    asset_kind: AssetKind | None
    on_screen_text: str | None = None


class RenderPlan(BaseModel):
    project_id: str
    script_version: int = Field(ge=1)
    scenes: list[RenderScene]
    captions_key: str
    output_key: str
    thumbnail_key: str | None = None

    @property
    def total_duration_s(self) -> float:
        return sum(scene.duration_s for scene in self.scenes)


class RenderResult(BaseModel):
    output_key: str
    thumbnail_key: str | None
    duration_s: float
