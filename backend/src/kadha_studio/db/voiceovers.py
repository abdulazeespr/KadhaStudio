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
