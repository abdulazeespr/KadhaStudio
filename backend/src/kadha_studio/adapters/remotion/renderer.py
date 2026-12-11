"""`Renderer` port on Remotion (ADR 0004, spec W6 4.5). Runs only in the worker (RND-2).

Remotion renders each scene into a silent segment; the FFmpeg pipeline it inherits joins
the segments, builds the audio, encodes, and makes the thumbnail.
"""

import asyncio
import shutil
from pathlib import Path

from kadha_studio.adapters.ffmpeg.renderer import (
    FfmpegRenderer,
    ProcessRunner,
    Progress,
    no_progress,
    run_with_timeout,
)
from kadha_studio.adapters.ffmpeg.runner import DEFAULT_TIMEOUT_S
from kadha_studio.adapters.remotion.commands import (
    build_remotion_cmd,
    bundle_hash,
    media_file_name,
)
from kadha_studio.core.captions import CaptionCue
from kadha_studio.core.ports import StorageProvider
from kadha_studio.core.render_plan import RenderScene
from kadha_studio.core.scene_props import PropsAsset, SceneProps, build_scene_props, props_json


class RemotionRenderer(FfmpegRenderer):
    burns_captions = False  # captions are drawn into the frames

    def __init__(
        self,
        storage: StorageProvider,
        *,
        bundle_dir: Path,
        project_dir: Path,
        concurrency: int = 2,
        ffmpeg: str = "ffmpeg",
        max_seconds: float = 90.0,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        progress: Progress = no_progress,
        run: ProcessRunner = run_with_timeout,
    ) -> None:
        super().__init__(
            storage,
            ffmpeg=ffmpeg,
            max_seconds=max_seconds,
            timeout_s=timeout_s,
            progress=progress,
            run=run,
        )
        self._bundle_dir = bundle_dir
        self._project_dir = project_dir
        self._cli = str(project_dir / "node_modules" / ".bin" / "remotion")
        self._concurrency = concurrency
        self._bundle_hash: str | None = None

    def _version(self) -> str:
        if self._bundle_hash is None:
            self._bundle_hash = bundle_hash(self._bundle_dir)
        return self._bundle_hash

    def props(self, scene: RenderScene, index: int, cues: list[CaptionCue]) -> SceneProps:
        asset = scene.asset
        return build_scene_props(
            index=index,
            duration_s=scene.duration_s,
            cues=cues,
            on_screen_text=scene.on_screen_text,
            asset=PropsAsset(
                file=media_file_name(asset.key),
                kind=asset.kind,
                width=asset.width,
                height=asset.height,
                duration_s=asset.duration_s,
            )
            if asset
            else None,
        )

    def segment_inputs(self, scene: RenderScene, index: int, cues: list[CaptionCue]) -> object:
        return {
            "renderer": self._version(),
            "props": self.props(scene, index, cues).model_dump(mode="json"),
            "asset_key": scene.asset.key if scene.asset else None,
        }

    def _serve_dir(self, work: Path) -> Path:
        """A copy of the bundle with this job's media in `public` (RND-9, ADR 0007).

        A prebuilt bundle is served as it is (`--public-dir` applies only when bundling), and
        Remotion's file server refuses symlinks, so each job copies the bundle (about 20 MB
        without source maps) and adds its media. The prebuilt bundle is never changed.
        """
        serve = work / "serve"
        if not serve.exists():
            shutil.copytree(self._bundle_dir, serve, ignore=shutil.ignore_patterns("*.map"))
            (serve / "public").mkdir(exist_ok=True)
        return serve

    async def render_segment(
        self, scene: RenderScene, index: int, cues: list[CaptionCue], work: Path, output: Path
    ) -> None:
        serve = await asyncio.to_thread(self._serve_dir, work)
        if scene.asset is not None:
            media = serve / "public" / media_file_name(scene.asset.key)
            if not media.exists():
                data = await self._storage.get(scene.asset.key)
                await asyncio.to_thread(media.write_bytes, data)
        props_file = work / f"props_{index}.json"
        await asyncio.to_thread(
            props_file.write_text, props_json(self.props(scene, index, cues)), "utf-8"
        )
        await self._run(
            build_remotion_cmd(
                cli=self._cli,
                serve_dir=serve,
                props_file=props_file,
                output=output,
                concurrency=self._concurrency,
            ),
            cwd=self._project_dir,
        )
