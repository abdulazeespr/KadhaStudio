"""ElevenLabsTts against a mocked HTTP transport (W5-AC7, W5-AC14, PRD 12)."""

import base64
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from structlog.testing import capture_logs

from kadha_studio.adapters.elevenlabs_tts import ElevenLabsTts
from kadha_studio.core.errors import ErrorCode, KadhaError

AUDIO = b"\xff\xfb" + b"\x00" * 15_998  # 16,000 bytes of "MP3" = 1.0 s at 128 kbit/s
TEXT = "Hi, there."


def ok_body(text: str = TEXT, step: float = 0.1) -> dict[str, Any]:
    chars = list(text)
    return {
        "audio_base64": base64.b64encode(AUDIO).decode(),
        "alignment": {
            "characters": chars,
            "character_start_times_seconds": [i * step for i in range(len(chars))],
            "character_end_times_seconds": [(i + 1) * step for i in range(len(chars))],
        },
        "normalized_alignment": None,
    }


def model_rejected() -> httpx.Response:
    return httpx.Response(
        400,
        json={
            "detail": {
                "status": "model_not_available",
                "message": "The model eleven_v4 is not available on your plan.",
            }
        },
    )


def make(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    fallback: str | None = "eleven_multilingual_v2",
) -> tuple[ElevenLabsTts, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    tts = ElevenLabsTts(
        api_key="el-test", model="eleven_v4", fallback_model=fallback, http_client=client
    )
    return tts, seen


def sent_model(request: httpx.Request) -> str:
    return str(json.loads(request.content)["model_id"])


async def test_request_shape_and_word_timings() -> None:
    tts, seen = make(lambda _: httpx.Response(200, json=ok_body()))
    result = await tts.synthesize(text=TEXT, language="en", voice_id="voice-1")

    (request,) = seen
    assert request.method == "POST"
    assert request.url.path == "/v1/text-to-speech/voice-1/with-timestamps"
    assert request.url.params["output_format"] == "mp3_44100_128"
    assert request.headers["xi-api-key"] == "el-test"
    assert json.loads(request.content) == {"text": TEXT, "model_id": "eleven_v4"}

    assert result.audio == AUDIO
    assert result.audio_format == "mp3"
    assert result.model == "eleven_v4"
    assert result.characters_used == len(TEXT)
    assert [(t.word, t.start_s, t.end_s) for t in result.word_timings] == [
        ("Hi,", 0.0, 0.3),
        ("there.", 0.4, 1.0),
    ]
    assert result.duration_s == 1.0


async def test_explicit_model_wins_over_the_default() -> None:
    tts, seen = make(lambda _: httpx.Response(200, json=ok_body()))
    result = await tts.synthesize(text=TEXT, language="en", voice_id="v", model="eleven_flash")
    assert sent_model(seen[0]) == result.model == "eleven_flash"


async def test_falls_back_when_the_model_is_rejected_and_logs_it() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if sent_model(request) == "eleven_v4":
            return model_rejected()
        return httpx.Response(200, json=ok_body())

    tts, seen = make(handler)
    with capture_logs() as logs:
        result = await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert [sent_model(r) for r in seen] == ["eleven_v4", "eleven_multilingual_v2"]
    assert result.model == "eleven_multilingual_v2"
    (event,) = [e for e in logs if e["event"] == "tts.model_fallback"]
    assert (event["requested"], event["fallback"]) == ("eleven_v4", "eleven_multilingual_v2")


async def test_rejected_without_a_fallback_is_not_retried() -> None:
    tts, seen = make(lambda _: model_rejected(), fallback=None)
    with pytest.raises(KadhaError) as caught:
        await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert caught.value.code is ErrorCode.PROVIDER_REJECTED
    assert not caught.value.retryable
    assert len(seen) == 1


async def test_both_models_rejected() -> None:
    tts, seen = make(lambda _: model_rejected())
    with pytest.raises(KadhaError) as caught:
        await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert caught.value.code is ErrorCode.PROVIDER_REJECTED
    assert len(seen) == 2


async def test_missing_alignment_gives_no_timings_and_the_mp3_length() -> None:
    body = ok_body() | {"alignment": None}
    tts, _ = make(lambda _: httpx.Response(200, json=body))
    result = await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert result.word_timings == []
    assert result.duration_s == 1.0


async def test_normalized_alignment_is_used_when_alignment_is_missing() -> None:
    body = ok_body() | {"alignment": None, "normalized_alignment": ok_body()["alignment"]}
    tts, _ = make(lambda _: httpx.Response(200, json=body))
    result = await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert [t.word for t in result.word_timings] == ["Hi,", "there."]


async def test_broken_alignment_gives_no_timings() -> None:
    body = ok_body()
    body["alignment"]["character_end_times_seconds"] = [0.1]
    tts, _ = make(lambda _: httpx.Response(200, json=body))
    result = await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert result.word_timings == []


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (
            httpx.Response(429, json={"detail": {"status": "too_many_concurrent_requests"}}),
            ErrorCode.PROVIDER_RATE_LIMITED,
        ),
        (httpx.Response(500, text="boom"), ErrorCode.PROVIDER_UNAVAILABLE),
        (httpx.Response(503, json={}), ErrorCode.PROVIDER_UNAVAILABLE),
        (
            httpx.Response(401, json={"detail": {"status": "invalid_api_key"}}),
            ErrorCode.PROVIDER_REJECTED,
        ),
        (
            httpx.Response(422, json={"detail": [{"msg": "text too long"}]}),
            ErrorCode.PROVIDER_REJECTED,
        ),
        (httpx.Response(200, json={"no_audio": True}), ErrorCode.PROVIDER_UNAVAILABLE),
    ],
)
async def test_error_mapping(response: httpx.Response, code: ErrorCode) -> None:
    tts, seen = make(lambda _: response)
    with pytest.raises(KadhaError) as caught:
        await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert caught.value.code is code
    assert len(seen) == 1  # none of these is a model rejection, so no fallback call


async def test_timeout_is_unavailable_and_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    tts, _ = make(handler)
    with pytest.raises(KadhaError) as caught:
        await tts.synthesize(text=TEXT, language="en", voice_id="v")
    assert caught.value.code is ErrorCode.PROVIDER_UNAVAILABLE
    assert caught.value.retryable
