"""Every error, whatever its cause, uses the same response shape."""

from typing import NoReturn

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.errors import NotFoundError


class Payload(BaseModel):
    name: str
    count: int


def add_test_routes(app: FastAPI) -> None:
    @app.post("/test/validate")
    async def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/test/not-found", response_model=None)
    async def not_found() -> NoReturn:
        raise NotFoundError("Collection 42 does not exist.")

    @app.get("/test/crash", response_model=None)
    async def crash() -> NoReturn:
        raise RuntimeError("database password is hunter2")


def test_unknown_route_returns_standard_error(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "req-1"})

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "not_found", "message": "Not Found", "request_id": "req-1"}
    }


def test_validation_error_lists_problems_without_echoing_input(
    app: FastAPI, client: TestClient
) -> None:
    add_test_routes(app)

    response = client.post("/test/validate", json={"name": "secret-token-value", "count": "x"})

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"] == [
        {
            "location": ["body", "count"],
            "message": "Input should be a valid integer, unable to parse string as an integer",
            "type": "int_parsing",
        }
    ]
    assert "secret-token-value" not in response.text


def test_app_error_uses_its_own_status_and_code(app: FastAPI, client: TestClient) -> None:
    add_test_routes(app)

    response = client.get("/test/not-found")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["message"] == "Collection 42 does not exist."


def test_unexpected_error_returns_generic_500_with_request_id(
    app: FastAPI, client: TestClient
) -> None:
    add_test_routes(app)

    response = client.get("/test/crash")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert error["message"] == "An unexpected error occurred."
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert "hunter2" not in response.text


def test_cors_allows_only_configured_origins(client: TestClient) -> None:
    allowed = client.get("/api/v1/health/live", headers={"Origin": "http://localhost:4200"})
    blocked = client.get("/api/v1/health/live", headers={"Origin": "http://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:4200"
    assert "access-control-allow-origin" not in blocked.headers
