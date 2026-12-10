"""`Renderer` port on FFmpeg (PRD section 14). Runs only in the worker (RND-2)."""

import asyncio
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path, PurePosixPath

from kadha_studio.adapters.ffmpeg.commands import (
    build_audio_cmd,
    build_concat_cmd,
    build_final_cmd,
    build_segment_cmd,
    concat_list,
)
from kadha_studio.adapters.ffmpeg.runner import DEFAULT_TIMEOUT_S, run_ffmpeg
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import StorageProvider
from kadha_studio.core.render_plan import RenderPlan, RenderResult

Progress = Callable[[int, int], Awaitable[None]]


async def _no_progress(done: int, total: int) -> None:
    return None


class FfmpegRenderer:
    def __init__(
        self,
        storage: StorageProvider,
        *,
        ffmpeg: str = "ffmpeg",
        max_seconds: float = 90.0,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        progress: Progress = _no_progress,
    ) -> None:
        self._storage = storage
        self._ffmpeg = ffmpeg
        self._max_seconds = max_seconds
        self._timeout_s = timeout_s
        self._progress = progress

    async def _fetch(self, key: str, target: Path) -> Path:
        path = target.with_suffix(PurePosixPath(key).suffix)
        data = await self._storage.get(key)
        await asyncio.to_thread(path.write_bytes, data)
        return path

    async def _run(self, args: list[str]) -> None:
        await run_ffmpeg(args, timeout_s=self._timeout_s)

    async def render(self, plan: RenderPlan) -> RenderResult:
        total_s = plan.total_duration_s
        if total_s > self._max_seconds:
            raise KadhaError(
                ErrorCode.VALIDATION_ERROR,
                f"Video would be {total_s:.1f} s; the maximum is {self._max_seconds:.0f} s",
            )
        with tempfile.TemporaryDirectory(prefix="kadha-render-") as tmp:
            work = Path(tmp)
            segments: list[Path] = []
            voices: list[tuple[Path, float]] = []
            scenes = sorted(plan.scenes, key=lambda s: s.position)
            for index, scene in enumerate(scenes):
                for part_index, part in enumerate(scene.audio):
                    target = work / f"voice_{index}_{part_index}"
                    voices.append((await self._fetch(part.key, target), part.duration_s))
                source = (
                    await self._fetch(scene.asset_key, work / f"asset_{index}")
                    if scene.asset_key
                    else None
                )
                segment = work / f"segment_{index}.mp4"
                await self._run(
                    build_segment_cmd(
                        source=source,
                        kind=scene.asset_kind,
                        duration_s=scene.duration_s,
                        output=segment,
                        ffmpeg=self._ffmpeg,
                    )
                )
                segments.append(segment)
                await self._progress(index + 1, len(scenes))

            list_file = work / "segments.txt"
            await asyncio.to_thread(list_file.write_text, concat_list(segments), "utf-8")
            video = work / "video.mp4"
            audio = work / "audio.wav"
            output = work / "output.mp4"
            await self._run(
                build_concat_cmd(list_file=list_file, output=video, ffmpeg=self._ffmpeg)
            )
            await self._run(build_audio_cmd(inputs=voices, output=audio, ffmpeg=self._ffmpeg))
            await self._run(
                build_final_cmd(
                    video=video,
                    audio=audio,
                    duration_s=total_s,
                    output=output,
                    ffmpeg=self._ffmpeg,
                )
            )
            data = await asyncio.to_thread(output.read_bytes)
        await self._storage.put(plan.output_key, data, "video/mp4")
        return RenderResult(output_key=plan.output_key, thumbnail_key=None, duration_s=total_s)
