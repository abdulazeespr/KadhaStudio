"""Assets step (AST-1 to AST-5, spec W5 3.4).

Per scene: portrait videos for the first two keywords, then for the first keyword alone, then
images in the same order; at most 4 searches. The results are ranked by fit and the best 6 kept
as candidates; rank 0 is selected and downloaded. With no results at all the scene has no asset
and the render uses a solid background with the on-screen text (AST-5).
"""

from pathlib import PurePosixPath
from typing import Any, Literal
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.footage import MAX_CANDIDATES, rank_candidates
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.ports import StockAsset, StorageProvider
from kadha_studio.db.models import Asset
from kadha_studio.db.projects import require_script
from kadha_studio.db.step_runner import StepHandler

SEARCH_RESULTS = 15  # per search, before ranking
CONTENT_TYPES = {
    "mp4": "video/mp4",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}


def search_queries(keywords: list[str]) -> list[str]:
    """The first two keywords together, then the first alone (no repeats, no blanks)."""
    words = [k.strip() for k in keywords if k.strip()]
    queries = [" ".join(words[:2]), words[0]] if words else []
    return list(dict.fromkeys(q for q in queries if q))


def _extension(kind: str, source_url: str) -> str:
    if kind == "video":
        return "mp4"
    suffix = PurePosixPath(source_url.split("?", 1)[0]).suffix.lstrip(".").lower()
    return suffix if suffix in CONTENT_TYPES else "jpg"


def storage_key(project_id: UUID, asset: Asset) -> str:
    """Keyed by the provider's id, so a later script version reuses the download (spec W5 3.4.5)."""
    ext = _extension(asset.kind, asset.source_url)
    return f"projects/{project_id}/assets/{asset.provider}-{asset.provider_asset_id}.{ext}"


async def ensure_downloaded(
    container: Container, storage: StorageProvider, project_id: UUID, asset: Asset
) -> None:
    """Give `asset` a `storage_key`, downloading it only if the file is not stored yet (AST-4)."""
    if asset.storage_key:
        return
    key = storage_key(project_id, asset)
    if not await storage.exists(key):
        data = await container.providers.stock.download(_stock(asset))
        await storage.put(key, data, CONTENT_TYPES[key.rsplit(".", 1)[1]])
    asset.storage_key = key


def _stock(asset: Asset) -> StockAsset:
    kind: Literal["video", "image"] = "video" if asset.kind == "video" else "image"
    return StockAsset(
        provider=asset.provider,
        provider_asset_id=asset.provider_asset_id,
        kind=kind,
        source_url=asset.source_url,
        width=asset.width,
        height=asset.height,
        duration_s=asset.duration_s,
        author=str(asset.attribution.get("author", "")),
        page_url=str(asset.attribution.get("page_url", "")),
    )


async def find_candidates(
    container: Container, keywords: list[str], min_duration_s: float
) -> list[StockAsset]:
    stock = container.providers.stock
    queries = search_queries(keywords)
    for kind in ("video", "image"):
        for query in queries:
            found = await stock.search(query, kind=kind, max_results=SEARCH_RESULTS)
            ranked = rank_candidates(found, min_duration_s=min_duration_s, limit=MAX_CANDIDATES)
            if ranked:
                return ranked
    return []


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    async with container.sessions() as session:
        script, scenes = await require_script(session, project_id)
        script_id = script.id
        plan = [(scene.id, list(scene.search_keywords), scene.est_duration_s) for scene in scenes]
    inputs = {"script_id": script_id, "scenes": [(s, k) for s, k, _ in plan]}

    async def handler() -> OutputRef:
        storage = container.providers.storage
        provider = container.stock_provider_name
        selected: list[str] = []
        for scene_id, keywords, duration in plan:
            found = await find_candidates(container, keywords, duration)
            rows = [
                Asset(
                    scene_id=scene_id,
                    provider=provider,
                    provider_asset_id=item.provider_asset_id,
                    kind=item.kind,
                    source_url=item.source_url,
                    width=item.width,
                    height=item.height,
                    duration_s=item.duration_s,
                    attribution={"author": item.author, "page_url": item.page_url},
                    is_selected=rank == 0,
                    rank=rank,
                )
                for rank, item in enumerate(found)
            ]
            async with container.sessions() as session:
                session.add_all(rows)
                if rows:
                    await ensure_downloaded(container, storage, project_id, rows[0])
                await session.commit()
                if rows:
                    selected.append(str(rows[0].id))
        return {"asset_ids": selected}

    return inputs, handler
