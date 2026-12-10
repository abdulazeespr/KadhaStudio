"""Request and response models for the project API (PRD section 11)."""

from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from kadha_studio.core.domain import ProjectStatus, StepName, StepState
from kadha_studio.core.lines import MAX_LINES, Line
from kadha_studio.prompts.rules import MAX_HOOK_WORDS


class ProjectCreate(BaseModel):
    title: str = Field(default="Untitled project", min_length=1, max_length=200)
    language: str = Field(default="en", min_length=2, max_length=35)
    topic_input: str | None = Field(default=None, max_length=500)
    target_seconds: int = Field(default=60, ge=30, le=90)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    language: str
    topic_input: str | None
    selected_topic_id: UUID | None
    selected_hook_id: UUID | None
    target_seconds: int
    status: ProjectStatus
    failed_step: StepName | None
    error_code: str | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ScriptSummary(BaseModel):
    id: UUID
    version: int
    title: str
    scene_count: int
    est_total_seconds: float


class ProjectDetail(ProjectOut):
    script: ScriptSummary | None = None


class Progress(BaseModel):
    done: int
    total: int


class StepStatus(BaseModel):
    name: StepName
    state: StepState
    progress: Progress | None = None


class ResearchStatus(BaseModel):
    queries_run: list[str]


class StepError(BaseModel):
    step: StepName | None
    code: str | None
    message: str | None


class ProjectStatusOut(BaseModel):
    project_id: UUID
    status: ProjectStatus
    current_step: StepName | None
    steps: list[StepStatus]
    research: ResearchStatus | None
    error: StepError | None


class Accepted(BaseModel):
    project_id: UUID
    step: StepName


class ResearchRequest(BaseModel):
    query: str | None = Field(default=None, max_length=500)
    exclude_titles: list[str] = Field(default_factory=list, max_length=50)


class Source(BaseModel):
    title: str
    url: str


class TopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    angle: str
    rationale: str
    sources: list[Source]
    rank: int
    is_custom: bool


class TopicSelect(BaseModel):
    topic_id: UUID | None = None
    custom_topic: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.topic_id is None) == (self.custom_topic is None):
            raise ValueError("Give exactly one of topic_id or custom_topic")
        return self


class HookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text: str
    style: str
    score: float | None


class HookSelect(BaseModel):
    """Select a hook; with `custom_text`, also rewrite its text (SCR-2, ADR 0002)."""

    hook_id: UUID
    custom_text: str | None = Field(default=None, min_length=1, max_length=300)

    @field_validator("custom_text")
    @classmethod
    def _at_most_20_words(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = " ".join(value.split())
        if not text:
            raise ValueError("custom_text is empty")
        if len(text.split()) > MAX_HOOK_WORDS:
            raise ValueError(f"A hook has at most {MAX_HOOK_WORDS} words")
        return text


class SceneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    lines: list[Line]
    narration: str  # the line texts joined (ADR 0005)
    visual_description: str
    on_screen_text: str | None
    search_keywords: list[str]
    est_duration_s: float
    locked: bool


class ScriptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    version: int
    title: str
    language: str
    call_to_action: str | None
    est_total_seconds: float
    scenes: list[SceneOut]


class SceneEdit(BaseModel):
    """SCR-5 edits and the lock flag (SCR-6). Give at least one field.

    `narration` sets a Single scene's one narrator line; `lines` sets the lines (ADR 0005).
    """

    narration: str | None = Field(default=None, min_length=1, max_length=2000)
    lines: list[Line] | None = Field(default=None, min_length=1, max_length=MAX_LINES)
    visual_description: str | None = Field(default=None, min_length=1, max_length=1000)
    on_screen_text: str | None = Field(default=None, max_length=200)  # "" clears it
    locked: bool | None = None

    @model_validator(mode="after")
    def _something(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Give at least one field to change")
        for name in ("narration", "visual_description"):
            if name in self.model_fields_set and not (getattr(self, name) or "").strip():
                raise ValueError(f"{name} cannot be empty")
        if self.narration is not None and self.lines is not None:
            raise ValueError("Give narration or lines, not both")
        if self.lines is not None and any(not line.text.strip() for line in self.lines):
            raise ValueError("A line cannot be empty")
        return self


class SceneReorder(BaseModel):
    """SCR-7: every scene id of the latest version, once, in the new order."""

    scene_ids: list[UUID] = Field(min_length=1, max_length=50)


class SceneRegenerate(BaseModel):
    """SCR-6, with an optional hint for the model (ADR 0003)."""

    instruction: str | None = Field(default=None, max_length=300)


class VoiceoverRequest(BaseModel):
    voice_id: str | None = Field(default=None, max_length=128)


class VoiceOut(BaseModel):
    id: str
    is_default: bool


class AssetOut(BaseModel):
    """A footage candidate for a scene (AST-2)."""

    id: UUID
    rank: int
    kind: str
    provider: str
    source_url: str
    width: int
    height: int
    duration_s: float | None
    author: str
    page_url: str
    is_selected: bool
    downloaded: bool


class AssetSelect(BaseModel):
    asset_id: UUID


class Attribution(BaseModel):
    scene_position: int
    author: str
    page_url: str


class ExportOut(BaseModel):
    """The plan as Markdown always (SCR-8); the video once rendered (EXP-1)."""

    video_url: str | None
    video_expires_s: int | None
    duration_s: float | None
    script_markdown: str
    attribution: list[Attribution]
