"""Pure builders for the Remotion renderer (PRD 14, spec W6 4.5). They run nothing."""

import hashlib
from pathlib import Path, PurePosixPath

COMPOSITION = "KadhaScene"


def build_remotion_cmd(
    *, cli: str, serve_dir: Path, props_file: Path, output: Path, concurrency: int
) -> list[str]:
    """One silent H.264 segment of `KadhaScene` from the prebuilt bundle in `serve_dir`."""
    return [
        cli,
        "render",
        str(serve_dir),
        COMPOSITION,
        str(output),
        f"--props={props_file}",
        "--codec=h264",
        "--crf=18",
        "--pixel-format=yuv420p",
        "--muted",
        f"--concurrency={concurrency}",
        "--log=error",
    ]


def media_file_name(storage_key: str) -> str:
    """Public-folder name of a scene asset. Taken from the storage key, not the scene index,
    so a moved scene keeps the same props and its cached segment."""
    digest = hashlib.sha256(storage_key.encode("utf-8")).hexdigest()[:16]
    return f"media-{digest}{PurePosixPath(storage_key).suffix}"


def bundle_hash(bundle_dir: Path) -> str:
    """SHA-256 of the bundle's HTML and JS files: the renderer version in the segment hash."""
    digest = hashlib.sha256()
    for path in sorted(bundle_dir.rglob("*")):
        if path.suffix in {".html", ".js"} and "public" not in path.relative_to(bundle_dir).parts:
            digest.update(path.relative_to(bundle_dir).as_posix().encode("utf-8"))
            digest.update(path.read_bytes())
    return digest.hexdigest()
