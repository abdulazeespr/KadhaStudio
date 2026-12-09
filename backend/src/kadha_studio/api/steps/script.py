"""Script step, walking-skeleton version (spec W2 3.3). Weeks 3-4 add SCR-* validation."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.db.models import Hook, Scene, Script, Topic
from kadha_studio.db.projects import get_project, latest_script
from kadha_studio.db.step_runner import StepHandler
from kadha_studio.prompts.schemas import HookSet, ScriptOutput

HOOKS_SYSTEM = "Write 5 to 10 hooks of at most 20 words for a short vertical video."
SCRIPT_SYSTEM = (
    "Write a short vertical video script of 5 to 10 scenes. Each scene has narration, a visual "
    "description, optional on-screen text, 2 to 4 English search keywords and a duration."
)


async def _topic(container: Container, project_id: UUID) -> tuple[dict[str, str], str, int]:
    async with container.sessions() as session:
        project = await get_project(session, project_id)
        chosen: Topic | None = (
            await session.get(Topic, project.selected_topic_id)
            if project.selected_topic_id
            else None
        )
        if chosen is not None:
            topic = {"title": chosen.title, "angle": chosen.angle}
        elif project.topic_input:
            topic = {"title": project.topic_input, "angle": ""}
        else:
            raise KadhaError(
                ErrorCode.INVALID_STATE, "Select a topic or set topic_input before scripting"
            )
        return topic, project.language, project.target_seconds


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    topic, language, target_seconds = await _topic(container, project_id)
    inputs = {"topic": topic, "language": language, "target_seconds": target_seconds}
    user = (
        f"Topic: {topic['title']}\nAngle: {topic['angle']}\nLanguage: {language}\n"
        f"Target length: {target_seconds} seconds"
    )

    async def handler() -> OutputRef:
        llm = container.providers.llm
        hooks = await llm.generate(system=HOOKS_SYSTEM, user=user, schema=HookSet)
        draft = await llm.generate(system=SCRIPT_SYSTEM, user=user, schema=ScriptOutput)
        async with container.sessions() as session:
            project = await get_project(session, project_id, lock=True)
            # Distinct timestamps keep hooks listed in generation order (one transaction would
            # otherwise give them all the same now()).
            created = datetime.now(UTC)
            hook_rows = [
                Hook(
                    project_id=project_id,
                    text=h.text,
                    style=h.style,
                    created_at=created + timedelta(microseconds=i),
                )
                for i, h in enumerate(hooks.hooks)
            ]
            session.add_all(hook_rows)
            previous = await latest_script(session, project_id)
            script = Script(
                project_id=project_id,
                version=(previous.version + 1) if previous else 1,
                title=draft.title,
                language=language,
                call_to_action=draft.call_to_action,
                est_total_seconds=sum(s.est_duration_s for s in draft.scenes),
            )
            session.add(script)
            await session.flush()
            session.add_all(
                Scene(
                    script_id=script.id,
                    position=position,
                    narration=scene.narration,
                    visual_description=scene.visual_description,
                    on_screen_text=scene.on_screen_text,
                    search_keywords=scene.search_keywords,
                    est_duration_s=scene.est_duration_s,
                    locked=False,
                )
                for position, scene in enumerate(draft.scenes)
            )
            if project.selected_hook_id is None and hook_rows:
                project.selected_hook_id = hook_rows[0].id
            await session.commit()
            return {"script_id": str(script.id), "version": script.version}

    return inputs, handler
