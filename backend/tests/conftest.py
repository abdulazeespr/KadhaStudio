import os
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest

# Tests never read a developer's .env or real keys (SC-5).
for _name in [
    k
    for k in os.environ
    if k.startswith(("GEMINI_", "TAVILY_", "ELEVENLABS_", "PEXELS_", "S3_", "DATABASE_URL"))
]:
    del os.environ[_name]
os.environ["APP_ENV"] = "test"
os.environ["PROVIDER_MODE"] = "fake"

BACKEND = Path(__file__).resolve().parents[1]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--live", action="store_true", help="run tests that call real providers")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="needs --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@cache
def docker_available() -> bool:
    try:
        import docker

        docker.from_env().ping()
    except Exception:
        return False
    return True


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """A throwaway Postgres (Testcontainers). Skips the test when Docker is missing."""
    if not docker_available():
        pytest.skip("Docker is not available")
    from testcontainers.community.postgres import PostgresContainer

    with PostgresContainer("postgres:17-alpine", driver="asyncpg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session")
def migrated_url(postgres_url: str) -> str:
    """`postgres_url` with every migration applied."""
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["database_url"] = postgres_url
    command.upgrade(config, "head")
    return postgres_url
