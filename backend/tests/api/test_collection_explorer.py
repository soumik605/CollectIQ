"""Browsing imported collections: the list, one collection, its tree and its requests."""

import uuid
from typing import Any

from fastapi.testclient import TestClient

from tests.fixtures import collection_path

BASE_URL = "/api/v1/collections"


def import_fixture(client: TestClient, name: str) -> dict[str, Any]:
    response = client.post(
        f"{BASE_URL}/import/file",
        files={"file": (f"{name}.json", collection_path(name).read_bytes(), "application/json")},
    )
    assert response.status_code == 201
    body: dict[str, Any] = response.json()
    return body


def outline(items: list[dict[str, Any]]) -> list[str]:
    """Render the flat item list as an indented outline, in collection order."""
    children: dict[str | None, list[dict[str, Any]]] = {}
    for item in items:
        children.setdefault(item["parent_id"], []).append(item)
    lines: list[str] = []
    stack = [(item, 0) for item in sorted(children.get(None, []), key=lambda i: -i["position"])]
    while stack:
        item, depth = stack.pop()
        badge = item["method"] or "folder"
        lines.append(f"{'  ' * depth}{badge} {item['name']}")
        for child in sorted(children.get(item["id"], []), key=lambda i: -i["position"]):
            stack.append((child, depth + 1))
    return lines


def test_collections_are_listed_newest_first_with_counts(client: TestClient) -> None:
    older = import_fixture(client, "valid_v2_1")
    newer = import_fixture(client, "nested_v2_1")

    response = client.get(BASE_URL)

    assert response.status_code == 200
    listed = [c for c in response.json() if c["id"] in (older["id"], newer["id"])]
    assert [c["name"] for c in listed] == ["Shop API", "Customer API"]
    assert listed[0]["request_count"] == 7
    assert listed[0]["folder_count"] == 4
    assert listed[0]["description"] == "Orders, products and admin tools."
    assert listed[0]["created_at"]


def test_one_collection_has_its_summary(client: TestClient) -> None:
    imported = import_fixture(client, "valid_v2_1")

    response = client.get(f"{BASE_URL}/{imported['id']}")

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["request_count"], body["folder_count"]) == ("Customer API", 5, 2)
    assert body["source_filename"] == "valid_v2_1.json"


def test_items_rebuild_the_imported_tree(client: TestClient) -> None:
    imported = import_fixture(client, "nested_v2_1")

    response = client.get(f"{BASE_URL}/{imported['id']}/items")

    assert response.status_code == 200
    assert outline(response.json()) == [
        "folder Orders",
        "  GET List orders",
        "  folder Archive",
        "    POST Restore order",
        "    folder Empty subfolder",
        "  DELETE Cancel order",
        "GET Health check",
        "folder Admin",
        "  PUT Import products",
        "  POST Public catalogue",
        "  POST Upload price list",
    ]


def test_items_carry_the_request_path(client: TestClient) -> None:
    imported = import_fixture(client, "nested_v2_1")

    items = client.get(f"{BASE_URL}/{imported['id']}/items").json()

    restore = next(item for item in items if item["name"] == "Restore order")
    assert restore["path"] == "/v2/orders/:orderId/restore"
    assert restore["kind"] == "request"


def test_empty_collection_has_no_items(client: TestClient) -> None:
    imported = import_fixture(client, "empty_v2_1")

    assert client.get(f"{BASE_URL}/{imported['id']}/items").json() == []
    assert client.get(f"{BASE_URL}/{imported['id']}").json()["request_count"] == 0


def test_a_request_loads_its_own_stored_details(client: TestClient) -> None:
    imported = import_fixture(client, "nested_v2_1")
    items = client.get(f"{BASE_URL}/{imported['id']}/items").json()
    restore = next(item for item in items if item["name"] == "Restore order")

    response = client.get(f"{BASE_URL}/{imported['id']}/requests/{restore['id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == restore["id"]
    assert (body["method"], body["name"]) == ("POST", "Restore order")
    assert body["url"]["raw"] == "{{baseUrl}}/v2/orders/:orderId/restore"
    assert body["folders"] == ["Orders", "Archive"]
    assert body["auth"]["auth"]["type"] == "bearer"
    assert body["auth"]["scope"] == {"level": "collection", "name": "Shop API"}
    assert [script["scope"]["name"] for script in body["scripts"]] == ["Shop API", "Orders"]
    overridden = [v["scope"]["name"] for v in body["variables"] if v["overridden"]]
    assert overridden == ["Shop API"]


def test_required_is_reported_only_when_the_collection_says_so(client: TestClient) -> None:
    imported = import_fixture(client, "nested_v2_1")
    items = client.get(f"{BASE_URL}/{imported['id']}/items").json()
    list_orders = next(item for item in items if item["name"] == "List orders")

    body = client.get(f"{BASE_URL}/{imported['id']}/requests/{list_orders['id']}").json()

    assert [(q["key"], q["required"]) for q in body["url"]["query"]] == [
        ("status", True),
        ("limit", None),
    ]


def test_a_top_level_request_is_in_no_folder(client: TestClient) -> None:
    imported = import_fixture(client, "nested_v2_1")
    items = client.get(f"{BASE_URL}/{imported['id']}/items").json()
    health = next(item for item in items if item["name"] == "Health check")

    body = client.get(f"{BASE_URL}/{imported['id']}/requests/{health['id']}").json()

    assert body["folders"] == []
    assert body["description"] is None


def test_a_request_is_only_found_in_its_own_collection(client: TestClient) -> None:
    shop = import_fixture(client, "nested_v2_1")
    other = import_fixture(client, "valid_v2_1")
    items = client.get(f"{BASE_URL}/{shop['id']}/items").json()
    request_id = next(item["id"] for item in items if item["kind"] == "request")
    folder_id = next(item["id"] for item in items if item["kind"] == "folder")

    wrong_collection = client.get(f"{BASE_URL}/{other['id']}/requests/{request_id}")
    a_folder = client.get(f"{BASE_URL}/{shop['id']}/requests/{folder_id}")

    assert wrong_collection.status_code == 404
    assert a_folder.status_code == 404
    assert a_folder.json()["error"]["code"] == "not_found"


def test_unknown_or_malformed_collection_ids_are_rejected(client: TestClient) -> None:
    unknown = client.get(f"{BASE_URL}/{uuid.uuid4()}")
    unknown_items = client.get(f"{BASE_URL}/{uuid.uuid4()}/items")
    malformed = client.get(f"{BASE_URL}/not-a-uuid")

    assert unknown.status_code == 404
    assert unknown.json()["error"]["message"] == "This collection does not exist."
    assert unknown_items.status_code == 404
    assert malformed.status_code == 422
