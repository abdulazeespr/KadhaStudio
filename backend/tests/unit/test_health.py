"""OPS-4 and W1-AC2: /health reports database and storage; errors use the PRD envelope."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kadha_studio.api.health import HealthChecks
from kadha_studio.api.main import create_app
from kadha_studio.config.settings import Settings
from kadha_studio.core.errors import ErrorCode, KadhaError


async def ok() -> None:
    return None


async def down() -> None:
    raise ConnectionRefusedError("password=hunter2 at db:5432")


def make_client(database=ok, storage=ok) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    app = create_app(
        Settings(_env_file=None), health_checks=HealthChecks(database=database, storage=storage)
    )
    with TestClient(app) as client:
        yield client


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield from make_client()


@pytest.mark.parametrize("path", ["/health", "/api/v1/health"])
def test_healthy(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok", "storage": "ok"}}


@pytest.mark.parametrize(
    ("database", "storage", "expected"),
    [
        (down, ok, {"database": "error", "storage": "ok"}),
        (ok, down, {"database": "ok", "storage": "error"}),
        (down, down, {"database": "error", "storage": "error"}),
    ],
)
def test_unhealthy_returns_503(database, storage, expected) -> None:  # type: ignore[no-untyped-def]
    for client in make_client(database, storage):
        response = client.get("/health")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "checks": expected}
        assert "hunter2" not in response.text  # NFR-4: no details leak


def test_unconfigured_database_is_unhealthy() -> None:
    # The default database check fails when DATABASE_URL is unset.
    app = create_app(Settings(_env_file=None))
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "error"
    assert response.json()["checks"]["storage"] == "ok"  # local FakeStorage


def _app_with_failing_route(code: ErrorCode) -> FastAPI:
    app = create_app(Settings(_env_file=None), health_checks=HealthChecks(ok, ok))

    @app.get("/boom")
    async def boom() -> None:
        raise KadhaError(code, "nope", details={"limit": 1})

    return app


@pytest.mark.parametrize(
    ("code", "status"),
    [
        (ErrorCode.QUOTA_EXCEEDED, 429),
        (ErrorCode.VALIDATION_ERROR, 422),
        (ErrorCode.INVALID_STATE, 409),
        (ErrorCode.NOT_FOUND, 404),
        (ErrorCode.PROVIDER_UNAVAILABLE, 502),
    ],
)
def test_error_envelope(code: ErrorCode, status: int) -> None:
    with TestClient(_app_with_failing_route(code)) as client:
        response = client.get("/boom")
    assert response.status_code == status
    assert response.json() == {
        "error": {"code": code.value, "message": "nope", "details": {"limit": 1}}
    }


def test_request_validation_uses_envelope() -> None:
    app = create_app(Settings(_env_file=None), health_checks=HealthChecks(ok, ok))

    @app.get("/items/{n}")
    async def item(n: int) -> dict[str, int]:
        return {"n": n}

    with TestClient(app) as client:
        response = client.get("/items/abc")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_openapi_exposes_versioned_health_only(client: TestClient) -> None:
    paths = client.get("/api/v1/openapi.json").json()["paths"]
    assert "/api/v1/health" in paths
    assert "/health" not in paths


def test_inngest_endpoint_is_served(client: TestClient) -> None:
    assert client.get("/api/inngest").status_code == 200
