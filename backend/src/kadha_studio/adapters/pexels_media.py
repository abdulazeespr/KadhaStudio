"""`StockMediaProvider` on Pexels (PRD 12, spec W5 3.4.3) over plain HTTP with `httpx`.

The API key goes in the `Authorization` header. Every asset carries the author and the Pexels
page URL for attribution (AST-3). Downloads come from the Pexels CDN and need no key.
"""

from typing import Any, Literal

import httpx

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.footage import MIN_WIDTH
from kadha_studio.core.ports import StockAsset

BASE_URL = "https://api.pexels.com"
TARGET_WIDTH = 1080
MAX_PER_PAGE = 80
SEARCH_TIMEOUT_S = 20.0
DOWNLOAD_TIMEOUT_S = 120.0
# Pexels crops `src.portrait` to 800x1200 and `src.landscape` to 1200x627.
IMAGE_SIZES = {"portrait": (800, 1200), "landscape": (1200, 627)}

Orientation = Literal["portrait", "landscape"]


class PexelsMedia:
    def __init__(self, *, api_key: str, http_client: httpx.AsyncClient | None = None) -> None:
        self._api_key = api_key
        self._client = http_client or httpx.AsyncClient(timeout=SEARCH_TIMEOUT_S)

    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Orientation = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]:
        if not query.strip():
            return []
        path = "/videos/search" if kind == "video" else "/v1/search"
        body = await self._get_json(
            f"{BASE_URL}{path}",
            {
                "query": query,
                "orientation": orientation,
                "per_page": min(max(max_results, 1), MAX_PER_PAGE),
            },
        )
        if kind == "video":
            found = [_video(item, orientation) for item in body.get("videos") or []]
        else:
            found = [_image(item, orientation) for item in body.get("photos") or []]
        return [asset for asset in found if asset is not None][:max_results]

    async def download(self, asset: StockAsset) -> bytes:
        try:
            response = await self._client.get(
                asset.source_url, follow_redirects=True, timeout=DOWNLOAD_TIMEOUT_S
            )
        except httpx.TransportError as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, f"Pexels download failed: {type(exc).__name__}"
            ) from exc
        if response.status_code in (404, 410):
            raise KadhaError(ErrorCode.ASSET_NOT_FOUND, f"Pexels asset gone: {asset.source_url}")
        _raise_for(response)
        return response.content

    async def _get_json(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.get(
                url,
                params=params,
                headers={"Authorization": self._api_key},
                timeout=SEARCH_TIMEOUT_S,
            )
        except httpx.TransportError as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, f"Pexels unreachable: {type(exc).__name__}"
            ) from exc
        _raise_for(response)
        try:
            body: dict[str, Any] = response.json()
        except ValueError as exc:
            raise KadhaError(
                ErrorCode.PROVIDER_UNAVAILABLE, "Pexels returned an unreadable response"
            ) from exc
        return body


def _raise_for(response: httpx.Response) -> None:
    code = response.status_code
    if code < 400:
        return
    if code == 429:
        raise KadhaError(ErrorCode.PROVIDER_RATE_LIMITED, "Pexels rate limit reached")
    if code >= 500:
        raise KadhaError(ErrorCode.PROVIDER_UNAVAILABLE, f"Pexels error: HTTP {code}")
    if code in (401, 403):
        raise KadhaError(ErrorCode.PROVIDER_REJECTED, "Pexels rejected the API key")
    raise KadhaError(ErrorCode.PROVIDER_REJECTED, f"Pexels refused the request: HTTP {code}")


def choose_video_file(
    files: list[dict[str, Any]], orientation: Orientation
) -> dict[str, Any] | None:
    """The MP4 in the wanted orientation at least 720 px wide and closest to 1080 px wide.

    If none is that wide, the widest one.
    """

    def oriented(f: dict[str, Any]) -> bool:
        width, height = int(f.get("width") or 0), int(f.get("height") or 0)
        return height > width if orientation == "portrait" else width > height

    usable = [
        f for f in files if f.get("link") and f.get("file_type") == "video/mp4" and oriented(f)
    ]
    if not usable:
        return None
    wide = [f for f in usable if int(f["width"]) >= MIN_WIDTH]
    if wide:
        return min(wide, key=lambda f: abs(int(f["width"]) - TARGET_WIDTH))
    return max(usable, key=lambda f: int(f["width"]))


def _video(item: dict[str, Any], orientation: Orientation) -> StockAsset | None:
    chosen = choose_video_file(list(item.get("video_files") or []), orientation)
    if chosen is None or not item.get("url"):
        return None
    user = item.get("user") or {}
    return StockAsset(
        provider="pexels",
        provider_asset_id=str(item["id"]),
        kind="video",
        source_url=str(chosen["link"]),
        width=int(chosen["width"]),
        height=int(chosen["height"]),
        duration_s=float(item["duration"]) if item.get("duration") is not None else None,
        author=str(user.get("name") or "Pexels"),
        page_url=str(item["url"]),
    )


def _image(item: dict[str, Any], orientation: Orientation) -> StockAsset | None:
    link = (item.get("src") or {}).get(orientation)
    if not link or not item.get("url"):
        return None
    width, height = IMAGE_SIZES[orientation]
    return StockAsset(
        provider="pexels",
        provider_asset_id=str(item["id"]),
        kind="image",
        source_url=str(link),
        width=width,
        height=height,
        duration_s=None,
        author=str(item.get("photographer") or "Pexels"),
        page_url=str(item["url"]),
    )
