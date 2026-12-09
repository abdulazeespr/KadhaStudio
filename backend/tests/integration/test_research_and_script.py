"""Week 3 through the API with Postgres and fakes (spec W3: RES-5, RES-6, SCR-1 to SCR-4)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from kadha_studio.adapters.fakes import FakeLlm
from kadha_studio.adapters.fakes.llm import load_fixture
from kadha_studio.core.text import starts_with
from tests.support.pipeline import Harness, api_harness, fake_providers

BASE = "/api/v1/projects"


@pytest.fixture
def harness(migrated_url: str, tmp_path: Path) -> Iterator[Harness]:
    with api_harness(migrated_url, tmp_path) as h:
        yield h


def scripted(h: Harness, **body: Any) -> str:
    project = h.client.post(BASE, json={"topic_input": "octopus hearts", **body}).json()
    pid = str(project["id"])
    assert h.client.post(f"{BASE}/{pid}/script").status_code == 202
    assert h.client.get(f"{BASE}/{pid}/status").json()["status"] == "SCRIPTED"
    return pid


def get(h: Harness, path: str) -> Any:
    response = h.client.get(f"{BASE}/{path}")
    assert response.status_code == 200, response.text
    return response.json()


# --- RES-5, RES-6 --------------------------------------------------------------------------


def test_more_ideas_returns_no_duplicate_titles(harness: Harness) -> None:
    pid = harness.client.post(BASE, json={"topic_input": "octopus hearts"}).json()["id"]
    harness.client.post(f"{BASE}/{pid}/research", json={})
    shown = [t["title"] for t in get(harness, f"{pid}/topics")]

    response = harness.client.post(f"{BASE}/{pid}/research", json={"exclude_titles": shown})
    assert response.status_code == 202
    topics = get(harness, f"{pid}/topics")
    new = [t["title"] for t in topics if t["title"] not in shown]
    assert len(topics) == len(shown) + len(new)  # nothing repeated
    assert 5 <= len(new) <= 8


def test_pick_a_researched_idea(harness: Harness) -> None:
    pid = harness.client.post(BASE, json={}).json()["id"]  # RES-1: open exploration
    harness.client.post(f"{BASE}/{pid}/research", json={})
    topic = get(harness, f"{pid}/topics")[2]
    response = harness.client.post(f"{BASE}/{pid}/topics/select", json={"topic_id": topic["id"]})
    assert response.json()["selected_topic_id"] == topic["id"]  # RES-5
    assert harness.client.post(f"{BASE}/{pid}/script").status_code == 202
    llm = harness.providers.llm
    assert isinstance(llm, FakeLlm)
    assert f"Topic: {topic['title']}" in llm.calls[-1][2]


# --- SCR-1, SCR-3, SCR-4 -------------------------------------------------------------------


def test_script_meets_the_ranges_and_opens_with_the_selected_hook(harness: Harness) -> None:
    pid = scripted(harness)
    hooks = get(harness, f"{pid}/hooks")
    assert 5 <= len(hooks) <= 10
    assert all(len(h["text"].split()) <= 20 for h in hooks)
    script = get(harness, f"{pid}/script")
    selected = get(harness, pid)["selected_hook_id"]
    hook_text = next(h["text"] for h in hooks if h["id"] == selected)
    assert starts_with(script["scenes"][0]["narration"], hook_text)  # SCR-3
    assert 51 <= script["est_total_seconds"] <= 69
    for scene in script["scenes"]:
        assert 3 <= scene["est_duration_s"] <= 15
        assert 2 <= len(scene["search_keywords"]) <= 4  # SCR-4
        assert scene["visual_description"]


def test_script_retries_once_after_out_of_range_output(migrated_url: str, tmp_path: Path) -> None:
    good = load_fixture("ScriptOutput")
    assert isinstance(good, dict)
    too_short = {**good, "scenes": good["scenes"][:2]}
    llm = FakeLlm({"ScriptOutput": [too_short, good]})
    with api_harness(migrated_url, tmp_path, providers=fake_providers(tmp_path, llm=llm)) as h:
        pid = scripted(h)
        assert len(get(h, f"{pid}/script")["scenes"]) == 5
    script_calls = [c for c in llm.calls if c[0] == "ScriptOutput"]
    assert len(script_calls) == 2
    assert "you returned 2" in script_calls[1][2]


def test_script_fails_after_two_bad_answers(migrated_url: str, tmp_path: Path) -> None:
    hooks = load_fixture("HookSet")
    assert isinstance(hooks, dict)
    one_hook = {"hooks": hooks["hooks"][:1]}
    llm = FakeLlm({"HookSet": [one_hook, one_hook]})
    with api_harness(migrated_url, tmp_path, providers=fake_providers(tmp_path, llm=llm)) as h:
        pid = h.client.post(BASE, json={"topic_input": "octopus"}).json()["id"]
        h.client.post(f"{BASE}/{pid}/script")
        body = get(h, f"{pid}/status")
    assert body["status"] == "FAILED"
    assert body["error"]["code"] == "INVALID_MODEL_OUTPUT"


def test_script_step_prepends_a_missing_hook(migrated_url: str, tmp_path: Path) -> None:
    good = load_fixture("ScriptOutput")
    assert isinstance(good, dict)
    scenes = [dict(s) for s in good["scenes"]]
    scenes[0]["narration"] = "An octopus lives that way every single day."
    llm = FakeLlm({"ScriptOutput": {**good, "scenes": scenes}})
    with api_harness(migrated_url, tmp_path, providers=fake_providers(tmp_path, llm=llm)) as h:
        pid = scripted(h)
        narration = get(h, f"{pid}/script")["scenes"][0]["narration"]
    assert (
        narration
        == "What if your heart had two backups? An octopus lives that way every single day."
    )


# --- SCR-2 ---------------------------------------------------------------------------------


def test_selecting_another_hook_adds_a_version_with_a_new_opening(harness: Harness) -> None:
    pid = scripted(harness)
    v1 = get(harness, f"{pid}/script")
    hooks = get(harness, f"{pid}/hooks")
    response = harness.client.post(f"{BASE}/{pid}/hooks/select", json={"hook_id": hooks[2]["id"]})
    assert response.status_code == 200, response.text
    assert response.json()["selected_hook_id"] == hooks[2]["id"]

    v2 = get(harness, f"{pid}/script")
    assert v2["version"] == 2
    opening = v2["scenes"][0]["narration"]
    assert opening.startswith(hooks[2]["text"])
    assert "An octopus lives that way every single day." in opening
    assert not starts_with(opening, hooks[0]["text"])
    assert [s["narration"] for s in v2["scenes"][1:]] == [s["narration"] for s in v1["scenes"][1:]]


def test_editing_the_hook_text_updates_hook_and_opening(harness: Harness) -> None:
    pid = scripted(harness)
    selected = get(harness, pid)["selected_hook_id"]
    response = harness.client.post(
        f"{BASE}/{pid}/hooks/select",
        json={
            "hook_id": selected,
            "custom_text": "  Your heart has   no backup. An octopus has two. ",
        },
    )
    assert response.status_code == 200
    hook = next(h for h in get(harness, f"{pid}/hooks") if h["id"] == selected)
    assert hook["text"] == "Your heart has no backup. An octopus has two."
    assert get(harness, f"{pid}/script")["scenes"][0]["narration"].startswith(hook["text"])


def test_reselecting_the_same_hook_keeps_the_version(harness: Harness) -> None:
    pid = scripted(harness)
    selected = get(harness, pid)["selected_hook_id"]
    harness.client.post(f"{BASE}/{pid}/hooks/select", json={"hook_id": selected})
    assert get(harness, f"{pid}/script")["version"] == 1


def test_hook_select_validation(harness: Harness) -> None:
    pid = scripted(harness)
    hook_id = get(harness, f"{pid}/hooks")[0]["id"]
    too_long = " ".join(["word"] * 21)
    bad = harness.client.post(
        f"{BASE}/{pid}/hooks/select", json={"hook_id": hook_id, "custom_text": too_long}
    )
    assert bad.status_code == 422
    unknown = harness.client.post(
        f"{BASE}/{pid}/hooks/select", json={"hook_id": "00000000-0000-4000-8000-00000000abcd"}
    )
    assert unknown.status_code == 404
    other = scripted(harness)
    foreign = harness.client.post(f"{BASE}/{other}/hooks/select", json={"hook_id": hook_id})
    assert foreign.status_code == 404
