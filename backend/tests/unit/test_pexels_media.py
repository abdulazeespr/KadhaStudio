"""PexelsMedia against a mocked HTTP transport (W5-AC10, W5-AC14, PRD 12)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from kadha_studio.adapters.pexels_media import PexelsMedia, _video, choose_video_file
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.footage import rank_candidates

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "pexels"


def fixture(name: str) -> dict[str, Any]:
    body: dict[str, Any] = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return body


def make(
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[PexelsMedia, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(record))
    return PexelsMedia(api_key="px-test", http_client=client), seen


async def test_video_search_request_and_mapping() -> None:
    stock, seen = make(lambda _: httpx.Response(200, json=fixture("videos_search.json")))
    assets = await stock.search("octopus reef", kind="video", max_results=4)

    (request,) = seen
    assert request.url.path == "/videos/search"
    assert request.headers["Authorization"] == "px-test"
    assert dict(request.url.params) == {
        "query": "octopus reef",
        "orientation": "portrait",
        "per_page": "4",
    }
    # The landscape-only video has no portrait file and is dropped.
    assert [(a.provider_asset_id, a.width, a.height) for a in assets] == [
        ("3011111", 1080, 1920),  # closest to 1080 of the files >= 720
        ("3022222", 540, 960),  # none >= 720: the widest
        ("3044444", 1440, 2560),  # the .mov is ignored
    ]
    first = assets[0]
    assert first.source_url.endswith("hd_1080_1920.mp4")
    assert (first.kind, first.duration_s, first.provider) == ("video", 14.0, "pexels")
    assert (first.author, first.page_url) == (
        "Mara Reef",
        "https://www.pexels.com/video/octopus-on-a-reef-3011111/",
    )
    assert assets[2].author == "Pexels"  # empty user name


async def test_image_search_uses_the_portrait_crop() -> None:
    stock, seen = make(lambda _: httpx.Response(200, json=fixture("photos_search.json")))
    (asset,) = await stock.search("octopus", kind="image", max_results=5)
    assert seen[0].url.path == "/v1/search"
    assert asset.kind == "image"
    assert "h=1200&w=800" in asset.source_url
    assert (asset.width, asset.height, asset.duration_s) == (800, 1200, None)
    assert (asset.author, asset.page_url) == (
        "Ana Lens",
        "https://www.pexels.com/photo/octopus-4011111/",
    )


async def test_blank_query_makes_no_call() -> None:
    stock, seen = make(lambda _: httpx.Response(500))
    assert await stock.search("  ", kind="video") == []
    assert seen == []


def test_ranking_prefers_wide_then_long_and_caps_at_six() -> None:
    stock_assets = [
        a.model_copy(update={"provider_asset_id": f"{a.provider_asset_id}-{i}"})
        for i in range(3)
        for a in _mapped_videos()
    ]
    ranked = rank_candidates(stock_assets, min_duration_s=5.0)
    assert len(ranked) == 6
    widths_ok = [a.width >= 720 for a in ranked]
    assert widths_ok == sorted(widths_ok, reverse=True)
    assert ranked[0].provider_asset_id.startswith("3011111")  # wide and long enough
    assert all(a.height > a.width for a in ranked)


def test_ranking_drops_landscape_and_keeps_order_for_ties() -> None:
    videos = _mapped_videos()
    landscape = videos[0].model_copy(update={"width": 1920, "height": 1080})
    assert rank_candidates([landscape, *videos], min_duration_s=0) == [
        videos[0],
        videos[2],
        videos[1],
    ]


def _mapped_videos() -> list[Any]:
    found = [_video(item, "portrait") for item in fixture("videos_search.json")["videos"]]
    return [a for a in found if a is not None]


def test_choose_video_file_none_when_nothing_fits() -> None:
    assert choose_video_file([], "portrait") is None
    assert (
        choose_video_file(
            [{"file_type": "video/mp4", "width": 1920, "height": 1080, "link": "x"}], "portrait"
        )
        is None
    )


async def test_download_follows_redirects() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "videos.pexels.com":
            return httpx.Response(302, headers={"Location": "https://cdn.example/file.mp4"})
        assert "Authorization" not in request.headers
        return httpx.Response(200, content=b"mp4-bytes")

    stock, _ = make(handler)
    (asset, *_) = _mapped_videos()
    assert await stock.download(asset) == b"mp4-bytes"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (429, ErrorCode.PROVIDER_RATE_LIMITED),
        (500, ErrorCode.PROVIDER_UNAVAILABLE),
        (503, ErrorCode.PROVIDER_UNAVAILABLE),
        (401, ErrorCode.PROVIDER_REJECTED),
        (400, ErrorCode.PROVIDER_REJECTED),
    ],
)
async def test_search_error_mapping(status: int, code: ErrorCode) -> None:
    stock, _ = make(lambda _: httpx.Response(status, json={"error": "x"}))
    with pytest.raises(KadhaError) as caught:
        await stock.search("octopus", kind="video")
    assert caught.value.code is code


async def test_timeout_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    stock, _ = make(handler)
    with pytest.raises(KadhaError) as caught:
        await stock.search("octopus", kind="image")
    assert caught.value.code is ErrorCode.PROVIDER_UNAVAILABLE
    assert caught.value.retryable


async def test_download_of_a_missing_file_is_asset_not_found() -> None:
    stock, _ = make(lambda _: httpx.Response(404))
    (asset, *_) = _mapped_videos()
    with pytest.raises(KadhaError) as caught:
        await stock.download(asset)
    assert caught.value.code is ErrorCode.ASSET_NOT_FOUND
