"""`LlmProvider` on Google Gemini (PRD 12) through the official `google-genai` SDK.

Asks for JSON that matches the Pydantic schema, then validates it. Retries belong to Inngest
(PRD 9.4), so the SDK makes one attempt per call.
"""

from typing import Literal, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from kadha_studio.core.errors import ErrorCode, KadhaError

T = TypeVar("T", bound=BaseModel)

TIMEOUT_MS = 90_000

ThinkingLevel = Literal["minimal", "low", "medium", "high"]


def _map_api_error(exc: genai_errors.APIError) -> KadhaError:
    code = exc.code or 0
    if code == 429:
        return KadhaError(
            ErrorCode.PROVIDER_RATE_LIMITED,
            "Gemini rate limit or quota reached",
            details={"status": exc.status},
        )
    return KadhaError(
        ErrorCode.PROVIDER_UNAVAILABLE,
        f"Gemini request failed with {code or 'no'} status: {exc.status or exc.message}",
        details={"status_code": code, "status": exc.status},
    )


class GeminiLlm:
    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        thinking_level: ThinkingLevel | None = "low",
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._model = model
        # Structured JSON tasks need little reasoning; high thinking timed out on research
        # synthesis (ADR 0002). None leaves the model default.
        self._thinking = (
            types.ThinkingConfig(thinking_level=types.ThinkingLevel(thinking_level.upper()))
            if thinking_level
            else None
        )
        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                timeout=TIMEOUT_MS,
                retry_options=types.HttpRetryOptions(attempts=1),
                httpx_async_client=http_client,
            ),
        )

    async def generate(
        self, *, system: str, user: str, schema: type[T], temperature: float = 0.7
    ) -> T:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
            thinking_config=self._thinking,
        )
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model, contents=user, config=config
            )
        except genai_errors.APIError as exc:
            raise _map_api_error(exc) from exc
        except httpx.TransportError as exc:  # timeouts and connection failures
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, f"Gemini unreachable: {type(exc).__name__}"
            ) from exc

        text = response.text
        if not text:
            raise KadhaError(
                ErrorCode.INVALID_MODEL_OUTPUT,
                f"Gemini returned no text for {schema.__name__}",
                details={"finish_reason": _finish_reason(response)},
            )
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise KadhaError(
                ErrorCode.INVALID_MODEL_OUTPUT,
                f"{schema.__name__}: {exc.error_count()} errors: "
                + "; ".join(
                    f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:10]
                ),
            ) from exc


def _finish_reason(response: types.GenerateContentResponse) -> str | None:
    candidates = response.candidates or []
    reason = candidates[0].finish_reason if candidates else None
    return str(reason) if reason is not None else None
