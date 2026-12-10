"""Voiceover queries: the per-line cache (VOX-2) and the rows of a script (VOX-7)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.db.models import Scene, Script, Voiceover


async def cached_voiceover(
    session: AsyncSession, project_id: UUID, *, text_hash: str, voice_id: str
) -> Voiceover | None:
    """The newest voiceover of this project with the same text hash and voice, if any.

    Scene ids change with every script version, so the lookup goes through the project.
    """
    row: Voiceover | None = await session.scalar(
        select(Voiceover)
        .join(Scene, Scene.id == Voiceover.scene_id)
        .join(Script, Script.id == Scene.script_id)
        .where(
            Script.project_id == project_id,
            Voiceover.text_hash == text_hash,
            Voiceover.voice_id == voice_id,
        )
        .order_by(Voiceover.created_at.desc())
        .limit(1)
    )
    return row


async def scene_voice_lines(session: AsyncSession, scene: Scene) -> list[Voiceover] | None:
    """The newest voiceover of each line of `scene`, in line order; None if a line has none."""
    rows = await session.scalars(
        select(Voiceover)
        .where(Voiceover.scene_id == scene.id)
        .order_by(Voiceover.line_index, Voiceover.created_at.desc())
    )
    newest: dict[int, Voiceover] = {}
    for row in rows:
        newest.setdefault(row.line_index, row)
    lines = [newest.get(index) for index in range(len(scene.lines))]
    if any(line is None for line in lines):
        return None
    return [line for line in lines if line is not None]
