"""Voiceover step (VOX-1 to VOX-5, VOX-7; spec W5 3.2).

One Voiceover row per scene line. A line whose text, language, requested model and voice were
voiced before in this project is copied with no provider call (VOX-2). New characters count
against `DAILY_TTS_CHARACTER_LIMIT`: `prepare` refuses the request with 429 before anything
runs, and the handler checks again before each call (VOX-3).
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.api.container import Container
from kadha_studio.core.domain import UnitType
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.usage import check_daily_limit
from kadha_studio.core.voice import even_timings, voice_text_hash
from kadha_studio.db.models import Voiceover
from kadha_studio.db.projects import get_project, require_script
from kadha_studio.db.step_runner import StepHandler
from kadha_studio.db.usage import TTS_OPERATION, usage_record, used_today
from kadha_studio.db.voiceovers import cached_voiceover

FAKE_VOICE_ID = "fake-voice"
CONTENT_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg"}
TTS_LIMIT_NAME = "voice character"


@dataclass(frozen=True, slots=True)
class LineJob:
    scene_id: UUID
    line_index: int
    speaker: str
    text: str
    text_hash: str


def voice_ids(container: Container) -> list[str]:
    """Voices that POST /voiceover accepts, as GET /voices lists them; first is default."""
    return container.settings.elevenlabs_voice_ids or [FAKE_VOICE_ID]


def _voice_id(container: Container, requested: str | None) -> str:
    configured = voice_ids(container)
    if requested is None:
        return configured[0]
    if requested not in configured:
        raise KadhaError(
            ErrorCode.VALIDATION_ERROR,
            f"Unknown voice id {requested!r}",
            details={"voice_ids": configured},
        )
    return requested


async def _check_limit(container: Container, session: AsyncSession, characters: int) -> None:
    used = await used_today(session, operation=TTS_OPERATION, unit_type=UnitType.CHARACTERS)
    check_daily_limit(
        used=used,
        needed=characters,
        limit=container.settings.daily_tts_character_limit,
        what=TTS_LIMIT_NAME,
    )


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    voice_id = _voice_id(container, data.get("voice_id"))
    model = container.settings.elevenlabs_model
    async with container.sessions() as session:
        language = (await get_project(session, project_id)).language
        script, scenes = await require_script(session, project_id)
        jobs = [
            LineJob(
                scene_id=scene.id,
                line_index=index,
                speaker=str(line["speaker"]),
                text=str(line["text"]),
                text_hash=voice_text_hash(str(line["text"]), language, model),
            )
            for scene in scenes
            for index, line in enumerate(scene.lines)
        ]
        uncached = 0
        for job in jobs:
            hit = await cached_voiceover(
                session, project_id, text_hash=job.text_hash, voice_id=voice_id
            )
            uncached += 0 if hit else len(job.text)
        await _check_limit(container, session, uncached)  # 429 before the step starts
    inputs = {
        "script_id": script.id,
        "lines": [(j.scene_id, j.line_index, j.speaker, j.text_hash) for j in jobs],
        "voice_id": voice_id,
        "model": model,
        "language": language,
    }

    async def handler() -> OutputRef:
        ids = [
            str(await _voice_line(container, project_id, job, voice_id, model, language))
            for job in jobs
        ]
        return {"voiceover_ids": ids}

    return inputs, handler


async def _voice_line(
    container: Container,
    project_id: UUID,
    job: LineJob,
    voice_id: str,
    model: str,
    language: str,
) -> UUID:
    async with container.sessions() as session:
        hit = await cached_voiceover(
            session, project_id, text_hash=job.text_hash, voice_id=voice_id
        )
        if hit is not None and (hit.scene_id, hit.line_index) == (job.scene_id, job.line_index):
            return hit.id  # voiced by an earlier, interrupted attempt of this same step
        if hit is not None:
            row = _copy(hit, job)
            session.add(row)
            await session.commit()
            return row.id
        await _check_limit(container, session, len(job.text))

    speech = await container.providers.tts.synthesize(
        text=job.text, language=language, voice_id=voice_id, model=model
    )
    timings, estimated = speech.word_timings, False
    if not timings:
        timings, estimated = even_timings(job.text, speech.duration_s), True
    key = f"projects/{project_id}/voice/{job.text_hash}-{voice_id}.{speech.audio_format}"
    await container.providers.storage.put(key, speech.audio, CONTENT_TYPES[speech.audio_format])
    provider = container.tts_provider_name
    async with container.sessions() as session:
        row = Voiceover(
            scene_id=job.scene_id,
            line_index=job.line_index,
            speaker=job.speaker,
            provider=provider,
            model=speech.model,
            voice_id=voice_id,
            text_hash=job.text_hash,
            storage_key=key,
            audio_format=speech.audio_format,
            duration_s=speech.duration_s,
            word_timings=[t.model_dump() for t in timings],
            timings_estimated=estimated,
            characters_used=speech.characters_used,
        )
        session.add(row)
        session.add(
            usage_record(
                project_id=project_id,
                provider=provider,
                operation=TTS_OPERATION,
                units=speech.characters_used,
                unit_type=UnitType.CHARACTERS,
            )
        )
        await session.commit()
        return row.id


def _copy(source: Voiceover, job: LineJob) -> Voiceover:
    """The cached audio for a line of the new script version (no provider call, no usage)."""
    return Voiceover(
        scene_id=job.scene_id,
        line_index=job.line_index,
        speaker=job.speaker,
        provider=source.provider,
        model=source.model,
        voice_id=source.voice_id,
        text_hash=source.text_hash,
        storage_key=source.storage_key,
        audio_format=source.audio_format,
        duration_s=source.duration_s,
        word_timings=list(source.word_timings),
        timings_estimated=source.timings_estimated,
        characters_used=0,
    )
