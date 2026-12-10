"""Script versions. A change never edits a saved version; it adds the next one (SCR-5)."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.core.lines import Line, lines_from_json, lines_to_json, narration_of
from kadha_studio.db.models import Scene, Script
from kadha_studio.db.projects import latest_script


@dataclass(frozen=True, slots=True)
class SceneValues:
    lines: tuple[Line, ...]
    visual_description: str
    on_screen_text: str | None
    search_keywords: list[str]
    est_duration_s: float
    locked: bool = False

    @property
    def narration(self) -> str:
        return narration_of(self.lines)

    @classmethod
    def of(cls, scene: Scene) -> "SceneValues":
        return cls(
            lines=lines_from_json(scene.lines),
            visual_description=scene.visual_description,
            on_screen_text=scene.on_screen_text,
            search_keywords=list(scene.search_keywords),
            est_duration_s=scene.est_duration_s,
            locked=scene.locked,
        )


async def add_script_version(
    session: AsyncSession,
    project_id: UUID,
    *,
    title: str,
    language: str,
    call_to_action: str | None,
    scenes: list[SceneValues],
) -> Script:
    """Save `scenes` as the project's next script version. The caller commits."""
    previous = await latest_script(session, project_id)
    script = Script(
        project_id=project_id,
        version=(previous.version + 1) if previous else 1,
        title=title,
        language=language,
        call_to_action=call_to_action,
        est_total_seconds=round(sum(s.est_duration_s for s in scenes), 2),
    )
    session.add(script)
    await session.flush()
    session.add_all(
        Scene(
            script_id=script.id,
            position=position,
            lines=lines_to_json(values.lines),
            visual_description=values.visual_description,
            on_screen_text=values.on_screen_text,
            search_keywords=values.search_keywords,
            est_duration_s=values.est_duration_s,
            locked=values.locked,
        )
        for position, values in enumerate(scenes)
    )
    await session.flush()
    return script
