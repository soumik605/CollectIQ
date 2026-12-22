import httpx2 as httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app
from tests.helpers import build_client


def test_liveness_reports_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "backend"}


def test_readiness_is_ready_when_database_and_runner_are_up(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "up"
    assert body["checks"]["runner"]["status"] == "up"


def test_readiness_stays_ready_when_runner_is_down(
    app: FastAPI, test_settings: Settings, migrated_database: str
) -> None:
    def runner_is_down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with build_client(app, test_settings, runner_is_down) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["runner"] == {"status": "down", "message": "Runner is not reachable."}


def test_readiness_reports_runner_error_status(
    app: FastAPI, test_settings: Settings, migrated_database: str
) -> None:
    with build_client(app, test_settings, lambda _request: httpx.Response(500)) as client:
        response = client.get("/api/v1/health/ready")

    runner = response.json()["checks"]["runner"]
    assert runner == {"status": "down", "message": "Runner responded with HTTP 500."}


def test_readiness_is_not_ready_when_database_is_down(test_settings: Settings) -> None:
    unreachable = test_settings.model_copy(
        update={"database_url": SecretStr("postgresql+asyncpg://nobody@127.0.0.1:1/nothing")}
    )
    app = create_app(unreachable)

    with build_client(app, unreachable, lambda _request: httpx.Response(200)) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == {
        "status": "down",
        "message": "Database is not reachable.",
    }


def test_request_id_is_forwarded_to_the_runner(
    app: FastAPI, test_settings: Settings, migrated_database: str
) -> None:
    seen_request_ids: list[str | None] = []

    def runner(request: httpx.Request) -> httpx.Response:
        seen_request_ids.append(request.headers.get("X-Request-ID"))
        return httpx.Response(200)

    with build_client(app, test_settings, runner) as client:
        response = client.get("/api/v1/health/ready", headers={"X-Request-ID": "trace-42"})

    assert response.headers["X-Request-ID"] == "trace-42"
    assert seen_request_ids == ["trace-42"]
