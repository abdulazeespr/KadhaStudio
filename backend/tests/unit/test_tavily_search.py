"""TavilySearch against a mocked HTTP transport: request shape and error mapping (PRD 12)."""

import json
from collections.abc import Callable

import httpx
import pytest

from kadha_studio.adapters.tavily_search import TavilySearch
from kadha_studio.core.errors import ErrorCode, KadhaError

BODY = {
    "query": "octopus",
    "results": [
        {
            "title": "Octopus",
            "url": "https://a.example/1",
            "content": "Three hearts.",
            "score": 0.9,
        },
        {"title": "", "url": "https://a.example/2", "content": None, "score": 0.5},
        {"title": "No url", "url": "", "content": "x"},
    ],
}


def make(
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[TavilySearch, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    return TavilySearch(api_key="tvly-test", http_client=client), seen


async def test_basic_search_maps_results() -> None:
    search, seen = make(lambda _: httpx.Response(200, json=BODY))
    results = await search.search("octopus", max_results=5)
    assert [(r.title, r.url, r.snippet) for r in results] == [
        ("Octopus", "https://a.example/1", "Three hearts."),
        ("https://a.example/2", "https://a.example/2", ""),
    ]
    (request,) = seen
    assert str(request.url) == "https://api.tavily.com/search"
    assert request.headers["Authorization"] == "Bearer tvly-test"
    body = json.loads(request.content)
    assert body == {"query": "octopus", "search_depth": "basic", "max_results": 5}


async def test_respects_max_results() -> None:
    many = {
        "results": [
            {"title": "t", "url": f"https://a.example/{i}", "content": "c"} for i in range(9)
        ]
    }
    search, _ = make(lambda _: httpx.Response(200, json=many))
    assert len(await search.search("q", max_results=3)) == 3


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (429, ErrorCode.PROVIDER_RATE_LIMITED),
        (401, ErrorCode.PROVIDER_UNAVAILABLE),
        (432, ErrorCode.PROVIDER_UNAVAILABLE),
        (500, ErrorCode.PROVIDER_UNAVAILABLE),
    ],
)
async def test_http_errors_map_to_error_codes(status: int, code: ErrorCode) -> None:
    search, _ = make(lambda _: httpx.Response(status, json={"detail": {"error": "nope"}}))
    with pytest.raises(KadhaError) as caught:
        await search.search("q")
    assert caught.value.code is code


async def test_timeout_is_unavailable() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    search, _ = make(boom)
    with pytest.raises(KadhaError) as caught:
        await search.search("q")
    assert caught.value.code is ErrorCode.PROVIDER_UNAVAILABLE
