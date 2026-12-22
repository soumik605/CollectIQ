"""Grouping requests by version, correcting versions, and archiving and restoring requests."""

from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_collection_explorer import BASE_URL, import_fixture


def requests_by_name(client: TestClient, collection_id: str) -> dict[str, dict[str, Any]]:
    items = client.get(f"{BASE_URL}/{collection_id}/items").json()
    return {item["name"]: item for item in items if item["kind"] == "request"}


def request_url(collection_id: str, request_id: str) -> str:
    return f"{BASE_URL}/{collection_id}/requests/{request_id}"


def test_items_carry_the_detected_version(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")

    versions = {
        name: item["version"] for name, item in requests_by_name(client, imported["id"]).items()
    }

    # The collection's info.version ("5.0.0") is not an API version and is never used.
    assert versions == {
        "Get an account": "v1",
        "List orders": "v2",
        "Get exchange rates V3": "v3",
        "Health": None,
    }


def test_the_detail_explains_where_the_version_comes_from(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    requests = requests_by_name(client, imported["id"])

    account = client.get(request_url(imported["id"], requests["Get an account"]["id"])).json()
    health = client.get(request_url(imported["id"], requests["Health"]["id"])).json()

    assert account["version"] == {
        "value": "v1",
        "assigned": False,
        "detected": "v1",
        "source": "folder",
        "evidence": "Accounts v1",
    }
    assert health["version"]["value"] is None
    assert health["version"]["source"] is None


def test_a_user_can_correct_a_version_and_go_back_to_the_detected_one(
    client: TestClient,
) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    orders = requests_by_name(client, imported["id"])["List orders"]
    url = request_url(imported["id"], orders["id"])

    corrected = client.put(f"{url}/version", json={"version": " V4 "}).json()
    listed = requests_by_name(client, imported["id"])["List orders"]["version"]
    reset = client.delete(f"{url}/version").json()

    assert corrected["version"] == {
        "value": "v4",
        "assigned": True,
        "detected": "v2",
        "source": "url",
        "evidence": "v2",
    }
    assert listed == "v4"
    assert reset["version"]["value"] == "v2"
    assert reset["version"]["assigned"] is False


def test_a_user_can_mark_a_version_as_unknown(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    rates = requests_by_name(client, imported["id"])["Get exchange rates V3"]

    body = client.put(
        f"{request_url(imported['id'], rates['id'])}/version", json={"version": None}
    ).json()

    assert (body["version"]["value"], body["version"]["assigned"]) == (None, True)
    assert body["version"]["detected"] == "v3"


def test_version_labels_are_validated(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    url = request_url(imported["id"], requests_by_name(client, imported["id"])["Health"]["id"])

    for label in ["", "v 2", "v2!", "x" * 33]:
        response = client.put(f"{url}/version", json={"version": label})
        assert response.status_code == 422, label
    assert client.put(f"{url}/version", json={}).status_code == 422


def test_archiving_hides_a_request_and_restoring_brings_it_back(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    collection_url = f"{BASE_URL}/{imported['id']}"
    account = requests_by_name(client, imported["id"])["Get an account"]
    url = request_url(imported["id"], account["id"])
    before = client.get(url).json()

    archived = client.post(f"{url}/archive").json()

    assert archived["archived_at"] is not None
    assert "Get an account" not in requests_by_name(client, imported["id"])
    summary = client.get(collection_url).json()
    assert (summary["request_count"], summary["archived_count"]) == (3, 1)
    assert [
        (item["name"], item["folders"], item["version"])
        for item in client.get(f"{collection_url}/archived").json()
    ] == [("Get an account", ["Accounts v1"], "v1")]
    # Still readable, unchanged, while archived.
    still_there = client.get(url).json()
    assert {**still_there, "archived_at": None} == {**before, "archived_at": None}

    restored = client.post(f"{url}/restore").json()

    assert restored["archived_at"] is None
    assert "Get an account" in requests_by_name(client, imported["id"])
    assert client.get(f"{collection_url}/archived").json() == []
    assert client.get(collection_url).json()["archived_count"] == 0


def test_archiving_twice_keeps_the_first_time(client: TestClient) -> None:
    imported = import_fixture(client, "versioned_v2_1")
    url = request_url(imported["id"], requests_by_name(client, imported["id"])["Health"]["id"])

    first = client.post(f"{url}/archive").json()["archived_at"]
    second = client.post(f"{url}/archive").json()["archived_at"]

    assert first == second


def test_folders_and_other_collections_requests_cannot_be_archived(client: TestClient) -> None:
    rates = import_fixture(client, "versioned_v2_1")
    other = import_fixture(client, "valid_v2_1")
    items = client.get(f"{BASE_URL}/{rates['id']}/items").json()
    folder_id = next(item["id"] for item in items if item["kind"] == "folder")
    request_id = next(item["id"] for item in items if item["kind"] == "request")

    assert client.post(f"{request_url(rates['id'], folder_id)}/archive").status_code == 404
    assert client.post(f"{request_url(other['id'], request_id)}/archive").status_code == 404
    assert (
        client.put(
            f"{request_url(other['id'], request_id)}/version", json={"version": "v1"}
        ).status_code
        == 404
    )
