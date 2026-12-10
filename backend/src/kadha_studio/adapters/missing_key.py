"""Stand-ins for providers whose keys are not set in real mode (spec W5 3.6).

Research and script need only the Gemini and Tavily keys. Without the ElevenLabs or Pexels
key, real mode still starts, and the voiceover or footage step fails with a clear,
non-retryable error instead of silently using a fake.
"""

from typing import Literal

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import SpeechResult, StockAsset


def _missing(names: str, step: str) -> KadhaError:
    return KadhaError(
        ErrorCode.PROVIDER_REJECTED,
        f"{names} not set: add it to .env and restart to run the {step} step "
        "(or use PROVIDER_MODE=fake)",
    )


class MissingKeyTts:
    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult:
        raise _missing("ELEVENLABS_API_KEY or ELEVENLABS_VOICE_IDS is", "voiceover")


class MissingKeyStock:
    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Literal["portrait", "landscape"] = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]:
        raise _missing("PEXELS_API_KEY is", "footage")

    async def download(self, asset: StockAsset) -> bytes:
        raise _missing("PEXELS_API_KEY is", "footage")
