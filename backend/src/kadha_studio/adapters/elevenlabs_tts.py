"""`TtsProvider` on ElevenLabs (PRD 12, spec W5 3.3) over plain HTTP with `httpx`.

Calls the timestamps variant of text to speech and turns the character alignment into word
timings. If the plan or the API rejects the primary model, it retries once with the fallback
model and logs it (VOX-5). The language is not sent: the multilingual models detect it.
"""

import base64
from typing import Any

import httpx
import structlog

from kadha_studio.core.alignment import words_from_characters
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import SpeechResult, WordTiming

log = structlog.get_logger(__name__)

BASE_URL = "https://api.elevenlabs.io"
OUTPUT_FORMAT = "mp3_44100_128"
MP3_BITS_PER_SECOND = 128_000
TIMEOUT_S = 30.0
MODEL_REJECTION_STATUSES = frozenset({400, 403, 404, 422})


class ModelRejectedError(Exception):
    """ElevenLabs refused the model itself (not on the plan, unknown, or not for this voice)."""


class ElevenLabsTts:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        fallback_model: str | None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._fallback = fallback_model
        self._client = http_client or httpx.AsyncClient(base_url=BASE_URL, timeout=TIMEOUT_S)

    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult:
        primary = model or self._model
        try:
            return await self._synthesize(text, voice_id, primary)
        except ModelRejectedError as exc:
            fallback = self._fallback
            if not fallback or fallback == primary:
                raise KadhaError(
                    ErrorCode.PROVIDER_REJECTED, f"ElevenLabs rejected model {primary}: {exc}"
                ) from exc
            log.warning("tts.model_fallback", requested=primary, fallback=fallback, reason=str(exc))
            try:
                return await self._synthesize(text, voice_id, fallback)
            except ModelRejectedError as again:
                raise KadhaError(
                    ErrorCode.PROVIDER_REJECTED,
                    f"ElevenLabs rejected both {primary} and {fallback}: {again}",
                ) from again

    async def _synthesize(self, text: str, voice_id: str, model: str) -> SpeechResult:
        try:
            response = await self._client.post(
                f"{BASE_URL}/v1/text-to-speech/{voice_id}/with-timestamps",
                params={"output_format": OUTPUT_FORMAT},
                headers={"xi-api-key": self._api_key},
                json={"text": text, "model_id": model},
                timeout=TIMEOUT_S,
            )
        except httpx.TransportError as exc:  # timeouts and connection failures
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, f"ElevenLabs unreachable: {type(exc).__name__}"
            ) from exc
        if response.status_code != 200:
            raise _error(response, model)
        try:
            body: dict[str, Any] = response.json()
            audio = base64.b64decode(body["audio_base64"])
        except (ValueError, KeyError, TypeError) as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, "ElevenLabs returned an unreadable response"
            ) from exc
        timings = _timings(body.get("alignment") or body.get("normalized_alignment"))
        return SpeechResult(
            audio=audio,
            audio_format="mp3",
            duration_s=_duration(audio, timings),
            word_timings=timings,
            characters_used=len(text),
            model=model,
        )


def _timings(alignment: dict[str, Any] | None) -> list[WordTiming]:
    if not alignment:
        return []
    try:
        return words_from_characters(
            alignment["characters"],
            alignment["character_start_times_seconds"],
            alignment["character_end_times_seconds"],
        )
    except (KeyError, TypeError, ValueError):
        log.warning("tts.alignment_unusable")
        return []  # the caller spreads the words evenly (spec W5 3.2.7)


def _duration(audio: bytes, timings: list[WordTiming]) -> float:
    estimate = len(audio) * 8 / MP3_BITS_PER_SECOND  # constant bit rate
    last = timings[-1].end_s if timings else 0.0
    return round(max(estimate, last), 3)


def _detail(response: httpx.Response) -> tuple[str, str]:
    """(status, message) from ElevenLabs' `{"detail": {...}}` error body, if any."""
    try:
        detail = response.json().get("detail")
    except ValueError:
        return "", response.text[:300]
    if isinstance(detail, dict):
        return str(detail.get("status", "")), str(detail.get("message", ""))
    return "", str(detail or "")[:300]


def _error(response: httpx.Response, model: str) -> Exception:
    code = response.status_code
    status, message = _detail(response)
    summary = f"HTTP {code} {status}: {message}".strip()
    if code == 429:
        return KadhaError(ErrorCode.PROVIDER_RATE_LIMITED, f"ElevenLabs rate limit: {summary}")
    if code >= 500:
        return KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, f"ElevenLabs error: {summary}")
    if code == 401:
        return KadhaError(ErrorCode.PROVIDER_REJECTED, "ElevenLabs rejected the API key")
    text = f"{status} {message}".lower()
    if code in MODEL_REJECTION_STATUSES and ("model" in text or model.lower() in text):
        return ModelRejectedError(summary)
    return KadhaError(ErrorCode.PROVIDER_REJECTED, f"ElevenLabs refused the request: {summary}")
