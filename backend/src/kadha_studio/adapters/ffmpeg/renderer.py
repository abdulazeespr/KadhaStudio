"""`Renderer` port on FFmpeg (PRD section 14, RND-8). Runs only in the worker (RND-2).

The pipeline here is shared with `RemotionRenderer`, which only changes how a scene segment is
made: segments per scene (cached by input hash, RND-3), concat, audio, final encode,
thumbnail (RND-7) and upload.
"""

import asyncio
import tempfile
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path, PurePosixPath

from kadha_studio.adapters.ffmpeg.ass import AssScene, build_ass
from kadha_studio.adapters.ffmpeg.commands import (
    build_audio_cmd,
    build_concat_cmd,
    build_final_cmd,
    build_segment_cmd,
    build_thumbnail_cmd,
    concat_list,
)
from kadha_studio.adapters.ffmpeg.runner import DEFAULT_TIMEOUT_S, run_process
from kadha_studio.core.captions import CaptionCue, build_caption_cues
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.hashing import input_hash
from kadha_studio.core.ports import StorageProvider
from kadha_studio.core.render_plan import RenderPlan, RenderResult, RenderScene

Progress = Callable[[int, int], Awaitable[None]]
ProcessRunner = Callable[[Sequence[str], float, Path | None], Awaitable[None]]

# backend/assets/fonts in the repository, /app/assets/fonts in the worker image.
DEFAULT_FONTS_DIR = Path(__file__).resolve().parents[4] / "assets" / "fonts"
FFMPEG_SEGMENT_VERSION = "ffmpeg-segment-1"  # bump when build_segment_cmd output changes


async def no_progress(done: int, total: int) -> None:
    return None


async def run_with_timeout(args: Sequence[str], timeout_s: float, cwd: Path | None) -> None:
    await run_process(args, timeout_s=timeout_s, cwd=cwd)


class FfmpegRenderer:
    def __init__(
        self,
        storage: StorageProvider,
        *,
        ffmpeg: str = "ffmpeg",
        max_seconds: float = 90.0,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        progress: Progress = no_progress,
        fonts_dir: Path = DEFAULT_FONTS_DIR,
        run: ProcessRunner = run_with_timeout,
    ) -> None:
        self._storage = storage
        self._ffmpeg = ffmpeg
        self._max_seconds = max_seconds
        self._timeout_s = timeout_s
        self._progress = progress
        self._fonts_dir = fonts_dir
        self._run_process = run

    async def _run(self, args: Sequence[str], cwd: Path | None = None) -> None:
        await self._run_process(args, self._timeout_s, cwd)

    async def _fetch(self, key: str, target: Path) -> Path:
        path = target.with_suffix(PurePosixPath(key).suffix)
        data = await self._storage.get(key)
        await asyncio.to_thread(path.write_bytes, data)
        return path

    # The two hooks a subclass changes -------------------------------------------------

    def segment_inputs(self, scene: RenderScene, index: int, cues: list[CaptionCue]) -> object:
        """Everything a segment depends on; its hash is the segment's cache key (RND-3)."""
        return {
            "renderer": FFMPEG_SEGMENT_VERSION,
            "asset": scene.asset.model_dump() if scene.asset else None,
            "duration_s": scene.duration_s,
        }

    async def render_segment(
        self, scene: RenderScene, index: int, cues: list[CaptionCue], work: Path, output: Path
    ) -> None:
        source = (
            await self._fetch(scene.asset.key, work / f"asset_{index}") if scene.asset else None
        )
        await self._run(
            build_segment_cmd(
                source=source,
                kind=scene.asset.kind if scene.asset else None,
                duration_s=scene.duration_s,
                output=output,
                ffmpeg=self._ffmpeg,
            )
        )

    burns_captions = True  # the FFmpeg fallback burns static ASS captions (RND-8)

    # The shared pipeline -------------------------------------------------------------

    async def _segment(
        self, plan: RenderPlan, scene: RenderScene, index: int, cues: list[CaptionCue], work: Path
    ) -> Path:
        key = input_hash(self.segment_inputs(scene, index, cues))
        cached = f"projects/{plan.project_id}/segments/{key}.mp4"
        output = work / f"segment_{index}.mp4"
        if await self._storage.exists(cached):
            await asyncio.to_thread(output.write_bytes, await self._storage.get(cached))
            return output
        await self.render_segment(scene, index, cues, work, output)
        await self._storage.put(cached, await asyncio.to_thread(output.read_bytes), "video/mp4")
        return output

    async def _captions(
        self, scenes: Sequence[RenderScene], cues: Sequence[list[CaptionCue]], work: Path
    ) -> Path | None:
        if not self.burns_captions:
            return None
        starts = [sum(s.duration_s for s in scenes[:i]) for i in range(len(scenes))]
        ass = build_ass(
            [
                AssScene(
                    start_s=start,
                    duration_s=scene.duration_s,
                    cues=scene_cues,
                    on_screen_text=scene.on_screen_text,
                )
                for start, scene, scene_cues in zip(starts, scenes, cues, strict=True)
            ]
        )
        path = work / "captions.ass"
        await asyncio.to_thread(path.write_text, ass, "utf-8")
        return path

    async def render(self, plan: RenderPlan) -> RenderResult:
        total_s = plan.total_duration_s
        if total_s > self._max_seconds:
            raise KadhaError(
                ErrorCode.VALIDATION_ERROR,
                f"Video would be {total_s:.1f} s; the maximum is {self._max_seconds:.0f} s",
            )
        scenes = sorted(plan.scenes, key=lambda s: s.position)
        cues = [build_caption_cues(s.words, plan.speaker_colors) for s in scenes]
        with tempfile.TemporaryDirectory(prefix="kadha-render-") as tmp:
            work = Path(tmp)
            segments: list[Path] = []
            voices: list[tuple[Path, float]] = []
            for index, scene in enumerate(scenes):
                for part_index, part in enumerate(scene.audio):
                    target = work / f"voice_{index}_{part_index}"
                    voices.append((await self._fetch(part.key, target), part.duration_s))
                segments.append(await self._segment(plan, scene, index, cues[index], work))
                await self._progress(index + 1, len(scenes))

            list_file = work / "segments.txt"
            await asyncio.to_thread(list_file.write_text, concat_list(segments), "utf-8")
            video, audio = work / "video.mp4", work / "audio.wav"
            output, thumbnail = work / "output.mp4", work / "thumbnail.jpg"
            await self._run(
                build_concat_cmd(list_file=list_file, output=video, ffmpeg=self._ffmpeg)
            )
            await self._run(build_audio_cmd(inputs=voices, output=audio, ffmpeg=self._ffmpeg))
            captions = await self._captions(scenes, cues, work)
            await self._run(
                build_final_cmd(
                    video=video,
                    audio=audio,
                    duration_s=total_s,
                    output=output,
                    captions=captions,
                    fonts_dir=self._fonts_dir if captions else None,
                    ffmpeg=self._ffmpeg,
                )
            )
            await self._run(
                build_thumbnail_cmd(video=output, output=thumbnail, ffmpeg=self._ffmpeg)
            )
            data = await asyncio.to_thread(output.read_bytes)
            thumb = await asyncio.to_thread(thumbnail.read_bytes)
        await self._storage.put(plan.output_key, data, "video/mp4")
        await self._storage.put(plan.thumbnail_key, thumb, "image/jpeg")
        return RenderResult(
            output_key=plan.output_key, thumbnail_key=plan.thumbnail_key, duration_s=total_s
        )
