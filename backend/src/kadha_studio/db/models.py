"""SQLAlchemy models for every entity in PRD section 8.

Enums are stored as short strings with CHECK constraints so adding a value needs only a
migration, not a Postgres type change. Media is referenced by storage key (rule A4).
"""

import uuid
from datetime import datetime
from typing import Any, ClassVar

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from kadha_studio.core.domain import (
    AssetKind,
    HookStyle,
    ProjectStatus,
    StepName,
    StepState,
    UnitType,
)
from kadha_studio.core.errors import ErrorCode
from kadha_studio.core.lines import NARRATOR, narration_of

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def _in(column: str, values: type[Any]) -> str:
    quoted = ", ".join(f"'{v.value}'" for v in values)
    return f"{column} IN ({quoted})"


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {dict[str, Any]: JSONB, list[Any]: JSONB}


class TimestampMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


def _project_fk() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)


class User(TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True)


class Project(TimestampMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint(_in("status", ProjectStatus), name="status"),
        CheckConstraint("target_seconds BETWEEN 30 AND 90", name="target_seconds"),
        CheckConstraint(
            f"failed_step IS NULL OR {_in('failed_step', StepName)}", name="failed_step"
        ),
        CheckConstraint(f"error_code IS NULL OR {_in('error_code', ErrorCode)}", name="error_code"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(35), default="en")
    topic_input: Mapped[str | None] = mapped_column(String(500))
    # Plain UUIDs, not foreign keys: topics and hooks reference the project, avoiding a cycle.
    selected_topic_id: Mapped[uuid.UUID | None]
    selected_hook_id: Mapped[uuid.UUID | None]
    target_seconds: Mapped[int] = mapped_column(Integer, default=60)
    status: Mapped[str] = mapped_column(String(16), default=ProjectStatus.DRAFT.value)
    failed_step: Mapped[str | None] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)


class ResearchRun(TimestampMixin, Base):
    __tablename__ = "research_runs"
    __table_args__ = (CheckConstraint(_in("state", StepState), name="state"),)

    project_id: Mapped[uuid.UUID] = _project_fk()
    query: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(16), default=StepState.PENDING.value)
    queries_run: Mapped[list[Any]] = mapped_column(default=list)
    summary: Mapped[str | None] = mapped_column(Text)


class Topic(TimestampMixin, Base):
    __tablename__ = "topics"

    research_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("research_runs.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID] = _project_fk()
    title: Mapped[str] = mapped_column(String(300))
    angle: Mapped[str] = mapped_column(Text, default="")
    rationale: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list[Any]] = mapped_column(default=list)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    is_custom: Mapped[bool] = mapped_column(Boolean, default=False)


class Hook(TimestampMixin, Base):
    __tablename__ = "hooks"
    __table_args__ = (CheckConstraint(_in("style", HookStyle), name="style"),)

    project_id: Mapped[uuid.UUID] = _project_fk()
    text: Mapped[str] = mapped_column(String(300))
    style: Mapped[str] = mapped_column(String(24))
    score: Mapped[float | None] = mapped_column(Float)


class Script(TimestampMixin, Base):
    __tablename__ = "scripts"
    __table_args__ = (UniqueConstraint("project_id", "version", name="project_version"),)

    project_id: Mapped[uuid.UUID] = _project_fk()
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(300))
    language: Mapped[str] = mapped_column(String(35))
    call_to_action: Mapped[str | None] = mapped_column(Text)
    est_total_seconds: Mapped[float] = mapped_column(Float)


class Scene(TimestampMixin, Base):
    __tablename__ = "scenes"
    __table_args__ = (UniqueConstraint("script_id", "position", name="script_position"),)

    script_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scripts.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    lines: Mapped[list[Any]] = mapped_column(default=list)  # [{speaker, text}], ADR 0005
    visual_description: Mapped[str] = mapped_column(String(600))
    on_screen_text: Mapped[str | None] = mapped_column(String(600))
    search_keywords: Mapped[list[Any]] = mapped_column(default=list)
    est_duration_s: Mapped[float] = mapped_column(Float)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)

    @property
    def narration(self) -> str:
        return narration_of(self.lines)


class Asset(TimestampMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (CheckConstraint(_in("kind", AssetKind), name="kind"),)

    scene_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scenes.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    provider_asset_id: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(8))
    source_url: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(String(512))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    duration_s: Mapped[float | None] = mapped_column(Float)
    attribution: Mapped[dict[str, Any]] = mapped_column(default=dict)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False)
    rank: Mapped[int] = mapped_column(Integer, default=0)


class Voiceover(TimestampMixin, Base):
    __tablename__ = "voiceovers"

    scene_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("scenes.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    line_index: Mapped[int] = mapped_column(Integer, default=0)
    speaker: Mapped[str] = mapped_column(String(64), default=NARRATOR)
    voice_id: Mapped[str] = mapped_column(String(128))
    text_hash: Mapped[str] = mapped_column(String(64), index=True)
    storage_key: Mapped[str] = mapped_column(String(512))
    audio_format: Mapped[str] = mapped_column(String(8))
    duration_s: Mapped[float] = mapped_column(Float)
    word_timings: Mapped[list[Any]] = mapped_column(default=list)
    timings_estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    characters_used: Mapped[int] = mapped_column(Integer)


class RenderJob(TimestampMixin, Base):
    __tablename__ = "render_jobs"
    __table_args__ = (CheckConstraint(_in("state", StepState), name="state"),)

    project_id: Mapped[uuid.UUID] = _project_fk()
    script_version: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(16), default=StepState.PENDING.value)
    output_key: Mapped[str | None] = mapped_column(String(512))
    thumbnail_key: Mapped[str | None] = mapped_column(String(512))
    duration_s: Mapped[float | None] = mapped_column(Float)
    progress: Mapped[dict[str, Any]] = mapped_column(default=lambda: {"done": 0, "total": 0})
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StepExecution(TimestampMixin, Base):
    __tablename__ = "step_executions"
    __table_args__ = (
        UniqueConstraint("project_id", "step", "input_hash", name="project_step_input"),
        CheckConstraint(_in("step", StepName), name="step"),
        CheckConstraint(_in("state", StepState), name="state"),
    )

    project_id: Mapped[uuid.UUID] = _project_fk()
    step: Mapped[str] = mapped_column(String(16))
    input_hash: Mapped[str] = mapped_column(String(64))
    state: Mapped[str] = mapped_column(String(16))
    output_ref: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[str | None] = mapped_column(String(40))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UsageRecord(TimestampMixin, Base):
    __tablename__ = "usage_records"
    __table_args__ = (CheckConstraint(_in("unit_type", UnitType), name="unit_type"),)

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(32))
    operation: Mapped[str] = mapped_column(String(64))
    units: Mapped[float] = mapped_column(Float)
    unit_type: Mapped[str] = mapped_column(String(16))
    est_cost_usd: Mapped[float | None] = mapped_column(Float)
