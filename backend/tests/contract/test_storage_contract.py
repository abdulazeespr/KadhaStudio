"""Shared StorageProvider contract. Runs against FakeStorage here and S3Storage (MinIO) in
tests/integration/test_s3_storage.py, which imports `StorageContract`."""

from pathlib import Path

import pytest

from kadha_studio.adapters.fakes import FakeStorage
from kadha_studio.core.errors import ErrorCode, KadhaError
from kadha_studio.core.ports import StorageProvider


class StorageContract:
    @pytest.fixture
    def storage(self) -> StorageProvider:
        raise NotImplementedError

    async def test_put_get_roundtrip(self, storage: StorageProvider) -> None:
        await storage.put("projects/p1/audio/0.wav", b"RIFF-data", "audio/wav")
        assert await storage.get("projects/p1/audio/0.wav") == b"RIFF-data"

    async def test_put_overwrites(self, storage: StorageProvider) -> None:
        await storage.put("k/over.txt", b"one", "text/plain")
        await storage.put("k/over.txt", b"two", "text/plain")
        assert await storage.get("k/over.txt") == b"two"

    async def test_exists(self, storage: StorageProvider) -> None:
        assert not await storage.exists("k/missing.bin")
        await storage.put("k/present.bin", b"x", "application/octet-stream")
        assert await storage.exists("k/present.bin")

    async def test_get_missing_raises_not_found(self, storage: StorageProvider) -> None:
        with pytest.raises(KadhaError) as err:
            await storage.get("k/nope.bin")
        assert err.value.code is ErrorCode.NOT_FOUND

    async def test_delete_is_idempotent(self, storage: StorageProvider) -> None:
        await storage.put("k/del.bin", b"x", "application/octet-stream")
        await storage.delete("k/del.bin")
        await storage.delete("k/del.bin")
        assert not await storage.exists("k/del.bin")

    async def test_signed_url_names_the_key(self, storage: StorageProvider) -> None:
        await storage.put("k/video.mp4", b"x", "video/mp4")
        assert "k/video.mp4" in await storage.signed_url("k/video.mp4", expires_s=60)

    @pytest.mark.parametrize("bad", ["", "/abs", "a/../b", "..", "a\\b"])
    async def test_rejects_unsafe_keys(self, storage: StorageProvider, bad: str) -> None:
        with pytest.raises(KadhaError) as err:
            await storage.put(bad, b"x", "text/plain")
        assert err.value.code is ErrorCode.VALIDATION_ERROR


class TestFakeStorage(StorageContract):
    @pytest.fixture
    def storage(self, tmp_path: Path) -> StorageProvider:
        return FakeStorage(tmp_path)
