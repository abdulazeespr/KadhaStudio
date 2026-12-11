"""Runs a render process (FFmpeg or the Remotion CLI) with a timeout (RND-5, RND-6)."""

import asyncio
import subprocess
from collections.abc import Sequence
from pathlib import Path

from kadha_studio.core.errors import ErrorCode, KadhaError

STDERR_TAIL_BYTES = 4096
DEFAULT_TIMEOUT_S = 600.0


def _tail(stderr: bytes) -> str:
    return stderr[-STDERR_TAIL_BYTES:].decode("utf-8", errors="replace")


async def run_process(
    args: Sequence[str], *, timeout_s: float = DEFAULT_TIMEOUT_S, cwd: Path | None = None
) -> None:
    """Run `args`; raise `RENDER_FAILED` with the stderr tail on a non-zero exit or timeout."""
    name = Path(args[0]).name
    try:
        process = await asyncio.create_subprocess_exec(
            *args, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=cwd
        )
    except FileNotFoundError as exc:
        raise KadhaError(ErrorCode.RENDER_FAILED, f"{args[0]} is not installed") from exc
    try:
        _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_s)
    except TimeoutError as exc:
        process.kill()
        await process.wait()
        raise KadhaError(
            ErrorCode.RENDER_FAILED,
            f"{name} timed out after {timeout_s:.0f} s",
            details={"stderr_tail": ""},
        ) from exc
    if process.returncode != 0:
        raise KadhaError(
            ErrorCode.RENDER_FAILED,
            f"{name} exited with code {process.returncode}",
            details={"stderr_tail": _tail(stderr)},
        )


run_ffmpeg = run_process
