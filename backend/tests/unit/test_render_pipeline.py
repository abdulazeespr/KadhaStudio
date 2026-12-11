"""The shared render pipeline with a fake process runner (W6-AC6 to W6-AC9).

No FFmpeg or Node is needed: the fake runner writes each command's output file and records the
command. Real renders are checked by E2E-1.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from kadha_studio.adapters.fakes import FakeStorage
from kadha_studio.adapters.ffmpeg import FfmpegRenderer
from kadha_studio.adapters.remotion import RemotionRenderer
from kadha_studio.core.domain import AssetKind
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.render_plan import AudioPart, RenderAsset, RenderPlan, RenderScene
from kadha_studio.core.voice import SpeakerWord


class FakeRunner:
    def __init__(self, fail_on: str | None = None) -> None:
        self.calls: list[tuple[list[str], Path | None]] = []
        self.fail_on = fail_on

    async def __call__(self, args: Sequence[str], timeout_s: float, cwd: Path | None) -> None:
        self.calls.append((list(args), cwd))
        if self.fail_on and self.fail_on in args[1]:
            raise KadhaError(
                ErrorCode.RENDER_FAILED, "remotion exited with code 1", details={"stderr_tail": "x"}
            )
        output = self.output(args)
        output.write_bytes(b"\xff\xd8\xff" if output.suffix == ".jpg" else b"data")

    @staticmethod
    def output(args: Sequence[str]) -> Path:
        return Path(args[4]) if args[1] == "render" else Path(args[-1])

    def segments(self) -> int:
        return sum(1 for args, _ in self.calls if self.output(args).name.startswith("segment_"))

    def remotion(self) -> list[tuple[list[str], Path | None]]:
        return [(args, cwd) for args, cwd in self.calls if args[1] == "render"]


def scene(position: int, text: str, asset: RenderAsset | None = None) -> RenderScene:
    return RenderScene(
        position=position,
        duration_s=2.25,
        audio=[AudioPart(key=f"voice/{position}.mp3", duration_s=2.25)],
        asset=asset,
        on_screen_text=f"Scene {position}",
        words=[
            SpeakerWord(word=w, start_s=i * 0.4, end_s=i * 0.4 + 0.3, speaker="narrator")
            for i, w in enumerate(text.split())
        ],
    )


VIDEO = RenderAsset(key="assets/pexels-1.mp4", kind=AssetKind.VIDEO, width=1080, height=1920)


def plan(*scenes: RenderScene) -> RenderPlan:
    return RenderPlan(
        project_id="p1",
        script_version=1,
        scenes=list(scenes),
        output_key="renders/v1.mp4",
        thumbnail_key="renders/v1.jpg",
    )


@pytest.fixture
async def storage(tmp_path: Path) -> FakeStorage:
    store = FakeStorage(tmp_path / "store")
    for i in range(3):
        await store.put(f"voice/{i}.mp3", b"mp3", "audio/mpeg")
    await store.put(VIDEO.key, b"mp4", "video/mp4")
    return store


def ffmpeg(
    storage: FakeStorage, runner: FakeRunner, progress: list[tuple[int, int]]
) -> FfmpegRenderer:
    async def report(done: int, total: int) -> None:
        progress.append((done, total))

    return FfmpegRenderer(storage, run=runner, progress=report)


async def test_progress_thumbnail_and_captions(storage: FakeStorage) -> None:
    runner, progress = FakeRunner(), []
    result = await ffmpeg(storage, runner, progress).render(
        plan(scene(0, "One two three", VIDEO), scene(1, "four"))
    )
    assert progress == [(1, 2), (2, 2)]  # RND-4
    assert result.thumbnail_key == "renders/v1.jpg"  # RND-7
    assert (await storage.get("renders/v1.jpg"))[:3] == b"\xff\xd8\xff"
    final = next(args for args, _ in runner.calls if "-vf" in args and "-movflags" in args)
    assert final[final.index("-vf") + 1].startswith("ass=filename=")  # RND-8 static captions


async def test_only_the_changed_scene_is_rendered_again(storage: FakeStorage) -> None:
    first = FakeRunner()
    await ffmpeg(storage, first, []).render(plan(scene(0, "a b", VIDEO), scene(1, "c d")))
    assert first.segments() == 2
    again = FakeRunner()
    edited = scene(1, "c d")
    edited = edited.model_copy(
        update={"duration_s": 3.0, "audio": [AudioPart(key="voice/1.mp3", duration_s=3.0)]}
    )
    await ffmpeg(storage, again, []).render(plan(scene(0, "a b", VIDEO), edited))
    assert again.segments() == 1  # RND-3


def remotion(tmp_path: Path, storage: FakeStorage, runner: FakeRunner) -> RemotionRenderer:
    bundle = tmp_path / "renderer" / "build"
    (bundle / "public" / "fonts").mkdir(parents=True)
    (bundle / "public" / "fonts" / "NotoSans-Bold.ttf").write_bytes(b"font")
    (bundle / "index.html").write_text("<html>")
    (bundle / "bundle.js").write_text("js")
    return RemotionRenderer(
        storage, bundle_dir=bundle, project_dir=bundle.parent, concurrency=3, run=runner
    )


async def test_remotion_serves_the_bundle_with_the_job_media(
    tmp_path: Path, storage: FakeStorage
) -> None:
    runner = FakeRunner()
    renderer = remotion(tmp_path, storage, runner)
    seen: dict[str, object] = {}
    original = renderer.render_segment

    async def spy(*args: object) -> None:
        await original(*args)  # type: ignore[arg-type]
        work = args[3]
        assert isinstance(work, Path)
        serve = work / "serve"
        seen["files"] = sorted(p.name for p in (serve / "public").iterdir())
        seen["index"] = (serve / "index.html").read_text()
        seen["props"] = json.loads((work / "props_0.json").read_text())

    renderer.render_segment = spy  # type: ignore[method-assign]
    await renderer.render(plan(scene(0, "An octopus has three hearts", VIDEO)))

    calls = runner.remotion()
    assert len(calls) == 1
    args, cwd = calls[0]
    assert args[0] == str(tmp_path / "renderer" / "node_modules" / ".bin" / "remotion")
    assert cwd == tmp_path / "renderer"
    assert "--concurrency=3" in args
    props = seen["props"]
    assert isinstance(props, dict)
    assert props["asset"]["file"] in seen["files"]  # type: ignore[index]
    assert "fonts" in seen["files"]  # type: ignore[operator]
    assert seen["index"] == "<html>"
    assert [c["words"][0]["text"] for c in props["cues"]] == ["An", "three"]
    final = next(a for a, _ in runner.calls if "-movflags" in a)
    assert "-vf" not in final  # captions are already in the frames


async def test_a_new_bundle_renders_every_segment_again(
    tmp_path: Path, storage: FakeStorage
) -> None:
    first = FakeRunner()
    renderer = remotion(tmp_path, storage, first)
    await renderer.render(plan(scene(0, "a b", VIDEO)))
    (tmp_path / "renderer" / "build" / "bundle.js").write_text("changed")
    again = FakeRunner()
    await remotion_again(tmp_path, storage, again).render(plan(scene(0, "a b", VIDEO)))
    assert len(first.remotion()) == len(again.remotion()) == 1


def remotion_again(tmp_path: Path, storage: FakeStorage, runner: FakeRunner) -> RemotionRenderer:
    bundle = tmp_path / "renderer" / "build"
    return RemotionRenderer(storage, bundle_dir=bundle, project_dir=bundle.parent, run=runner)


async def test_a_failing_segment_raises_render_failed(tmp_path: Path, storage: FakeStorage) -> None:
    renderer = remotion(tmp_path, storage, FakeRunner(fail_on="render"))
    with pytest.raises(KadhaError) as caught:
        await renderer.render(plan(scene(0, "a b")))
    assert caught.value.code is ErrorCode.RENDER_FAILED
    assert caught.value.details["stderr_tail"] == "x"
