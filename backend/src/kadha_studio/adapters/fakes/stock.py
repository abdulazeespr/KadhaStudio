"""Deterministic stock media.

Images: a solid-colour 1080x1920 PNG generated in code. Videos: a 2-second 360x640 test clip
bundled in `fixtures/clip.mp4` (spec W2 D10). `FakeStock(videos=False)` returns no videos, which
exercises the AST-5 fallback.
"""

import hashlib
import struct
import zlib
from functools import cache
from importlib import resources
from typing import Literal

from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import StockAsset

WIDTH, HEIGHT = 1080, 1920
CLIP_WIDTH, CLIP_HEIGHT, CLIP_SECONDS = 360, 640, 2.0
MAX_CANDIDATES = 6


def _chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


@cache
def solid_png(rgb: tuple[int, int, int], width: int = WIDTH, height: int = HEIGHT) -> bytes:
    row = b"\x00" + bytes(rgb) * width  # filter byte 0 + RGB pixels
    raw = row * height
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


@cache
def test_clip() -> bytes:
    path = resources.files("kadha_studio.adapters.fakes.fixtures").joinpath("clip.mp4")
    return path.read_bytes()


def _colour_for(asset_id: str) -> tuple[int, int, int]:
    digest = hashlib.sha256(asset_id.encode()).digest()
    return digest[0], digest[1], digest[2]


def _image(slug: str, index: int, orientation: str) -> StockAsset:
    width, height = (WIDTH, HEIGHT) if orientation == "portrait" else (HEIGHT, WIDTH)
    return StockAsset(
        provider="fake",
        provider_asset_id=f"{slug}-{index}",
        kind="image",
        source_url=f"fake://stock/{slug}-{index}.png",
        width=width,
        height=height,
        duration_s=None,
        author=f"Fake Author {index}",
        page_url=f"https://example.com/stock/{slug}-{index}",
    )


def _video(slug: str, index: int) -> StockAsset:
    return StockAsset(
        provider="fake",
        provider_asset_id=f"{slug}-v{index}",
        kind="video",
        source_url=f"fake://stock/{slug}-v{index}.mp4",
        width=CLIP_WIDTH,
        height=CLIP_HEIGHT,
        duration_s=CLIP_SECONDS,
        author=f"Fake Videographer {index}",
        page_url=f"https://example.com/stock/{slug}-v{index}",
    )


class FakeStock:
    def __init__(self, *, videos: bool = True) -> None:
        self._videos = videos
        self.searches: list[tuple[str, str, str]] = []  # (query, kind, orientation)

    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Literal["portrait", "landscape"] = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]:
        self.searches.append((query, kind, orientation))
        if not query.strip() or (kind == "video" and not self._videos):
            return []
        slug = hashlib.sha256(query.encode()).hexdigest()[:8]
        count = min(max_results, MAX_CANDIDATES)
        if kind == "video":
            return [_video(slug, i) for i in range(count)]
        return [_image(slug, i, orientation) for i in range(count)]

    async def download(self, asset: StockAsset) -> bytes:
        if asset.provider != "fake":
            raise KadhaError(
                ErrorCode.ASSET_NOT_FOUND, f"FakeStock cannot download {asset.source_url}"
            )
        if asset.kind == "video":
            return test_clip()
        return solid_png(_colour_for(asset.provider_asset_id), asset.width, asset.height)
