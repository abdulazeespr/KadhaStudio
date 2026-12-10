"""Storyboard editing through the API (spec W4: SCR-5 to SCR-8, UI-2 retry)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from kadha_studio.adapters.fakes import FakeLlm
from kadha_studio.adapters.fakes.llm import load_fixture
from kadha_studio.core.domain import StepName, StepState
from kadha_studio.db.models import StepExecution
from tests.support.pipeline import Harness, api_harness, fake_providers

BASE = "/api/v1/projects"


@pytest.fixture
def harness(migrated_url: str, tmp_path: Path) -> Iterator[Harness]:
    with api_harness(migrated_url, tmp_path) as h:
        yield h


def scripted(h: Harness) -> str:
    pid = str(h.client.post(BASE, json={"topic_input": "octopus hearts"}).json()["id"])
    assert h.client.post(f"{BASE}/{pid}/script").status_code == 202
    return pid


def script(h: Harness, pid: str, version: int | None = None) -> dict[str, Any]:
    query = f"?version={version}" if version else ""
    response = h.client.get(f"{BASE}/{pid}/script{query}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def status(h: Harness, pid: str) -> str:
    return str(h.client.get(f"{BASE}/{pid}/status").json()["status"])


def patch(h: Harness, pid: str, scene_id: str, **body: Any) -> Any:
    return h.client.patch(f"{BASE}/{pid}/scenes/{scene_id}", json=body)


# --- SCR-5 ---------------------------------------------------------------------------------


def test_two_edits_make_three_versions_and_keep_the_first(harness: Harness) -> None:
    pid = scripted(harness)
    v1 = script(harness, pid)
    first = v1["scenes"][1]["id"]
    r = patch(harness, pid, first, narration="Two small hearts pump blood to the gills.")
    assert r.status_code == 200, r.text
    v2 = r.json()
    r = patch(harness, pid, v2["scenes"][2]["id"], visual_description="A diver films a reef.")
    v3 = r.json()

    assert [v1["version"], v2["version"], v3["version"]] == [1, 2, 3]
    assert script(harness, pid, version=1) == v1  # never changed
    assert v3["scenes"][1]["narration"] == "Two small hearts pump blood to the gills."
    assert v3["scenes"][2]["visual_description"] == "A diver films a reef."
    assert v3["scenes"][1]["est_duration_s"] == 3.2  # 8 words at 2.5 words per second
    assert {s["id"] for s in v3["scenes"]}.isdisjoint({s["id"] for s in v1["scenes"]})


def test_on_screen_text_can_be_cleared(harness: Harness) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][0]
    updated = patch(harness, pid, scene["id"], on_screen_text="  ").json()
    assert updated["scenes"][0]["on_screen_text"] is None


@pytest.mark.parametrize("body", [{}, {"narration": "   "}, {"visual_description": ""}])
def test_bad_edits_are_422(harness: Harness, body: dict[str, Any]) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][0]
    assert patch(harness, pid, scene["id"], **body).status_code == 422
    assert script(harness, pid)["version"] == 1


def test_scene_from_an_old_version_is_404(harness: Harness) -> None:
    pid = scripted(harness)
    old = script(harness, pid)["scenes"][0]["id"]
    patch(harness, pid, old, locked=True)
    response = patch(harness, pid, old, locked=False)
    assert response.status_code == 404


def test_editing_after_voiceover_moves_back_to_scripted(harness: Harness) -> None:
    pid = scripted(harness)
    harness.client.post(f"{BASE}/{pid}/voiceover", json={})
    assert status(harness, pid) == "VOICED"
    patch(harness, pid, script(harness, pid)["scenes"][0]["id"], on_screen_text="New")
    assert status(harness, pid) == "SCRIPTED"


async def _mark_running(h: Harness, pid: str) -> None:
    async with h.container.sessions() as session:
        session.add(
            StepExecution(
                project_id=UUID(pid),
                step=StepName.VOICEOVER.value,
                input_hash="x" * 64,
                state=StepState.RUNNING.value,
                attempts=1,
                started_at=datetime.now(UTC),
            )
        )
        await session.commit()


def test_no_edits_while_a_step_runs(harness: Harness) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][0]
    harness.client.portal.call(_mark_running, harness, pid)  # type: ignore[union-attr]
    response = patch(harness, pid, scene["id"], locked=True)
    assert response.status_code == 409
    assert response.json()["error"]["details"]["running_step"] == "voiceover"


# --- SCR-6 ---------------------------------------------------------------------------------


def test_regenerate_changes_one_scene_and_leaves_locked_ones(harness: Harness) -> None:
    pid = scripted(harness)
    scenes = script(harness, pid)["scenes"]
    locked = patch(harness, pid, scenes[1]["id"], locked=True).json()["scenes"]
    target = locked[2]["id"]

    response = harness.client.post(
        f"{BASE}/{pid}/scenes/{target}/regenerate", json={"instruction": "Make it calmer"}
    )
    assert response.status_code == 200, response.text
    after = response.json()["scenes"]
    fixture = load_fixture("SceneDraft")
    assert isinstance(fixture, dict)
    assert after[2]["narration"] == fixture["narration"]

    def content(scene: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in scene.items() if k != "id"}

    assert content(after[1]) == content(locked[1])  # the locked scene is identical
    assert after[1]["locked"] is True
    for i in (0, 3, 4):
        assert content(after[i]) == content(locked[i])

    llm = harness.providers.llm
    assert isinstance(llm, FakeLlm)
    assert "The user asks: Make it calmer" in llm.calls[-1][2]


def test_regenerating_a_locked_scene_is_409(harness: Harness) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][1]
    locked = patch(harness, pid, scene["id"], locked=True).json()["scenes"][1]
    response = harness.client.post(f"{BASE}/{pid}/scenes/{locked['id']}/regenerate", json={})
    assert response.status_code == 409


def test_regenerated_first_scene_keeps_the_hook(harness: Harness) -> None:
    pid = scripted(harness)
    first = script(harness, pid)["scenes"][0]
    after = harness.client.post(f"{BASE}/{pid}/scenes/{first['id']}/regenerate", json={}).json()
    assert after["scenes"][0]["narration"].startswith("What if your heart had two backups?")


# --- SCR-7 ---------------------------------------------------------------------------------


def test_delete_keeps_at_least_three_scenes(harness: Harness) -> None:
    pid = scripted(harness)
    for _ in range(2):
        scene = script(harness, pid)["scenes"][-1]
        assert harness.client.delete(f"{BASE}/{pid}/scenes/{scene['id']}").status_code == 204
    current = script(harness, pid)
    assert len(current["scenes"]) == 3
    assert [s["position"] for s in current["scenes"]] == [0, 1, 2]
    response = harness.client.delete(f"{BASE}/{pid}/scenes/{current['scenes'][0]['id']}")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_reorder(harness: Harness) -> None:
    pid = scripted(harness)
    scenes = script(harness, pid)["scenes"]
    order = [s["id"] for s in reversed(scenes)]
    response = harness.client.post(f"{BASE}/{pid}/scenes/reorder", json={"scene_ids": order})
    assert response.status_code == 200
    assert [s["narration"] for s in response.json()["scenes"]] == [
        s["narration"] for s in reversed(scenes)
    ]


@pytest.mark.parametrize("mangle", ["drop", "duplicate"])
def test_reorder_needs_every_scene_once(harness: Harness, mangle: str) -> None:
    pid = scripted(harness)
    ids = [s["id"] for s in script(harness, pid)["scenes"]]
    bad = ids[:-1] if mangle == "drop" else [*ids[:-1], ids[0]]
    response = harness.client.post(f"{BASE}/{pid}/scenes/reorder", json={"scene_ids": bad})
    assert response.status_code == 422


# --- SCR-8 ---------------------------------------------------------------------------------


def test_plan_export_before_render(harness: Harness) -> None:
    pid = scripted(harness)
    response = harness.client.get(f"{BASE}/{pid}/export")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["video_url"] is None
    assert body["video_expires_s"] is None
    markdown = body["script_markdown"]
    plan = script(harness, pid)
    assert markdown.startswith(f"# {plan['title']}")
    assert "**Hook:** What if your heart had two backups?" in markdown
    for i, scene in enumerate(plan["scenes"], start=1):
        assert f"## Scene {i}" in markdown
        assert scene["narration"] in markdown


# --- UI-2: retry ---------------------------------------------------------------------------


def test_retry_resumes_the_failed_step(migrated_url: str, tmp_path: Path) -> None:
    good = load_fixture("ScriptOutput")
    assert isinstance(good, dict)
    bad = {**good, "scenes": good["scenes"][:2]}
    llm = FakeLlm({"ScriptOutput": [bad, bad, good]})
    with api_harness(migrated_url, tmp_path, providers=fake_providers(tmp_path, llm=llm)) as h:
        pid = str(h.client.post(BASE, json={"topic_input": "octopus"}).json()["id"])
        h.client.post(f"{BASE}/{pid}/script")
        assert status(h, pid) == "FAILED"

        response = h.client.post(f"{BASE}/{pid}/retry")
        assert response.status_code == 202
        assert response.json()["step"] == "script"
        body = h.client.get(f"{BASE}/{pid}/status").json()
        assert body["status"] == "SCRIPTED"
        assert body["error"] is None


def test_retry_needs_a_failed_project(harness: Harness) -> None:
    pid = scripted(harness)
    assert harness.client.post(f"{BASE}/{pid}/retry").status_code == 409


# --- Scene lines (spec W5 3.1, ADR 0005) ---------------------------------------------------


def test_script_returns_lines_and_narration(harness: Harness) -> None:
    pid = scripted(harness)
    for scene in script(harness, pid)["scenes"]:
        assert scene["lines"] == [{"speaker": "narrator", "text": scene["narration"]}]


def test_edit_with_one_narrator_line_makes_a_new_version(harness: Harness) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][1]
    line = {"speaker": "narrator", "text": "  Two small hearts pump blood to the gills. "}
    r = patch(harness, pid, scene["id"], lines=[line])
    assert r.status_code == 200, r.text
    edited = r.json()["scenes"][1]
    assert r.json()["version"] == 2
    assert edited["lines"] == [{"speaker": "narrator", "text": line["text"].strip()}]
    assert edited["narration"] == "Two small hearts pump blood to the gills."
    assert edited["est_duration_s"] == 3.2


@pytest.mark.parametrize(
    "body",
    [
        {"lines": [{"speaker": "narrator", "text": "One."}, {"speaker": "narrator", "text": "2"}]},
        {"lines": [{"speaker": "someone", "text": "Hello."}]},
        {"lines": [{"speaker": "narrator", "text": "  "}]},
        {"lines": []},
        {"narration": "Hello.", "lines": [{"speaker": "narrator", "text": "Hello."}]},
    ],
)
def test_bad_lines_on_a_single_are_422(harness: Harness, body: dict[str, Any]) -> None:
    pid = scripted(harness)
    scene = script(harness, pid)["scenes"][0]
    response = patch(harness, pid, scene["id"], **body)
    assert response.status_code == 422, response.text
    assert script(harness, pid)["version"] == 1
