"""Domain enumerations shared by every layer (PRD section 8)."""

from enum import StrEnum
from uuid import UUID

# AUTH-1: with AUTH_MODE=none every row belongs to this user. The initial migration seeds it.
FIXED_USER_ID = UUID("00000000-0000-4000-8000-000000000001")
FIXED_USER_EMAIL = "owner@kadha.local"


class ProjectStatus(StrEnum):
    DRAFT = "DRAFT"
    RESEARCHED = "RESEARCHED"
    SCRIPTED = "SCRIPTED"
    VOICED = "VOICED"
    ASSEMBLED = "ASSEMBLED"
    RENDERED = "RENDERED"
    FAILED = "FAILED"


class StepName(StrEnum):
    RESEARCH = "research"
    SCRIPT = "script"
    VOICEOVER = "voiceover"
    ASSETS = "assets"
    RENDER = "render"


class StepState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class HookStyle(StrEnum):
    QUESTION = "question"
    BOLD_CLAIM = "bold_claim"
    PATTERN_INTERRUPT = "pattern_interrupt"
    STORY = "story"
    STAT = "stat"


class AssetKind(StrEnum):
    VIDEO = "video"
    IMAGE = "image"


class UnitType(StrEnum):
    CALLS = "calls"
    CHARACTERS = "characters"
    CREDITS = "credits"
    SECONDS = "seconds"
