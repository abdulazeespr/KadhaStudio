"""Configured voices for the voiceover dropdown (VOX-4, spec W5 3.5)."""

from fastapi import APIRouter

from kadha_studio.api import schemas
from kadha_studio.api.projects import Deps
from kadha_studio.api.steps.voiceover import FAKE_VOICE_ID

router = APIRouter(tags=["voices"])


@router.get("/voices", response_model=list[schemas.VoiceOut], operation_id="listVoices")
async def list_voices(container: Deps) -> list[schemas.VoiceOut]:
    """`ELEVENLABS_VOICE_IDS` in order; the first is the default."""
    ids = container.settings.elevenlabs_voice_ids or [FAKE_VOICE_ID]
    return [schemas.VoiceOut(id=voice_id, is_default=i == 0) for i, voice_id in enumerate(ids)]
