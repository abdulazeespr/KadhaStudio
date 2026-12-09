"""S3Storage against MinIO passes the shared storage contract; /health is 200 on real services."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from kadha_studio.adapters.s3_storage import S3Storage
from kadha_studio.api.main import create_app
from kadha_studio.config.settings import Settings
from kadha_studio.core.ports import StorageProvider
from tests.contract.test_storage_contract import StorageContract


class TestS3Storage(StorageContract):
    @pytest.fixture
    def storage(self, minio: dict[str, str]) -> StorageProvider:
        return S3Storage(
            endpoint_url=minio["endpoint_url"],
            bucket=minio["bucket"],
            access_key_id=minio["access_key"],
            secret_access_key=minio["secret_key"],
            region="us-east-1",
        )


def test_health_ok_with_real_postgres_and_minio(postgres_url: str, minio: dict[str, str]) -> None:
    settings = Settings(
        _env_file=None,
        database_url=postgres_url,
        s3_endpoint_url=minio["endpoint_url"],
        s3_bucket=minio["bucket"],
        s3_access_key_id=SecretStr(minio["access_key"]),
        s3_secret_access_key=SecretStr(minio["secret_key"]),
        s3_region="us-east-1",
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 200, response.text
    assert response.json()["checks"] == {"database": "ok", "storage": "ok"}


def test_health_503_when_bucket_unreachable(postgres_url: str) -> None:
    settings = Settings(
        _env_file=None,
        database_url=postgres_url,
        s3_endpoint_url="http://127.0.0.1:1",  # nothing listens here
        s3_access_key_id=SecretStr("x"),
        s3_secret_access_key=SecretStr("y"),
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "storage": "error"}


async def test_ensure_bucket_creates_once(minio: dict[str, str]) -> None:
    storage = S3Storage(
        endpoint_url=minio["endpoint_url"],
        bucket="kadha-ensure",
        access_key_id=minio["access_key"],
        secret_access_key=minio["secret_key"],
        region="us-east-1",
    )
    assert await storage.ensure_bucket() is True
    assert await storage.ensure_bucket() is False
