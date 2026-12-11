"""RND-5 and RND-6 groundwork: the runner keeps the stderr tail and kills hung processes."""

import sys
from pathlib import Path

import pytest

from kadha_studio.adapters.fakes import FakeStorage
from kadha_studio.adapters.ffmpeg import FfmpegRenderer
from kadha_studio.adapters.ffmpeg.runner import STDERR_TAIL_BYTES, run_ffmpeg
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.render_plan import AudioPart, RenderPlan, RenderScene

PY = sys.executable


async def test_success_returns_none() -> None:
    await run_ffmpeg([PY, "-c", "pass"])


async def test_non_zero_exit_keeps_the_last_4_kb_of_stderr() -> None:
    script = "import sys; sys.stderr.write('x' * 5000 + 'END'); sys.exit(3)"
    with pytest.raises(KadhaError) as caught:
        await run_ffmpeg([PY, "-c", script])
    assert caught.value.code is ErrorCode.RENDER_FAILED
    tail = caught.value.details["stderr_tail"]
    assert len(tail) == STDERR_TAIL_BYTES
    assert tail.endswith("END")
    assert "code 3" in caught.value.message


async def test_timeout_kills_the_process() -> None:
    with pytest.raises(KadhaError) as caught:
        await run_ffmpeg([PY, "-c", "import time; time.sleep(30)"], timeout_s=0.5)
    assert caught.value.code is ErrorCode.RENDER_FAILED
    assert "timed out" in caught.value.message


async def test_missing_binary_is_a_render_failure() -> None:
    with pytest.raises(KadhaError) as caught:
        await run_ffmpeg(["/nonexistent/ffmpeg", "-version"])
    assert caught.value.code is ErrorCode.RENDER_FAILED


async def test_renderer_rejects_plans_over_the_maximum(tmp_path: Path) -> None:
    scene = RenderScene(
        position=0,
        duration_s=50,
        audio=[AudioPart(key="a.wav", duration_s=50)],
    )
    plan = RenderPlan(
        project_id="p",
        script_version=1,
        scenes=[scene, scene],
        output_key="o.mp4",
        thumbnail_key="o.jpg",
    )
    renderer = FfmpegRenderer(FakeStorage(tmp_path), max_seconds=90)
    with pytest.raises(KadhaError) as caught:
        await renderer.render(plan)
    assert caught.value.code is ErrorCode.VALIDATION_ERROR
