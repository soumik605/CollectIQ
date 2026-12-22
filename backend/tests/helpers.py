"""Helpers shared by API tests."""

from collections.abc import Callable

import httpx2 as httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_runner_client
from app.clients.runner import create_runner_client
from app.core.config import Settings

RunnerHandler = Callable[[httpx.Request], httpx.Response]


def fake_runner(handler: RunnerHandler, settings: Settings) -> httpx.AsyncClient:
    return create_runner_client(settings, transport=httpx.MockTransport(handler))


def runner_is_up(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"status": "ok", "service": "runner"})


def build_client(app: FastAPI, settings: Settings, runner: RunnerHandler) -> TestClient:
    """A test client whose calls to the runner are answered by `runner` instead of the network."""
    runner_client = fake_runner(runner, settings)
    app.dependency_overrides[get_runner_client] = lambda: runner_client
    return TestClient(app)
