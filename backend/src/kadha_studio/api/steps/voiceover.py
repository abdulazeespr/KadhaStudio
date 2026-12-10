"""Voiceover step, walking-skeleton version (spec W2 3.3). Week 5 adds VOX-* caching and limits."""

import hashlib
from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.db.models import Voiceover
from kadha_studio.db.projects import get_project, require_script
from kadha_studio.db.step_runner import StepHandler

FAKE_VOICE_ID = "fake-voice"
CONTENT_TYPES = {"wav": "audio/wav", "mp3": "audio/mpeg"}


def _voice_id(container: Container, requested: str | None) -> str:
    configured = container.settings.elevenlabs_voice_ids
    if requested is None:
        return container.settings.default_voice_id or FAKE_VOICE_ID
    if configured and requested not in configured:
        raise KadhaError(
            ErrorCode.VALIDATION_ERROR,
            f"Unknown voice id {requested!r}",
            details={"voice_ids": configured},
        )
    return requested


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    voice_id = _voice_id(container, data.get("voice_id"))
    model = container.settings.elevenlabs_model
    async with container.sessions() as session:
        language = (await get_project(session, project_id)).language
        script, scenes = await require_script(session, project_id)
        script_id = script.id
        texts = [
            (scene.id, index, str(line["speaker"]), str(line["text"]))
            for scene in scenes
            for index, line in enumerate(scene.lines)
        ]
    inputs = {
        "script_id": script_id,
        "scenes": texts,
        "voice_id": voice_id,
        "model": model,
        "language": language,
    }

    async def handler() -> OutputRef:
        tts, storage = container.providers.tts, container.providers.storage
        ids: list[str] = []
        for scene_id, line_index, speaker, text in texts:
            speech = await tts.synthesize(
                text=text, language=language, voice_id=voice_id, model=model
            )
            key = f"projects/{project_id}/voice/{scene_id}-{line_index}.{speech.audio_format}"
            await storage.put(key, speech.audio, CONTENT_TYPES[speech.audio_format])
            async with container.sessions() as session:
                row = Voiceover(
                    scene_id=scene_id,
                    line_index=line_index,
                    speaker=speaker,
                    provider=container.tts_provider_name,
                    model=speech.model,
                    voice_id=voice_id,
                    text_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    storage_key=key,
                    audio_format=speech.audio_format,
                    duration_s=speech.duration_s,
                    word_timings=[t.model_dump() for t in speech.word_timings],
                    timings_estimated=False,
                    characters_used=speech.characters_used,
                )
                session.add(row)
                await session.commit()
                ids.append(str(row.id))
        return {"voiceover_ids": ids}

    return inputs, handler
