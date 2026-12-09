"""Stand-ins for real adapters that arrive in week 5 (ElevenLabs, Pexels).

With `PROVIDER_MODE=real` before week 5, research and script use real providers while voiceover
and assets fail with a clear, non-retryable error instead of silently using fakes.
"""

from typing import Literal

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import SpeechResult, StockAsset


def _not_ready(what: str) -> KadhaError:
    return KadhaError(
        ErrorCode.INVALID_STATE,
        f"The real {what} adapter arrives in week 5; use PROVIDER_MODE=fake for this step",
    )


class NotReadyTts:
    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult:
        raise _not_ready("ElevenLabs")


class NotReadyStock:
    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Literal["portrait", "landscape"] = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]:
        raise _not_ready("Pexels")

    async def download(self, asset: StockAsset) -> bytes:
        raise _not_ready("Pexels")
