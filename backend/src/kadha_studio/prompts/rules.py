"""Range checks on LLM output (PRD 13.2). Each check returns problems, empty when valid.

The problems are written for the model: they are appended to the prompt on the one retry.
"""

from collections.abc import Collection, Mapping

from kadha_studio.core.text import word_count
from kadha_studio.prompts.schemas import (
    HookSet,
    ResearchOutput,
    SceneDraft,
    ScriptOutput,
    TopicIdea,
)

MIN_TOPICS, MAX_TOPICS = 5, 8  # RES-2
MIN_HOOKS, MAX_HOOKS = 5, 10  # SCR-1
MAX_HOOK_WORDS = 20
MIN_SCENES, MAX_SCENES = 5, 10  # SCR-3
MIN_SCENE_S, MAX_SCENE_S = 3.0, 15.0
DURATION_TOLERANCE = 0.15
MIN_KEYWORDS, MAX_KEYWORDS = 2, 4  # SCR-4


def _norm(title: str) -> str:
    return " ".join(title.casefold().split())


def select_topics(
    output: ResearchOutput, retrieved: Mapping[str, str], exclude_titles: Collection[str]
) -> list[TopicIdea]:
    """Ideas that cite at least one retrieved URL (others dropped, RES-2) and have a new title
    (RES-6), at most 8."""
    seen = {_norm(t) for t in exclude_titles}
    kept: list[TopicIdea] = []
    for idea in output.topics:
        urls = list(dict.fromkeys(u for u in idea.source_urls if u in retrieved))
        key = _norm(idea.title)
        if not urls or not key or key in seen:
            continue
        seen.add(key)
        kept.append(idea.model_copy(update={"source_urls": urls}))
    return kept[:MAX_TOPICS]


def check_research(
    output: ResearchOutput, retrieved: Mapping[str, str], exclude_titles: Collection[str]
) -> list[str]:
    usable = len(select_topics(output, retrieved, exclude_titles))
    if usable >= MIN_TOPICS:
        return []
    return [
        f"Only {usable} ideas were usable. Return {MIN_TOPICS} to {MAX_TOPICS} distinct ideas; "
        "each must cite at least one URL copied exactly from the search results, and none may "
        "repeat an excluded title."
    ]


def check_hooks(hooks: HookSet) -> list[str]:
    problems: list[str] = []
    count = len(hooks.hooks)
    if not MIN_HOOKS <= count <= MAX_HOOKS:
        problems.append(f"Return {MIN_HOOKS} to {MAX_HOOKS} hooks; you returned {count}.")
    for i, hook in enumerate(hooks.hooks, start=1):
        words = word_count(hook.text)
        if words == 0:
            problems.append(f"Hook {i} is empty.")
        elif words > MAX_HOOK_WORDS:
            problems.append(f"Hook {i} has {words} words; the limit is {MAX_HOOK_WORDS}.")
    return problems


def duration_bounds(target_seconds: int) -> tuple[float, float]:
    return (
        round(target_seconds * (1 - DURATION_TOLERANCE), 1),
        round(target_seconds * (1 + DURATION_TOLERANCE), 1),
    )


def check_script(script: ScriptOutput, target_seconds: int) -> list[str]:
    problems: list[str] = []
    count = len(script.scenes)
    if not MIN_SCENES <= count <= MAX_SCENES:
        problems.append(f"Return {MIN_SCENES} to {MAX_SCENES} scenes; you returned {count}.")
    if not script.title.strip():
        problems.append("The title is empty.")
    for i, scene in enumerate(script.scenes, start=1):
        problems += check_scene(scene, i)
    low, high = duration_bounds(target_seconds)
    total = sum(s.est_duration_s for s in script.scenes)
    if not low <= total <= high:
        problems.append(
            f"Scene durations add up to {total:g} s; they must add up to {low:g}-{high:g} s "
            f"(target {target_seconds} s)."
        )
    return problems


def check_scene(scene: SceneDraft, number: int = 1) -> list[str]:
    """SCR-3 and SCR-4 rules for one scene; `number` is 1-based, for the messages."""
    i = number
    problems: list[str] = []
    if not scene.narration.strip():
        problems.append(f"Scene {i} has no narration.")
    if not scene.visual_description.strip():
        problems.append(f"Scene {i} has no visual_description.")
    if not MIN_SCENE_S <= scene.est_duration_s <= MAX_SCENE_S:
        problems.append(
            f"Scene {i} est_duration_s is {scene.est_duration_s:g}; "
            f"it must be {MIN_SCENE_S:g} to {MAX_SCENE_S:g}."
        )
    keywords = [k for k in scene.search_keywords if k.strip()]
    if not MIN_KEYWORDS <= len(keywords) <= MAX_KEYWORDS:
        problems.append(
            f"Scene {i} has {len(keywords)} search_keywords; give {MIN_KEYWORDS} to {MAX_KEYWORDS}."
        )
    non_english = [k for k in keywords if not k.isascii()]
    if non_english:
        problems.append(f"Scene {i} search_keywords must be English: {', '.join(non_english)}.")
    return problems
