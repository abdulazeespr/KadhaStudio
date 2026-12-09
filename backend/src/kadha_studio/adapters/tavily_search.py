"""`SearchProvider` on Tavily (PRD 12) through the official `tavily-python` SDK.

Basic search depth: 1 credit per call.
"""

from typing import Any

import httpx
from tavily import AsyncTavilyClient
from tavily import errors as tavily_errors

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import SearchResult

TIMEOUT_S = 30.0


class TavilySearch:
    def __init__(self, *, api_key: str, http_client: httpx.AsyncClient | None = None) -> None:
        # The SDK adds its auth headers and base URL to an injected client (used in tests).
        self._client = AsyncTavilyClient(api_key=api_key, client=http_client)

    async def search(self, query: str, *, max_results: int = 8) -> list[SearchResult]:
        try:
            body: dict[str, Any] = await self._client.search(
                query, search_depth="basic", max_results=max_results, timeout=TIMEOUT_S
            )
        except tavily_errors.UsageLimitExceededError as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_RATE_LIMITED, f"Tavily limit reached: {exc}"
            ) from exc
        except (
            tavily_errors.InvalidAPIKeyError,
            tavily_errors.ForbiddenError,
            tavily_errors.BadRequestError,
            tavily_errors.TimeoutError,
            httpx.HTTPError,
        ) as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE,
                f"Tavily search failed: {type(exc).__name__}: {exc}",
            ) from exc
        return [_result(item) for item in body.get("results", []) if item.get("url")][:max_results]


def _result(item: dict[str, Any]) -> SearchResult:
    url = str(item["url"])
    return SearchResult(
        title=str(item.get("title") or url),
        url=url,
        snippet=str(item.get("content") or ""),
    )
