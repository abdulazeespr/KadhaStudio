"""Project API against Postgres with fake providers (spec W2, W2-AC1 to W2-AC5)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from kadha_studio.adapters.fakes import FakeLlm, FakeSearch
from kadha_studio.adapters.fakes.search import FAKE_RESULTS
from kadha_studio.core.domain import StepName
from kadha_studio.core.events import STEP_EVENTS
from tests.support.pipeline import Harness, api_harness, fake_providers

BASE = "/api/v1/projects"


@pytest.fixture
def harness(migrated_url: str, tmp_path: Path) -> Iterator[Harness]:
    with api_harness(migrated_url, tmp_path) as h:
        yield h


def create(h: Harness, **body: Any) -> dict[str, Any]:
    response = h.client.post(BASE, json=body)
    assert response.status_code == 201, response.text
    project: dict[str, Any] = response.json()
    return project


def status(h: Harness, project_id: str) -> dict[str, Any]:
    response = h.client.get(f"{BASE}/{project_id}/status")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def step_state(body: dict[str, Any], name: str) -> str:
    return next(str(s["state"]) for s in body["steps"] if s["name"] == name)


# --- PRJ-1, PRJ-4 --------------------------------------------------------------------------


def test_create_project_defaults(harness: Harness) -> None:
    project = create(harness, title="Octopus hearts")
    assert project["status"] == "DRAFT"
    assert project["language"] == "en"
    assert project["target_seconds"] == 60
    assert project["topic_input"] is None


def test_create_rejects_out_of_range_input(harness: Harness) -> None:
    response = harness.client.post(BASE, json={"target_seconds": 20})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    response = harness.client.post(BASE, json={"topic_input": "x" * 501})
    assert response.status_code == 422


def test_list_is_newest_first(harness: Harness) -> None:
    first, second = create(harness, title="first"), create(harness, title="second")
    ids = [p["id"] for p in harness.client.get(BASE).json()]
    assert ids.index(second["id"]) < ids.index(first["id"])


def test_unknown_project_is_404(harness: Harness) -> None:
    response = harness.client.get(f"{BASE}/00000000-0000-4000-8000-00000000abcd")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


# --- W2-AC2: steps out of order ------------------------------------------------------------


@pytest.mark.parametrize("path", ["voiceover", "assets/search", "render"])
def test_step_in_wrong_status_is_409(harness: Harness, path: str) -> None:
    project = create(harness)
    response = harness.client.post(f"{BASE}/{project['id']}/{path}", json={})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_STATE"
    assert harness.events.sent == []


def test_script_needs_a_topic(harness: Harness) -> None:
    project = create(harness)
    response = harness.client.post(f"{BASE}/{project['id']}/script")
    assert response.status_code == 409


# --- Research, topics, W2-AC3, W2-AC4 ------------------------------------------------------


def test_research_saves_topics_and_reports_queries(harness: Harness) -> None:
    project = create(harness, topic_input="octopus hearts")
    response = harness.client.post(f"{BASE}/{project['id']}/research", json={})
    assert response.status_code == 202
    assert harness.events.sent[-1][0] == STEP_EVENTS[StepName.RESEARCH]

    body = status(harness, project["id"])
    assert body["status"] == "RESEARCHED"
    assert step_state(body, "research") == "succeeded"
    search = harness.providers.search
    assert isinstance(search, FakeSearch)
    assert body["research"]["queries_run"] == search.queries  # RES-4
    assert 1 <= len(search.queries) <= 8  # RES-3
    assert body["current_step"] is None

    topics = harness.client.get(f"{BASE}/{project['id']}/topics").json()
    assert 5 <= len(topics) <= 8
    allowed = {r.url for r in FAKE_RESULTS}
    for topic in topics:
        assert {s["url"] for s in topic["sources"]} <= allowed  # RES-2


def test_rerun_with_same_inputs_makes_no_provider_call(harness: Harness) -> None:
    project = create(harness, topic_input="octopus hearts")
    search = harness.providers.search
    assert isinstance(search, FakeSearch)
    harness.client.post(f"{BASE}/{project['id']}/research", json={})
    calls = len(search.queries)
    harness.client.post(f"{BASE}/{project['id']}/research", json={})
    assert len(search.queries) == calls


def test_select_topic_then_script(harness: Harness) -> None:
    project = create(harness)
    pid = project["id"]
    selected = harness.client.post(
        f"{BASE}/{pid}/topics/select", json={"custom_topic": "Why octopuses have three hearts"}
    )
    assert selected.status_code == 200
    assert selected.json()["selected_topic_id"] is not None

    assert harness.client.post(f"{BASE}/{pid}/script").status_code == 202
    assert status(harness, pid)["status"] == "SCRIPTED"

    script = harness.client.get(f"{BASE}/{pid}/script").json()
    assert script["version"] == 1
    assert len(script["scenes"]) == 5
    assert [s["position"] for s in script["scenes"]] == [0, 1, 2, 3, 4]
    hooks = harness.client.get(f"{BASE}/{pid}/hooks").json()
    detail = harness.client.get(f"{BASE}/{pid}").json()
    assert detail["selected_hook_id"] == hooks[0]["id"]
    assert detail["script"]["scene_count"] == 5


def test_select_topic_needs_exactly_one_field(harness: Harness) -> None:
    project = create(harness)
    response = harness.client.post(f"{BASE}/{project['id']}/topics/select", json={})
    assert response.status_code == 422


# --- W2-AC5: failure -----------------------------------------------------------------------


def test_failing_step_marks_the_project_failed(migrated_url: str, tmp_path: Path) -> None:
    llm = FakeLlm(overrides={"ScriptOutput": {"not": "a script"}})
    with api_harness(migrated_url, tmp_path, providers=fake_providers(tmp_path, llm=llm)) as h:
        project = create(h, topic_input="octopus hearts")
        assert h.client.post(f"{BASE}/{project['id']}/script").status_code == 202
        body = status(h, project["id"])
    assert body["status"] == "FAILED"
    assert step_state(body, "script") == "failed"
    assert body["error"]["step"] == "script"
    assert body["error"]["code"] == "INVALID_MODEL_OUTPUT"
    # A failed project refuses new steps until a retry (week 7).
    assert h.events.errors, "the step error reached the event runner"
