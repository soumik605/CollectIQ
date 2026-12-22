"""Importing collections through the API, by file upload and by pasted text."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import undefer

from app.core.config import Settings
from app.main import create_app
from app.models.collection import Collection
from tests.fixtures import collection_path, load_collection
from tests.helpers import build_client, runner_is_up

FILE_URL = "/api/v1/collections/import/file"
TEXT_URL = "/api/v1/collections/import/text"


def upload(client: TestClient, filename: str, content: bytes) -> Response:
    return client.post(FILE_URL, files={"file": (filename, content, "application/json")})


def upload_fixture(client: TestClient, name: str) -> Response:
    return upload(client, f"{name}.json", collection_path(name).read_bytes())


def paste(client: TestClient, text: str) -> Response:
    return client.post(TEXT_URL, json={"content": text})


async def count_collections(session_factory: async_sessionmaker[AsyncSession]) -> int:
    async with session_factory() as session:
        return await session.scalar(select(func.count()).select_from(Collection)) or 0


async def load_stored(
    session_factory: async_sessionmaker[AsyncSession], collection_id: str
) -> Collection:
    async with session_factory() as session:
        collection = await session.get(
            Collection, uuid.UUID(collection_id), options=[undefer(Collection.original_json)]
        )
    assert collection is not None
    return collection


async def test_file_upload_imports_and_stores_the_original_collection(
    client: TestClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    response = upload(client, "../Customer API.json", collection_path("valid_v2_1").read_bytes())

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Customer API"
    assert body["description"] == "Manage customers and their addresses."
    assert body["postman_id"] == "5f8c2a1e-3b7d-4c9e-a1f2-0d6e8b4c7a93"
    assert body["source"] == "file"
    assert body["source_filename"] == "Customer API.json"
    assert (body["request_count"], body["folder_count"]) == (5, 2)
    assert body["warnings"] == []

    stored = await load_stored(session_factory, body["id"])
    assert stored.original_json == load_collection("valid_v2_1")
    assert stored.source_filename == "Customer API.json"


async def test_pasted_text_imports_the_same_way(
    client: TestClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    response = paste(client, collection_path("valid_v2_1").read_text(encoding="utf-8"))

    assert response.status_code == 201
    body = response.json()
    assert body["source"] == "paste"
    assert body["source_filename"] is None
    assert body["request_count"] == 5
    stored = await load_stored(session_factory, body["id"])
    assert stored.original_json == load_collection("valid_v2_1")


@pytest.mark.parametrize(
    ("fixture", "warning"),
    [("empty_v2_1", "empty"), ("folders_only_v2_1", "no requests")],
)
def test_collection_without_requests_imports_with_a_warning(
    client: TestClient, fixture: str, warning: str
) -> None:
    response = upload_fixture(client, fixture)

    assert response.status_code == 201
    assert response.json()["request_count"] == 0
    [message] = response.json()["warnings"]
    assert warning in message


def test_malformed_json_reports_line_and_column(client: TestClient) -> None:
    response = paste(client, '{\n  "info": {\n    "name": "x",\n  }\n}')

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_json"
    assert error["details"][0]["location"] == "line 3, column 16"


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [("v2_0", "v2.0"), ("v1", "v1"), ("openapi", "OpenAPI"), ("environment", "environment")],
)
def test_unsupported_formats_are_rejected_with_guidance(
    client: TestClient, fixture: str, expected: str
) -> None:
    response = upload_fixture(client, fixture)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "unsupported_format"
    assert expected in error["message"]


def test_schema_errors_list_their_locations(client: TestClient) -> None:
    document = load_collection("valid_v2_1")
    document["item"][1]["request"]["method"] = 5

    response = paste(client, json.dumps(document))

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "invalid_collection"
    assert error["details"] == [
        {"location": "item[1].request.method", "message": "must be a string"}
    ]


@pytest.mark.parametrize("filename", ["collection.yaml", "collection"])
def test_non_json_files_are_rejected(client: TestClient, filename: str) -> None:
    response = upload(client, filename, collection_path("valid_v2_1").read_bytes())

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_file"


def test_missing_file_field_is_a_validation_error(client: TestClient) -> None:
    response = client.post(FILE_URL, data={"other": "x"})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


async def test_rejected_imports_write_nothing(
    client: TestClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    before = await count_collections(session_factory)

    responses = [
        paste(client, "{ not json"),
        upload_fixture(client, "openapi"),
        paste(client, json.dumps({"info": {"name": "x", "schema": "v2.1.0"}, "item": "oops"})),
        upload(client, "notes.txt", b"hello"),
    ]

    assert all(response.status_code == 422 for response in responses)
    assert await count_collections(session_factory) == before


@pytest.fixture
def small_limit_client(test_settings: Settings, migrated_database: str) -> Iterator[TestClient]:
    app = create_app(test_settings.model_copy(update={"max_upload_size_mb": 1}))
    with build_client(app, test_settings, runner_is_up) as client:
        yield client


def oversized_collection(size_bytes: int) -> str:
    document: dict[str, Any] = load_collection("empty_v2_1")
    document["info"]["description"] = "x" * size_bytes
    return json.dumps(document)


def test_file_over_the_limit_is_rejected(small_limit_client: TestClient) -> None:
    content = oversized_collection(1024 * 1024 + 1).encode()

    response = upload(small_limit_client, "big.json", content)

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "content_too_large"
    assert "1 MB" in response.json()["error"]["message"]


def test_pasted_text_over_the_limit_is_rejected(small_limit_client: TestClient) -> None:
    response = paste(small_limit_client, oversized_collection(1024 * 1024 + 1))

    assert response.status_code == 413


def test_request_declaring_a_huge_body_is_refused_before_reading(
    small_limit_client: TestClient,
) -> None:
    response = small_limit_client.post(
        TEXT_URL, content=b"{}", headers={"Content-Length": str(50 * 1024 * 1024)}
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "content_too_large"


def test_streamed_body_over_the_limit_is_refused(small_limit_client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        # A generator body is sent chunked, without a Content-Length header.
        for _ in range(3):
            yield b" " * (1024 * 1024)

    response = small_limit_client.post(
        TEXT_URL, content=chunks(), headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "content_too_large"


def test_collection_content_is_never_logged(
    caplog: pytest.LogCaptureFixture, client: TestClient
) -> None:
    document = load_collection("valid_v2_1")
    document["variable"].append({"key": "apiKey", "value": "live-key-do-not-log"})

    response = paste(client, json.dumps(document))

    assert response.status_code == 201
    logs = caplog.text
    assert "collection_imported" in logs
    assert "live-key-do-not-log" not in logs
