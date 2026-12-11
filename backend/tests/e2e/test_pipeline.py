"""E2E-1 in fake mode (PRD 17.1, W2-AC8): topic to MP4, checked with ffprobe.

Needs Docker (Postgres) and FFmpeg on PATH. CI installs FFmpeg; locally the test skips without it.
"""

import json
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import url2pathname
from uuid import UUID

import pytest

from kadha_studio.config.settings import Settings
from kadha_studio.core.domain import StepName
from kadha_studio.core.events import STEP_EVENTS
from kadha_studio.core.timing import scene_duration
from kadha_studio.worker.render import WorkerContainer, run_render
from tests.support.pipeline import Harness, api_harness

FFPROBE = shutil.which("ffprobe")
pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and FFPROBE), reason="needs FFmpeg and ffprobe"
)

BASE = "/api/v1/projects"


BUNDLE = Settings(_env_file=None).remotion_bundle_dir  # type: ignore[call-arg]
RENDERERS = [
    "ffmpeg",
    pytest.param(
        "remotion",
        marks=pytest.mark.skipif(
            not (BUNDLE / "index.html").exists(),
            reason="needs the Remotion bundle (runs in the worker image, W6-AC12)",
        ),
    ),
]


def wire_worker(h: Harness) -> None:
    worker = WorkerContainer(
        settings=h.settings, sessions=h.container.sessions, storage=h.providers.storage
    )

    async def render(data: dict[str, Any]) -> Any:
        return await run_render(worker, UUID(str(data["project_id"])), final_attempt=True)

    h.events.handlers[STEP_EVENTS[StepName.RENDER]] = render


def probe(path: Path) -> dict[str, Any]:
    assert FFPROBE is not None
    output = subprocess.run(  # noqa: S603 - fixed arguments
        [
            FFPROBE,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    result: dict[str, Any] = json.loads(output)
    return result


@pytest.mark.parametrize("renderer", RENDERERS)
def test_e2e_1_fake_pipeline_renders_an_mp4(
    migrated_url: str, tmp_path: Path, renderer: str
) -> None:
    with api_harness(migrated_url, tmp_path, renderer=renderer) as h:
        wire_worker(h)
        client = h.client
        pid = client.post(BASE, json={"title": "E2E", "topic_input": "octopus hearts"}).json()["id"]

        def step(path: str, expected: str, body: dict[str, Any] | None = None) -> None:
            response = client.post(f"{BASE}/{pid}/{path}", json=body or {})
            assert response.status_code == 202, response.text
            assert not h.events.errors, h.events.errors
            assert client.get(f"{BASE}/{pid}/status").json()["status"] == expected

        step("research", "RESEARCHED")
        topic = client.get(f"{BASE}/{pid}/topics").json()[0]
        assert client.post(f"{BASE}/{pid}/topics/select", json={"topic_id": topic["id"]}).is_success
        step("script", "SCRIPTED")
        step("voiceover", "VOICED")
        step("assets/search", "ASSEMBLED")
        step("render", "RENDERED")

        status = client.get(f"{BASE}/{pid}/status").json()
        assert {s["name"]: s["state"] for s in status["steps"]} == dict.fromkeys(
            ["research", "script", "voiceover", "assets", "render"], "succeeded"
        )
        render = next(s for s in status["steps"] if s["name"] == "render")
        assert render["progress"] == {"done": 5, "total": 5}

        export = client.get(f"{BASE}/{pid}/export").json()
        assert export["script_markdown"].startswith("# ")
        assert len(export["attribution"]) == 5
        narrations = [s["narration"] for s in client.get(f"{BASE}/{pid}/script").json()["scenes"]]

    # FakeTts speaks 1 s per 3 words (rounded up); the render pads each scene (PRD 14).
    expected = sum(scene_duration(max(1, math.ceil(len(n.split()) / 3))) for n in narrations)
    assert export["duration_s"] == pytest.approx(expected)

    video = Path(url2pathname(urlparse(export["video_url"]).path))
    info = probe(video)
    streams = {s["codec_type"]: s for s in info["streams"]}
    assert streams["video"]["codec_name"] == "h264"
    assert (streams["video"]["width"], streams["video"]["height"]) == (1080, 1920)
    assert streams["video"]["r_frame_rate"] == "30/1"
    assert streams["audio"]["codec_name"] == "aac"
    assert streams["audio"]["sample_rate"] == "48000"
    assert streams["audio"]["channels"] == 2
    assert abs(float(info["format"]["duration"]) - expected) <= 1.0  # RND-1
    assert video.with_suffix(".jpg").read_bytes()[:3] == b"\xff\xd8\xff"  # RND-7: a JPEG
