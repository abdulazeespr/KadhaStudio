"""Render step (PRD section 9.2, 14). Runs only in the worker (RND-2)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kadha_studio.adapters.ffmpeg import FfmpegRenderer
from kadha_studio.adapters.ffmpeg.renderer import Progress
from kadha_studio.adapters.remotion import RemotionRenderer
from kadha_studio.config.settings import Settings
from kadha_studio.core.domain import AssetKind, StepName, StepState
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.idempotency import OutputRef
from kadha_studio.core.ports import Renderer, StorageProvider, WordTiming
from kadha_studio.core.render_plan import AudioPart, RenderAsset, RenderPlan, RenderScene
from kadha_studio.core.timing import scene_duration
from kadha_studio.core.voice import LineAudio, assemble_scene, audio_parts, checked_timings
from kadha_studio.db.models import Asset, RenderJob, Voiceover
from kadha_studio.db.projects import require_script
from kadha_studio.db.step_runner import check_can_run, run_project_step
from kadha_studio.db.voiceovers import scene_voice_lines

RendererFactory = Callable[[Settings, StorageProvider, Progress], Renderer]


def make_renderer(settings: Settings, storage: StorageProvider, progress: Progress) -> Renderer:
    """`RENDERER` picks Remotion (default) or the FFmpeg fallback (RND-8)."""
    max_seconds = float(settings.max_video_seconds)
    if settings.renderer == "ffmpeg":
        return FfmpegRenderer(storage, max_seconds=max_seconds, progress=progress)
    return RemotionRenderer(
        storage,
        bundle_dir=settings.remotion_bundle_dir,
        project_dir=settings.remotion_bundle_dir.parent,
        concurrency=settings.remotion_concurrency,
        max_seconds=max_seconds,
        progress=progress,
    )


@dataclass(frozen=True, slots=True)
class WorkerContainer:
    settings: Settings
    sessions: async_sessionmaker[AsyncSession]
    storage: StorageProvider
    renderer_factory: RendererFactory = make_renderer


async def build_plan(sessions: async_sessionmaker[AsyncSession], project_id: UUID) -> RenderPlan:
    """Scenes of the latest script with their newest voiceover and selected asset."""
    async with sessions() as session:
        script, scenes = await require_script(session, project_id)
        planned: list[RenderScene] = []
        for scene in scenes:
            voices = await scene_voice_lines(session, scene)
            if voices is None:
                raise KadhaError(
                    ErrorCode.INVALID_STATE, f"Scene {scene.position} has no voiceover"
                )
            texts = [line["text"] for line in scene.lines]
            lines = [(v.storage_key, _line_audio(v, texts)) for v in voices]
            voice = assemble_scene([line for _, line in lines])
            duration = scene_duration(voice.duration_s)
            asset = await session.scalar(
                select(Asset)
                .where(Asset.scene_id == scene.id, Asset.is_selected.is_(True))
                .order_by(Asset.created_at.desc())
                .limit(1)
            )
            planned.append(
                RenderScene(
                    position=scene.position,
                    duration_s=duration,
                    audio=[AudioPart(key=k, duration_s=d) for k, d in audio_parts(lines, duration)],
                    asset=_render_asset(asset),
                    on_screen_text=scene.on_screen_text,
                    words=voice.words,
                )
            )
        base = f"projects/{project_id}/renders/v{script.version}"
        return RenderPlan(
            project_id=str(project_id),
            script_version=script.version,
            scenes=planned,
            output_key=f"{base}.mp4",
            thumbnail_key=f"{base}.jpg",
        )


def _line_audio(voice: Voiceover, texts: list[str]) -> LineAudio:
    """Stored timings checked again (VOX-6): rows from before week 6 were never checked."""
    text = texts[voice.line_index] if voice.line_index < len(texts) else ""
    stored = [WordTiming.model_validate(t) for t in voice.word_timings]
    timings, _ = checked_timings(stored, text, voice.duration_s)
    return LineAudio(speaker=voice.speaker, duration_s=voice.duration_s, word_timings=timings)


def _render_asset(asset: Asset | None) -> RenderAsset | None:
    if asset is None or asset.storage_key is None:
        return None
    return RenderAsset(
        key=asset.storage_key,
        kind=AssetKind(asset.kind),
        width=asset.width,
        height=asset.height,
        duration_s=asset.duration_s,
    )


async def _finish(sessions: async_sessionmaker[AsyncSession], job_id: UUID, **values: Any) -> None:
    async with sessions() as session:
        job = await session.get(RenderJob, job_id)
        if job is None:
            return
        for name, value in values.items():
            setattr(job, name, value)
        await session.commit()


async def run_render(
    container: WorkerContainer, project_id: UUID, *, final_attempt: bool
) -> OutputRef:
    sessions = container.sessions
    await check_can_run(sessions, project_id, StepName.RENDER)
    plan = await build_plan(sessions, project_id)
    inputs = {
        "script_version": plan.script_version,
        "scenes": [
            (
                s.position,
                [(a.key, a.duration_s) for a in s.audio],
                s.asset.key if s.asset else None,
                s.duration_s,
            )
            for s in plan.scenes
        ],
    }

    async def handler() -> OutputRef:
        async with sessions() as session:
            job = RenderJob(
                project_id=project_id,
                script_version=plan.script_version,
                state=StepState.RUNNING.value,
                progress={"done": 0, "total": len(plan.scenes)},
                started_at=datetime.now(UTC),
            )
            session.add(job)
            await session.commit()
            job_id = job.id

        async def progress(done: int, total: int) -> None:
            await _finish(sessions, job_id, progress={"done": done, "total": total})

        renderer = container.renderer_factory(container.settings, container.storage, progress)
        try:
            result = await renderer.render(plan)
        except KadhaError as exc:
            tail = str(exc.details.get("stderr_tail", ""))
            await _finish(
                sessions,
                job_id,
                state=StepState.FAILED.value,
                error_code=exc.code.value,
                error_message=f"{exc.message}\n{tail}".strip(),  # RND-5: stderr tail kept
                finished_at=datetime.now(UTC),
            )
            raise
        await _finish(
            sessions,
            job_id,
            state=StepState.SUCCEEDED.value,
            output_key=result.output_key,
            thumbnail_key=result.thumbnail_key,
            duration_s=result.duration_s,
            finished_at=datetime.now(UTC),
        )
        return {"render_job_id": str(job_id), "output_key": result.output_key}

    return await run_project_step(
        sessions,
        project_id=project_id,
        step=StepName.RENDER,
        inputs=inputs,
        handler=handler,
        final_attempt=final_attempt,
    )
