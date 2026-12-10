"""Footage candidates and the swap (AST-2, AST-4; spec W5 3.4.4)."""

from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kadha_studio.api import schemas
from kadha_studio.api.projects import Deps
from kadha_studio.api.steps.assets import ensure_downloaded
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.state_machine import asset_selected
from kadha_studio.db.models import Asset, Scene, Script
from kadha_studio.db.projects import apply_state, ensure_editable, get_project, state_of

router = APIRouter(prefix="/projects", tags=["assets"])


async def _scene_assets(session: AsyncSession, project_id: UUID, scene_id: UUID) -> list[Asset]:
    owner = await session.scalar(
        select(Script.project_id)
        .join(Scene, Scene.script_id == Script.id)
        .where(Scene.id == scene_id)
    )
    if owner != project_id:
        raise KadhaError(ErrorCode.NOT_FOUND, f"Scene {scene_id} not found in this project")
    rows = await session.scalars(
        select(Asset).where(Asset.scene_id == scene_id).order_by(Asset.rank, Asset.created_at)
    )
    return list(rows)


def _out(asset: Asset) -> schemas.AssetOut:
    return schemas.AssetOut(
        id=asset.id,
        rank=asset.rank,
        kind=asset.kind,
        provider=asset.provider,
        source_url=asset.source_url,
        width=asset.width,
        height=asset.height,
        duration_s=asset.duration_s,
        author=str(asset.attribution.get("author", "")),
        page_url=str(asset.attribution.get("page_url", "")),
        is_selected=asset.is_selected,
        downloaded=asset.storage_key is not None,
    )


@router.get(
    "/{project_id}/scenes/{scene_id}/assets",
    response_model=list[schemas.AssetOut],
    operation_id="listSceneAssets",
)
async def list_scene_assets(
    project_id: UUID, scene_id: UUID, container: Deps
) -> list[schemas.AssetOut]:
    """Up to 6 candidates, best fit first."""
    async with container.sessions() as session:
        await get_project(session, project_id)
        return [_out(a) for a in await _scene_assets(session, project_id, scene_id)]


@router.post(
    "/{project_id}/scenes/{scene_id}/assets/select",
    response_model=list[schemas.AssetOut],
    operation_id="selectSceneAsset",
)
async def select_scene_asset(
    project_id: UUID, scene_id: UUID, body: schemas.AssetSelect, container: Deps
) -> list[schemas.AssetOut]:
    """Make `asset_id` the scene's only selected asset and download it if needed.

    409 while a step runs. A rendered project goes back to `ASSEMBLED`.
    """
    async with container.sessions() as session:
        project = await get_project(session, project_id, lock=True)
        await ensure_editable(session, project_id)
        assets = await _scene_assets(session, project_id, scene_id)
        chosen = next((a for a in assets if a.id == body.asset_id), None)
        if chosen is None:
            raise KadhaError(ErrorCode.NOT_FOUND, f"Asset {body.asset_id} is not for this scene")
        if not chosen.is_selected:
            await ensure_downloaded(container, container.providers.storage, project_id, chosen)
            for asset in assets:
                asset.is_selected = asset.id == chosen.id
            apply_state(project, asset_selected(state_of(project)))
        await session.commit()
        return [_out(a) for a in assets]
