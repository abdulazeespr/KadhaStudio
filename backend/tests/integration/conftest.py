"""Integration fixtures: real Postgres (root conftest) and MinIO via Testcontainers.

Skipped without Docker.
"""

from collections.abc import Iterator

import pytest

from tests.conftest import docker_available

if not docker_available():
    pytest.skip("Docker is not available", allow_module_level=True)

from testcontainers.community.minio import MinioContainer

pytestmark = pytest.mark.integration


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
