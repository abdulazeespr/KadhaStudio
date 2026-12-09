"""Storage in a local directory. Used when S3_ENDPOINT_URL is unset (ADR 0001)."""

import asyncio
from pathlib import Path, PurePosixPath

from kadha_studio.core.errors import ErrorCode, KadhaError


def validate_key(key: str) -> str:
    path = PurePosixPath(key)
    if not key or key.startswith("/") or "\\" in key or ".." in path.parts:
        raise KadhaError(ErrorCode.VALIDATION_ERROR, f"Invalid storage key: {key!r}")
    return key


class FakeStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _path(self, key: str) -> Path:
        return self._root / validate_key(key)

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(_write)

    async def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError as exc:
            raise KadhaError(ErrorCode.NOT_FOUND, f"No object at key {key!r}") from exc

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._path(key).is_file)

    async def signed_url(self, key: str, expires_s: int = 3600) -> str:
        return self._path(key).as_uri()

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)
