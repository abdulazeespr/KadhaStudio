"""Footage search, candidates, swap and attribution (spec W5 3.4: AST-1 to AST-5)."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import pytest

from kadha_studio.adapters.fakes import FakeStock
from kadha_studio.core.domain import ProjectStatus, StepName, StepState
from kadha_studio.core.ports import StockAsset
from kadha_studio.db.models import Project, StepExecution
from tests.support.pipeline import Harness, api_harness, fake_providers

BASE = "/api/v1/projects"


class CountingStock(FakeStock):
    def __init__(self, *, videos: bool = True, images: bool = True) -> None:
        super().__init__(videos=videos)
        self._images = images
        self.downloads: list[str] = []

    async def search(
        self,
        query: str,
        *,
        kind: Literal["video", "image"],
        orientation: Literal["portrait", "landscape"] = "portrait",
        max_results: int = 10,
    ) -> list[StockAsset]:
        found = await super().search(
            query, kind=kind, orientation=orientation, max_results=max_results
        )
        return found if (kind == "video" or self._images) else []

    async def download(self, asset: StockAsset) -> bytes:
        self.downloads.append(asset.provider_asset_id)
        return await super().download(asset)


def harness_with(migrated_url: str, tmp_path: Path, stock: FakeStock) -> Any:
    providers = replace(fake_providers(tmp_path), stock=stock)
    return api_harness(migrated_url, tmp_path, providers=providers)


@pytest.fixture
def stock() -> CountingStock:
    return CountingStock()


@pytest.fixture
def harness(migrated_url: str, tmp_path: Path, stock: CountingStock) -> Iterator[Harness]:
    with harness_with(migrated_url, tmp_path, stock) as h:
        yield h


def assembled(h: Harness) -> str:
    pid = str(h.client.post(BASE, json={"topic_input": "octopus hearts"}).json()["id"])
    for path in ("script", "voiceover", "assets/search"):
        response = h.client.post(f"{BASE}/{pid}/{path}", json={})
        assert response.status_code == 202, response.text
    assert h.events.errors == []
    return pid


def scenes(h: Harness, pid: str) -> list[dict[str, Any]]:
    body: list[dict[str, Any]] = h.client.get(f"{BASE}/{pid}/script").json()["scenes"]
    return body


def candidates(h: Harness, pid: str, scene_id: str) -> list[dict[str, Any]]:
    response = h.client.get(f"{BASE}/{pid}/scenes/{scene_id}/assets")
    assert response.status_code == 200, response.text
    body: list[dict[str, Any]] = response.json()
    return body


def select(h: Harness, pid: str, scene_id: str, asset_id: str) -> Any:
    return h.client.post(
        f"{BASE}/{pid}/scenes/{scene_id}/assets/select", json={"asset_id": asset_id}
    )


def status(h: Harness, pid: str) -> str:
    return str(h.client.get(f"{BASE}/{pid}/status").json()["status"])


def set_status(h: Harness, pid: str, value: ProjectStatus) -> None:
    async def run() -> None:
        async with h.container.sessions() as session:
            project = await session.get(Project, UUID(pid))
            assert project is not None
            project.status = value.value
            await session.commit()

    h.client.portal.call(run)  # type: ignore[union-attr]


def test_each_scene_gets_ranked_candidates_with_the_top_one_downloaded(
    harness: Harness,
) -> None:
    """AST-1, AST-2, AST-4."""
    pid = assembled(harness)
    assert status(harness, pid) == "ASSEMBLED"
    for scene in scenes(harness, pid):
        found = candidates(harness, pid, scene["id"])
        assert 0 < len(found) <= 6
        assert [c["rank"] for c in found] == list(range(len(found)))
        assert [c["is_selected"] for c in found] == [True] + [False] * (len(found) - 1)
        assert [c["downloaded"] for c in found] == [True] + [False] * (len(found) - 1)
        assert all(c["kind"] == "video" and c["height"] > c["width"] for c in found)


def test_swap_selects_one_downloads_it_and_reopens_a_render(
    harness: Harness, stock: CountingStock
) -> None:
    """W5-AC11 (AST-2, AST-4)."""
    pid = assembled(harness)
    scene = scenes(harness, pid)[1]
    other = candidates(harness, pid, scene["id"])[3]
    set_status(harness, pid, ProjectStatus.RENDERED)
    before = len(stock.downloads)

    response = select(harness, pid, scene["id"], other["id"])
    assert response.status_code == 200, response.text
    after = response.json()
    assert [c["id"] for c in after if c["is_selected"]] == [other["id"]]
    assert next(c for c in after if c["id"] == other["id"])["downloaded"]
    assert len(stock.downloads) == before + 1
    assert status(harness, pid) == "ASSEMBLED"

    # Selecting it again changes nothing and downloads nothing.
    assert select(harness, pid, scene["id"], other["id"]).status_code == 200
    assert len(stock.downloads) == before + 1


def test_asset_of_another_scene_is_404(harness: Harness) -> None:
    pid = assembled(harness)
    first, second = scenes(harness, pid)[:2]
    foreign = candidates(harness, pid, second["id"])[1]
    assert select(harness, pid, first["id"], foreign["id"]).status_code == 404
    response = harness.client.get(f"{BASE}/{pid}/scenes/{UUID(int=1)}/assets")
    assert response.status_code == 404


def test_swap_while_a_step_runs_is_409(harness: Harness) -> None:
    pid = assembled(harness)
    scene = scenes(harness, pid)[0]
    other = candidates(harness, pid, scene["id"])[1]

    async def mark_running() -> None:
        async with harness.container.sessions() as session:
            session.add(
                StepExecution(
                    project_id=UUID(pid),
                    step=StepName.RENDER.value,
                    input_hash="r" * 64,
                    state=StepState.RUNNING.value,
                    attempts=1,
                    started_at=datetime.now(UTC),
                )
            )
            await session.commit()

    harness.client.portal.call(mark_running)  # type: ignore[union-attr]
    assert select(harness, pid, scene["id"], other["id"]).status_code == 409
    assert candidates(harness, pid, scene["id"])[0]["is_selected"]


def test_export_lists_the_selected_asset_of_every_scene(harness: Harness) -> None:
    """W5-AC12 (AST-3)."""
    pid = assembled(harness)
    all_scenes = scenes(harness, pid)
    swapped = candidates(harness, pid, all_scenes[0]["id"])[2]
    select(harness, pid, all_scenes[0]["id"], swapped["id"])

    attribution = harness.client.get(f"{BASE}/{pid}/export").json()["attribution"]
    assert [a["scene_position"] for a in attribution] == [s["position"] for s in all_scenes]
    assert attribution[0] == {
        "scene_position": 0,
        "author": swapped["author"],
        "page_url": swapped["page_url"],
    }
    assert all(a["author"] and a["page_url"].startswith("https://") for a in attribution)


def test_falls_back_to_images_then_to_nothing(migrated_url: str, tmp_path: Path) -> None:
    """AST-5: no video → images; no images either → no asset, and the step still succeeds."""
    images_only = CountingStock(videos=False)
    with harness_with(migrated_url, tmp_path, images_only) as h:
        pid = assembled(h)
        scene = scenes(h, pid)[0]
        assert {c["kind"] for c in candidates(h, pid, scene["id"])} == {"image"}
        queries = [(q, kind) for q, kind, _ in images_only.searches[:3]]
        keywords = scene["search_keywords"]
        assert queries == [
            (" ".join(keywords[:2]), "video"),
            (keywords[0], "video"),
            (" ".join(keywords[:2]), "image"),
        ]

    nothing = CountingStock(videos=False, images=False)
    with harness_with(migrated_url, tmp_path, nothing) as h:
        pid = assembled(h)
        assert status(h, pid) == "ASSEMBLED"
        assert all(candidates(h, pid, s["id"]) == [] for s in scenes(h, pid))
        assert len(nothing.searches) == 4 * len(scenes(h, pid))  # at most 4 searches a scene
        assert h.client.get(f"{BASE}/{pid}/export").json()["attribution"] == []


def test_a_new_script_version_reuses_downloads(harness: Harness, stock: CountingStock) -> None:
    """Spec W5 3.4.5: the storage key follows the provider id, so nothing is fetched twice."""
    pid = assembled(harness)
    first = len(stock.downloads)
    scene = scenes(harness, pid)[0]
    harness.client.patch(f"{BASE}/{pid}/scenes/{scene['id']}", json={"locked": True})
    for path in ("voiceover", "assets/search"):
        assert harness.client.post(f"{BASE}/{pid}/{path}", json={}).status_code == 202
    assert status(harness, pid) == "ASSEMBLED"
    assert len(stock.downloads) == first
