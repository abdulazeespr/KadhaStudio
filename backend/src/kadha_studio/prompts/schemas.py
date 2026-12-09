"""LLM output schemas (PRD section 13.1).

Range rules that need context (total duration against `target_seconds`, hook start of scene 0)
are checked in code by the use case, then retried once (PRD section 13.2).
"""

from typing import Literal

from pydantic import BaseModel


class ResearchPlan(BaseModel):
    """Planner output (PRD 10.2 step 1): up to 3 search queries."""

    queries: list[str]


class ResearchGaps(BaseModel):
    """Optional second round (PRD 10.2 step 2): up to 3 queries that fill gaps; may be empty."""

    queries: list[str]


class TopicIdea(BaseModel):
    title: str
    angle: str
    rationale: str
    source_urls: list[str]  # must be a subset of the run's retrieved URLs


class ResearchOutput(BaseModel):
    topics: list[TopicIdea]  # 5-8


class HookDraft(BaseModel):
    text: str  # <= 20 words
    style: Literal["question", "bold_claim", "pattern_interrupt", "story", "stat"]


class HookSet(BaseModel):
    hooks: list[HookDraft]  # 5-10


class SceneDraft(BaseModel):
    narration: str
    visual_description: str
    on_screen_text: str | None
    search_keywords: list[str]  # 2-4, English
    est_duration_s: float  # 3-15


class ScriptOutput(BaseModel):
    title: str
    scenes: list[SceneDraft]  # 5-10
    call_to_action: str | None
