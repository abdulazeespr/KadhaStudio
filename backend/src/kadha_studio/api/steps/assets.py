"""Assets step, walking-skeleton version (spec W2 3.3). Week 5 adds AST-* ranking and swapping.

Per scene: video search, else image search, else no asset (the render uses a solid colour).
"""

from pathlib import PurePosixPath
from typing import Any
from uuid import UUID

from kadha_studio.api.container import Container
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.ports import StockAsset
from kadha_studio.db.models import Asset
from kadha_studio.db.projects import require_script
from kadha_studio.db.step_runner import StepHandler

MAX_CANDIDATES = 6
CONTENT_TYPES = {
    "mp4": "video/mp4",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
}


def _extension(asset: StockAsset) -> str:
    if asset.kind == "video":
        return "mp4"
    suffix = PurePosixPath(asset.source_url.split("?", 1)[0]).suffix.lstrip(".").lower()
    return suffix if suffix in CONTENT_TYPES else "jpg"


async def _candidates(container: Container, query: str) -> list[StockAsset]:
    stock = container.providers.stock
    for kind in ("video", "image"):
        found = await stock.search(query, kind=kind, max_results=MAX_CANDIDATES)
        if found:
            return found[:MAX_CANDIDATES]
    return []


async def prepare(
    container: Container, project_id: UUID, data: dict[str, Any]
) -> tuple[Any, StepHandler]:
    async with container.sessions() as session:
        script, scenes = await require_script(session, project_id)
        script_id = script.id
        queries = [(scene.id, list(scene.search_keywords)) for scene in scenes]
    inputs = {"script_id": script_id, "scenes": queries}

    async def handler() -> OutputRef:
        stock, storage = container.providers.stock, container.providers.storage
        selected: list[str] = []
        for scene_id, keywords in queries:
            found = await _candidates(container, " ".join(keywords[:2]))
            rows = [
                Asset(
                    scene_id=scene_id,
                    provider=container.stock_provider_name,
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
                await session.flush()
                if rows:
                    top, ext = rows[0], _extension(found[0])
                    key = f"projects/{project_id}/assets/{top.id}.{ext}"
                    await storage.put(key, await stock.download(found[0]), CONTENT_TYPES[ext])
                    top.storage_key = key
                    selected.append(str(top.id))
                await session.commit()
        return {"asset_ids": selected}

    return inputs, handler
