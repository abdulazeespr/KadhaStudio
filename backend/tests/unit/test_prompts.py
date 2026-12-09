"""Snapshot tests of rendered prompts (PRD 13.2), so prompt changes show in review.

Update after an intended change: `UPDATE_SNAPSHOTS=1 uv run pytest tests/unit/test_prompts.py`.
"""

import os
from pathlib import Path
from typing import Any

import pytest

from kadha_studio.core.ports import SearchResult
from kadha_studio.prompts.render import VERSIONS, Prompt, render
from kadha_studio.prompts.schemas import SceneDraft

SNAPSHOTS = Path(__file__).parent / "snapshots" / "prompts"

RESULTS = [
    SearchResult(title="Octopus anatomy", url="https://example.com/a", snippet="Three hearts."),
    SearchResult(title="Ocean news", url="https://example.com/b", snippet="Blue blood."),
]
TOPIC = {"title": "Why octopuses have three hearts", "angle": "Anatomy", "rationale": "Curious"}

CASES: dict[str, tuple[str, dict[str, Any]]] = {
    "research_plan_topic": (
        "research_plan",
        {"topic": "octopus hearts", "language": "ml", "exclude_titles": ["Old idea"]},
    ),
    "research_plan_explore": (
        "research_plan",
        {"topic": None, "language": "en", "exclude_titles": []},
    ),
    "research_gaps": (
        "research_gaps",
        {"topic": "octopus hearts", "queries_run": ["octopus hearts"], "results": RESULTS},
    ),
    "research_synthesis": (
        "research_synthesis",
        {"topic": None, "language": "en", "exclude_titles": ["Old idea"], "results": RESULTS},
    ),
    "hooks": ("hooks", {"language": "en", "target_seconds": 60, **TOPIC}),
    "script": (
        "script",
        {
            "language": "ml",
            "target_seconds": 60,
            "tolerance_s": 9,
            "min_total_s": 51.0,
            "max_total_s": 69.0,
            "hook": "What if your heart had two backups?",
            **TOPIC,
        },
    ),
    "scene": (
        "scene",
        {
            "language": "en",
            "title": "Why octopuses have three hearts",
            "scenes": [
                SceneDraft(
                    narration=f"Narration {i}.",
                    visual_description="v",
                    on_screen_text=None,
                    search_keywords=["a", "b"],
                    est_duration_s=6,
                )
                for i in range(1, 4)
            ],
            "position": 0,
            "current": SceneDraft(
                narration="Narration 1.",
                visual_description="Octopus on a reef.",
                on_screen_text="3 hearts",
                search_keywords=["octopus", "reef"],
                est_duration_s=6,
            ),
            "target_s": 6,
            "hook": "What if your heart had two backups?",
            "instruction": "Make it funnier",
        },
    ),
}


def as_text(prompt: Prompt) -> str:
    return f"# {prompt.ref}\n## system\n{prompt.system}\n## user\n{prompt.user}\n"


@pytest.mark.parametrize("case", sorted(CASES))
def test_rendered_prompt_matches_snapshot(case: str) -> None:
    name, context = CASES[case]
    text = as_text(render(name, **context))
    path = SNAPSHOTS / f"{case}.txt"
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    assert path.exists(), f"No snapshot {path.name}; run with UPDATE_SNAPSHOTS=1"
    assert text == path.read_text(encoding="utf-8")


def test_every_prompt_in_use_has_a_snapshot() -> None:
    assert {name for name, _ in CASES.values()} == set(VERSIONS)


def test_missing_variables_fail_loudly() -> None:
    with pytest.raises(Exception, match="undefined"):
        render("hooks", language="en")
