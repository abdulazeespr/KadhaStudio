"""GeminiLlm against a mocked HTTP transport: request shape and error mapping (PRD 12, 9.4)."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from kadha_studio.adapters.gemini_llm import GeminiLlm
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.prompts.schemas import HookSet

GOOD = {"hooks": [{"text": "Three hearts?", "style": "question"}]}


def reply(text: str) -> dict[str, Any]:
    return {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": "STOP"}
        ]
    }


def make(
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[GeminiLlm, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    return GeminiLlm(api_key="test-key", model="gemini-test", http_client=client), seen


async def test_sends_system_schema_and_parses_json() -> None:
    llm, seen = make(lambda _: httpx.Response(200, json=reply(json.dumps(GOOD))))
    hooks = await llm.generate(system="Be brief.", user="Octopus", schema=HookSet, temperature=0.3)
    assert hooks.hooks[0].text == "Three hearts?"

    (request,) = seen
    assert "models/gemini-test:generateContent" in str(request.url)
    assert request.headers.get("x-goog-api-key") == "test-key"
    body = json.loads(request.content)
    assert body["systemInstruction"]["parts"][0]["text"] == "Be brief."
    assert body["contents"][0]["parts"][0]["text"] == "Octopus"
    config = body["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["temperature"] == 0.3
    assert "hooks" in config["responseJsonSchema"]["properties"]
    assert config["thinkingConfig"] == {"thinking_level": "LOW"}  # default: fast JSON tasks


async def test_invalid_json_is_invalid_model_output() -> None:
    llm, _ = make(lambda _: httpx.Response(200, json=reply('{"hooks": [{"text": 1}]}')))
    with pytest.raises(KadhaError) as caught:
        await llm.generate(system="s", user="u", schema=HookSet)
    assert caught.value.code is ErrorCode.INVALID_MODEL_OUTPUT
    assert "hooks.0" in caught.value.message


async def test_empty_answer_is_invalid_model_output() -> None:
    blocked = {
        "candidates": [{"content": {"role": "model", "parts": []}, "finishReason": "SAFETY"}]
    }
    llm, _ = make(lambda _: httpx.Response(200, json=blocked))
    with pytest.raises(KadhaError) as caught:
        await llm.generate(system="s", user="u", schema=HookSet)
    assert caught.value.code is ErrorCode.INVALID_MODEL_OUTPUT


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (429, ErrorCode.PROVIDER_RATE_LIMITED),
        (500, ErrorCode.PROVIDER_UNAVAILABLE),
        (503, ErrorCode.PROVIDER_UNAVAILABLE),
        (400, ErrorCode.PROVIDER_UNAVAILABLE),
    ],
)
async def test_http_errors_map_to_error_codes(status: int, code: ErrorCode) -> None:
    error = {"error": {"code": status, "message": "nope", "status": "SOMETHING"}}
    llm, seen = make(lambda _: httpx.Response(status, json=error))
    with pytest.raises(KadhaError) as caught:
        await llm.generate(system="s", user="u", schema=HookSet)
    assert caught.value.code is code
    assert len(seen) == 1  # no SDK retries; Inngest owns retries


async def test_timeout_is_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    llm, _ = make(boom)
    with pytest.raises(KadhaError) as caught:
        await llm.generate(system="s", user="u", schema=HookSet)
    assert caught.value.code is ErrorCode.PROVIDER_UNAVAILABLE
    assert caught.value.retryable
