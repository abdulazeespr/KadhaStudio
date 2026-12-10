"""Voiceover per line through the API (spec W5 3.2: VOX-1 to VOX-4, VOX-7)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select

from kadha_studio.adapters.fakes import FakeTts
from kadha_studio.core.ports import SpeechResult
from kadha_studio.db.models import Scene, Script, UsageRecord, Voiceover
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


def tts_calls(h: Harness) -> list[tuple[str, str, str, str | None]]:
    tts = h.providers.tts
    assert isinstance(tts, FakeTts)
    return tts.calls


def voice(h: Harness, pid: str, **body: Any) -> Any:
    return h.client.post(f"{BASE}/{pid}/voiceover", json=body)


def latest_rows(h: Harness, pid: str) -> list[Voiceover]:
    async def fetch() -> list[Voiceover]:
        async with h.container.sessions() as session:
            version = await session.scalar(
                select(Script.id)
                .where(Script.project_id == UUID(pid))
                .order_by(Script.version.desc())
                .limit(1)
            )
            rows = await session.scalars(
                select(Voiceover)
                .join(Scene, Scene.id == Voiceover.scene_id)
                .where(Scene.script_id == version)
                .order_by(Scene.position, Voiceover.line_index)
            )
            return list(rows)

    rows: list[Voiceover] = h.client.portal.call(fetch)  # type: ignore[union-attr]
    return rows


def usage(h: Harness, pid: str) -> list[UsageRecord]:
    async def fetch() -> list[UsageRecord]:
        async with h.container.sessions() as session:
            rows = await session.scalars(
                select(UsageRecord).where(UsageRecord.project_id == UUID(pid))
            )
            return list(rows)

    records: list[UsageRecord] = h.client.portal.call(fetch)  # type: ignore[union-attr]
    return records


def test_one_row_per_line_with_audio_and_timings(harness: Harness) -> None:
    """W5-AC3 (VOX-1)."""
    pid = scripted(harness)
    assert voice(harness, pid).status_code == 202
    scenes = harness.client.get(f"{BASE}/{pid}/script").json()["scenes"]
    rows = latest_rows(harness, pid)
    assert len(rows) == sum(len(s["lines"]) for s in scenes)
    storage = harness.providers.storage
    for row, scene in zip(rows, scenes, strict=True):
        assert (str(row.scene_id), row.line_index, row.speaker) == (scene["id"], 0, "narrator")
        assert row.word_timings
        assert not row.timings_estimated
        assert [t["word"] for t in row.word_timings] == scene["narration"].split()
        assert row.model == harness.settings.elevenlabs_model
        assert harness.client.portal.call(storage.exists, row.storage_key)  # type: ignore[union-attr]
    assert harness.client.get(f"{BASE}/{pid}/status").json()["status"] == "VOICED"


def test_editing_one_scene_voices_only_that_line(harness: Harness) -> None:
    """W5-AC4 (VOX-2): unchanged lines are copied, with no provider call and no usage."""
    pid = scripted(harness)
    voice(harness, pid)
    first_calls, first_usage = len(tts_calls(harness)), len(usage(harness, pid))
    before = [r.storage_key for r in latest_rows(harness, pid)]

    scene = harness.client.get(f"{BASE}/{pid}/script").json()["scenes"][2]
    edited = "Two small hearts pump blood to the gills."
    harness.client.patch(f"{BASE}/{pid}/scenes/{scene['id']}", json={"narration": edited})
    assert voice(harness, pid).status_code == 202

    new_calls = tts_calls(harness)[first_calls:]
    assert [call[0] for call in new_calls] == [edited]
    assert len(usage(harness, pid)) == first_usage + 1
    rows = latest_rows(harness, pid)
    after = [r.storage_key for r in rows]
    assert after[:2] + after[3:] == before[:2] + before[3:]
    assert after[2] != before[2]
    assert [r.characters_used for r in rows].count(0) == len(rows) - 1


def test_each_call_writes_a_usage_record(harness: Harness) -> None:
    """VOX-3: one UsageRecord per provider call, in characters."""
    pid = scripted(harness)
    voice(harness, pid)
    records = usage(harness, pid)
    calls = tts_calls(harness)
    assert len(records) == len(calls)
    assert {(r.operation, r.unit_type, r.provider) for r in records} == {
        ("tts.synthesize", "characters", "fake")
    }
    assert sum(r.units for r in records) == sum(len(c[0]) for c in calls)


def test_over_the_daily_limit_is_429_with_no_call(migrated_url: str, tmp_path: Path) -> None:
    """W5-AC5 (VOX-3)."""
    with api_harness(migrated_url, tmp_path, daily_tts_character_limit=10) as h:
        pid = scripted(h)
        response = voice(h, pid)
        assert response.status_code == 429, response.text
        error = response.json()["error"]
        assert error["code"] == "QUOTA_EXCEEDED"
        assert error["details"]["limit"] == 10
        assert tts_calls(h) == []
        assert h.client.get(f"{BASE}/{pid}/status").json()["status"] == "SCRIPTED"


def test_cached_lines_do_not_count_against_the_limit(migrated_url: str, tmp_path: Path) -> None:
    """A fully cached re-run needs no new characters, so a tiny limit does not block it."""
    with api_harness(migrated_url, tmp_path) as h:
        pid = scripted(h)
        voice(h, pid)
    with api_harness(migrated_url, tmp_path, daily_tts_character_limit=1) as h:
        scene = h.client.get(f"{BASE}/{pid}/script").json()["scenes"][0]
        h.client.patch(f"{BASE}/{pid}/scenes/{scene['id']}", json={"locked": True})
        assert voice(h, pid).status_code == 202
        assert tts_calls(h) == []
        assert h.client.get(f"{BASE}/{pid}/status").json()["status"] == "VOICED"


def test_unknown_voice_is_422_and_voices_lists_the_default(
    migrated_url: str, tmp_path: Path
) -> None:
    """W5-AC6 (VOX-4)."""
    with api_harness(migrated_url, tmp_path, elevenlabs_voice_ids="v-main,v-alt") as h:
        assert h.client.get("/api/v1/voices").json() == [
            {"id": "v-main", "is_default": True},
            {"id": "v-alt", "is_default": False},
        ]
        pid = scripted(h)
        assert voice(h, pid, voice_id="nope").status_code == 422
        assert voice(h, pid, voice_id="v-alt").status_code == 202
        assert {c[2] for c in tts_calls(h)} == {"v-alt"}


def test_fake_mode_lists_the_fake_voice(harness: Harness) -> None:
    assert harness.client.get("/api/v1/voices").json() == [{"id": "fake-voice", "is_default": True}]
    pid = scripted(harness)
    assert voice(harness, pid, voice_id="nope").status_code == 422
    assert tts_calls(harness) == []


class NoTimingsTts(FakeTts):
    async def synthesize(
        self, *, text: str, language: str, voice_id: str, model: str | None = None
    ) -> SpeechResult:
        result = await super().synthesize(
            text=text, language=language, voice_id=voice_id, model=model
        )
        return result.model_copy(update={"word_timings": []})


def test_missing_timings_are_spread_evenly(migrated_url: str, tmp_path: Path) -> None:
    """Spec W5 3.2.7: no timings from the provider → even timings, `timings_estimated`."""
    providers = fake_providers(tmp_path)
    providers = type(providers)(
        llm=providers.llm,
        search=providers.search,
        tts=NoTimingsTts(),
        stock=providers.stock,
        storage=providers.storage,
    )
    with api_harness(migrated_url, tmp_path, providers=providers) as h:
        pid = scripted(h)
        voice(h, pid)
        for row in latest_rows(h, pid):
            assert row.timings_estimated
            assert row.word_timings[-1]["end_s"] == pytest.approx(row.duration_s)
