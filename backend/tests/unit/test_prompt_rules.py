"""Range checks on LLM output (RES-2, RES-6, SCR-1, SCR-3, SCR-4; PRD 13.2)."""

from typing import Any

import pytest

from kadha_studio.adapters.fakes.llm import load_fixture
from kadha_studio.prompts.rules import (
    check_hooks,
    check_research,
    check_script,
    duration_bounds,
    select_topics,
)
from kadha_studio.prompts.schemas import HookSet, ResearchOutput, ScriptOutput, TopicIdea

RETRIEVED = {f"https://r.example/{i}": f"Result {i}" for i in range(1, 9)}


def idea(title: str, *urls: str) -> TopicIdea:
    return TopicIdea(title=title, angle="a", rationale="r", source_urls=list(urls))


def research(*ideas: TopicIdea) -> ResearchOutput:
    return ResearchOutput(topics=list(ideas))


def script(**changes: Any) -> ScriptOutput:
    payload = load_fixture("ScriptOutput")
    assert isinstance(payload, dict)
    return ScriptOutput.model_validate({**payload, **changes})


# --- Research ------------------------------------------------------------------------------


def test_select_topics_drops_urls_outside_the_results() -> None:
    kept = select_topics(
        research(
            idea("A", "https://r.example/1", "https://invented.example/x"),
            idea("B", "https://invented.example/y"),
        ),
        RETRIEVED,
        [],
    )
    assert [t.title for t in kept] == ["A"]
    assert kept[0].source_urls == ["https://r.example/1"]


def test_select_topics_drops_excluded_and_duplicate_titles() -> None:
    url = "https://r.example/2"
    kept = select_topics(
        research(idea("Old idea", url), idea("New idea", url), idea("  new IDEA ", url)),
        RETRIEVED,
        ["old   idea"],
    )
    assert [t.title for t in kept] == ["New idea"]


def test_select_topics_keeps_at_most_eight() -> None:
    ideas = [idea(f"Idea {i}", "https://r.example/1") for i in range(10)]
    assert len(select_topics(research(*ideas), RETRIEVED, [])) == 8


def test_check_research_needs_five_usable_ideas() -> None:
    four = [idea(f"Idea {i}", "https://r.example/1") for i in range(4)]
    assert check_research(research(*four), RETRIEVED, [])
    five = [*four, idea("Idea 5", "https://r.example/3")]
    assert check_research(research(*five), RETRIEVED, []) == []
    assert check_research(research(*five), RETRIEVED, ["Idea 5"])


# --- Hooks ---------------------------------------------------------------------------------


def test_hook_fixture_passes() -> None:
    payload = load_fixture("HookSet")
    assert isinstance(payload, dict)
    assert check_hooks(HookSet.model_validate(payload)) == []


@pytest.mark.parametrize("count", [4, 11])
def test_hook_count_out_of_range(count: int) -> None:
    hooks = HookSet.model_validate({"hooks": [{"text": "Short hook.", "style": "stat"}] * count})
    assert any("5 to 10 hooks" in p for p in check_hooks(hooks))


def test_hook_over_20_words() -> None:
    long = " ".join(["word"] * 21)
    hooks = HookSet.model_validate(
        {"hooks": [{"text": long, "style": "story"}] + [{"text": "Ok.", "style": "stat"}] * 4}
    )
    assert check_hooks(hooks) == ["Hook 1 has 21 words; the limit is 20."]


# --- Script --------------------------------------------------------------------------------


def test_script_fixture_passes_for_60_seconds() -> None:
    assert check_script(script(), 60) == []


def test_duration_bounds_are_15_percent() -> None:
    assert duration_bounds(60) == (51.0, 69.0)


def test_total_duration_outside_tolerance() -> None:
    problems = check_script(script(), 90)
    assert any("must add up to 76.5-103.5 s" in p for p in problems)


def test_scene_rules() -> None:
    scenes = [s.model_dump() for s in script().scenes]
    scenes[0]["est_duration_s"] = 2
    scenes[1]["search_keywords"] = ["only one"]
    scenes[2]["search_keywords"] = ["നീരാളി", "octopus"]
    scenes[3]["visual_description"] = " "
    problems = check_script(script(scenes=scenes), 60)
    assert any(p.startswith("Scene 1 est_duration_s is 2") for p in problems)
    assert any(p.startswith("Scene 2 has 1 search_keywords") for p in problems)
    assert any(p.startswith("Scene 3 search_keywords must be English") for p in problems)
    assert "Scene 4 has no visual_description." in problems


def test_scene_count() -> None:
    scenes = [s.model_dump() for s in script().scenes][:4]
    assert any("5 to 10 scenes" in p for p in check_script(script(scenes=scenes), 60))
