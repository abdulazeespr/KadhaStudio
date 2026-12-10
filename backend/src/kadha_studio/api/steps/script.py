"""Script step (PRD 9.2, SCR-1, SCR-3, SCR-4): hooks, then a script that opens with the top hook.

The user can pick or edit another hook afterwards (SCR-2, ADR 0002); that writes a new script
version whose scene 0 opens with the chosen hook.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.lines import single_line
from kadha_studio.core.text import ensure_opening, estimate_seconds
from kadha_studio.db.models import Hook, Topic
from kadha_studio.db.projects import get_project
from kadha_studio.db.scripts import SceneValues, add_script_version
from kadha_studio.db.step_runner import StepHandler
from kadha_studio.prompts.generation import generate_checked
from kadha_studio.prompts.render import VERSIONS, render
from kadha_studio.prompts.rules import (
    DURATION_TOLERANCE,
    check_hooks,
    check_script,
    duration_bounds,
)
from kadha_studio.prompts.schemas import HookSet, SceneDraft, ScriptOutput

PROMPTS = ("hooks", "script")


async def _topic(container: Container, project_id: UUID) -> tuple[dict[str, str], str, int]:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        chosen: Topic | None = (
            await session.get(Topic, project.selected_topic_id)
            if project.selected_topic_id
            else None
        )
        if chosen is not None:
            topic = {"title": chosen.title, "angle": chosen.angle, "rationale": chosen.rationale}
        elif project.topic_input:
            topic = {"title": project.topic_input, "angle": "", "rationale": ""}
        else:
            raise KadhaError(
                ErrorCode.INVALID_STATE, "Select a topic or set topic_input before scripting"
            )
        return topic, project.language, project.target_seconds


def _opening_scene(scene: SceneDraft, hook: str) -> SceneValues:
    """Scene 0 must begin with the hook (SCR-3). If the model left it out, prepend it."""
    narration = ensure_opening(scene.narration, hook)
    duration = scene.est_duration_s
    if narration != scene.narration:
        duration = round(duration + estimate_seconds(hook), 1)
    return _values(scene, lines=single_line(narration), est_duration_s=duration)


def _values(scene: SceneDraft, **changes: Any) -> SceneValues:
    base = SceneValues(
        lines=single_line(scene.narration),
        visual_description=scene.visual_description.strip(),
        on_screen_text=(scene.on_screen_text or "").strip() or None,
        search_keywords=[k.strip() for k in scene.search_keywords if k.strip()],
        est_duration_s=scene.est_duration_s,
    )
    return replace(base, **changes)


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    topic, language, target_seconds = await _topic(container, project_id)
    inputs = {
        "topic": topic,
        "language": language,
        "target_seconds": target_seconds,
        "prompts": {name: VERSIONS[name] for name in PROMPTS},
    }

    async def handler() -> OutputRef:
        llm = container.providers.llm
        hooks = await generate_checked(
            llm,
            render(
                "hooks",
                language=language,
                target_seconds=target_seconds,
                title=topic["title"],
                angle=topic["angle"],
                rationale=topic["rationale"],
            ),
            HookSet,
            check_hooks,
            temperature=0.9,
        )
        top_hook = hooks.hooks[0].text.strip()
        low, high = duration_bounds(target_seconds)
        draft = await generate_checked(
            llm,
            render(
                "script",
                language=language,
                target_seconds=target_seconds,
                tolerance_s=round(target_seconds * DURATION_TOLERANCE),
                min_total_s=low,
                max_total_s=high,
                hook=top_hook,
                title=topic["title"],
                angle=topic["angle"],
                rationale=topic["rationale"],
            ),
            ScriptOutput,
            lambda out: check_script(out, target_seconds),
        )
        scenes = [_opening_scene(draft.scenes[0], top_hook)]
        scenes += [_values(s) for s in draft.scenes[1:]]

        async with container.sessions() as session:
            project = await get_project(session, project_id, lock=True)
            # Distinct timestamps keep hooks listed in generation order (one transaction would
            # otherwise give them all the same now()).
            created = datetime.now(UTC)
            hook_rows = [
                Hook(
                    project_id=project_id,
                    text=h.text.strip(),
                    style=h.style,
                    created_at=created + timedelta(microseconds=i),
                )
                for i, h in enumerate(hooks.hooks)
            ]
            session.add_all(hook_rows)
            script = await add_script_version(
                session,
                project_id,
                title=draft.title.strip(),
                language=language,
                call_to_action=(draft.call_to_action or "").strip() or None,
                scenes=scenes,
            )
            project.selected_hook_id = hook_rows[0].id  # the hook scene 0 opens with
            await session.commit()
            return {"script_id": str(script.id), "version": script.version}

    return inputs, handler
