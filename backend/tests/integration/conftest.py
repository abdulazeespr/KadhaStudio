"""Integration fixtures: real Postgres and MinIO via Testcontainers. Skipped without Docker."""

from collections.abc import Iterator

import pytest

docker = pytest.importorskip("docker")


def _docker_available() -> bool:
    try:
        docker.from_env().ping()
    except Exception:
        return False
    return True


if not _docker_available():
    pytest.skip("Docker is not available", allow_module_level=True)

from testcontainers.community.minio import MinioContainer  # noqa: E402
from testcontainers.community.postgres import PostgresContainer  # noqa: E402

pytestmark = pytest.mark.integration


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    with PostgresContainer("postgres:17-alpine", driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def minio() -> Iterator[dict[str, str]]:
    with MinioContainer("cgr.dev/chainguard/minio:latest") as container:
        config = container.get_config()
        client = container.get_client()
        client.make_bucket("kadha-test")
        yield {
            "endpoint_url": f"http://{config['endpoint']}",
            "access_key": config["access_key"],
            "secret_key": config["secret_key"],
            "bucket": "kadha-test",
        }
