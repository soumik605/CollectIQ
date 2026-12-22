"""Turning validated Postman v2.1 JSON into normalized models, and rebuilding it."""

import uuid
from dataclasses import dataclass
from typing import Any

import pytest

from app.postman.models import (
    Auth,
    AuthParameter,
    ItemKind,
    KeyValue,
    ParsedCollection,
    ParsedItem,
    ResolvedAuth,
    Scope,
    ScopeLevel,
    Variable,
)
from app.postman.parser import (
    assemble_collection,
    parse_body,
    parse_collection,
    parse_headers,
    parse_url,
    resolve_auth,
)
from tests.fixtures import load_collection


@pytest.fixture(scope="module")
def shop() -> ParsedCollection:
    return parse_collection(load_collection("nested_v2_1"))


def item_named(collection: ParsedCollection, name: str) -> ParsedItem:
    return next(item for item in collection.items if item.name == name)


def outline(collection: ParsedCollection) -> list[tuple[str, str, str | None]]:
    """(source path, name, parent name) for every item."""
    return [
        (
            item.source_path,
            item.name,
            None if item.parent is None else collection.items[item.parent].name,
        )
        for item in collection.items
    ]


# Hierarchy


def test_nested_collection_keeps_its_hierarchy_and_order(shop: ParsedCollection) -> None:
    assert outline(shop) == [
        ("item[0]", "Orders", None),
        ("item[0].item[0]", "List orders", "Orders"),
        ("item[0].item[1]", "Archive", "Orders"),
        ("item[0].item[1].item[0]", "Restore order", "Archive"),
        ("item[0].item[1].item[1]", "Empty subfolder", "Archive"),
        ("item[0].item[2]", "Cancel order", "Orders"),
        ("item[1]", "Health check", None),
        ("item[2]", "Admin", None),
        ("item[2].item[0]", "Import products", "Admin"),
        ("item[2].item[1]", "Public catalogue", "Admin"),
        ("item[2].item[2]", "Upload price list", "Admin"),
    ]
    assert shop.request_count == 7
    assert shop.folder_count == 4


def test_positions_count_folders_and_requests_together(shop: ParsedCollection) -> None:
    orders_children = [item for item in shop.items if item.parent == 0]

    assert [(item.position, item.kind) for item in orders_children] == [
        (0, ItemKind.REQUEST),
        (1, ItemKind.FOLDER),
        (2, ItemKind.REQUEST),
    ]


def test_postman_ids_are_kept_where_present(shop: ParsedCollection) -> None:
    assert item_named(shop, "Orders").postman_id == "folder-orders"
    assert item_named(shop, "List orders").postman_id == "request-list-orders"
    assert item_named(shop, "Cancel order").postman_id is None
    assert shop.postman_id == "0c9f7a52-1d3e-4b8a-9f61-2e7d5c4b3a10"


def test_raw_json_keeps_everything_except_child_items(shop: ParsedCollection) -> None:
    document = load_collection("nested_v2_1")

    assert shop.raw == {key: value for key, value in document.items() if key != "item"}
    archive = item_named(shop, "Archive")
    assert "item" not in archive.raw
    assert archive.raw["variable"] == [{"key": "archiveYear", "value": 2025}]
    upload = item_named(shop, "Upload price list")
    assert upload.raw["protocolProfileBehavior"] == {"disableBodyPruning": True}


def test_very_deep_folder_tree_does_not_hit_the_recursion_limit() -> None:
    root: dict[str, Any] = {"name": "level 0", "item": []}
    current = root
    for level in range(1, 5000):
        child: dict[str, Any] = {"name": f"level {level}", "item": []}
        current["item"].append(child)
        current = child
    current["item"].append({"name": "deepest", "request": "https://example.com"})
    document = {"info": {"name": "Deep", "schema": "v2.1.0"}, "item": [root]}

    parsed = parse_collection(document)

    assert parsed.folder_count == 5000
    assert parsed.request_count == 1
    assert parsed.items[-1].parent == 4999


# Collection level


def test_collection_metadata_variables_and_scripts(shop: ParsedCollection) -> None:
    assert shop.name == "Shop API"
    assert shop.description == "Orders, products and admin tools."
    assert shop.variables[1] == Variable(
        key="accessToken", value="", type="string", description="Set by the login request"
    )
    assert shop.scripts[0].listen == "prerequest"
    assert shop.scripts[0].source == "pm.variables.set('startedAt', Date.now());"


def test_folder_variables_keep_non_string_values(shop: ParsedCollection) -> None:
    assert item_named(shop, "Archive").variables == [Variable(key="archiveYear", value=2025)]


# Requests


def test_request_method_url_and_query(shop: ParsedCollection) -> None:
    item = item_named(shop, "List orders")
    assert item.request is not None
    assert item.request.method == "GET"  # written as "get" in the file
    assert item.description == "Open orders first."

    url = item.request.url
    assert url is not None
    assert url.raw == "{{baseUrl}}/v2/orders?status=open&limit"
    assert url.host == "{{baseUrl}}"
    assert url.path == "/v2/orders"
    assert url.query == [
        KeyValue(key="status", value="open", description="(Required) Order status", required=True),
        KeyValue(key="limit", value=None, disabled=True, description="Page size"),
    ]


def test_path_variables_headers_raw_body_and_examples(shop: ParsedCollection) -> None:
    item = item_named(shop, "Restore order")
    request = item.request
    assert request is not None
    assert request.url is not None
    assert request.body is not None

    assert request.url.path == "/v2/orders/:orderId/restore"
    assert request.url.variables == [Variable(key="orderId", value="42", description="Order ID")]
    assert request.headers == [
        KeyValue(key="Content-Type", value="application/json"),
        KeyValue(key="X-Trace", value="on"),
    ]
    assert (request.body.mode, request.body.language) == ("raw", "json")
    assert request.body.raw == '{"reason": "mistake"}'

    [example] = item.examples
    assert (example.name, example.status, example.code) == ("Restored", "OK", 200)
    assert example.body == '{"id": 42}'
    assert example.headers == [KeyValue(key="Content-Type", value="application/json")]


def test_string_request_and_string_url(shop: ParsedCollection) -> None:
    health = item_named(shop, "Health check").request
    cancel = item_named(shop, "Cancel order").request
    assert health is not None
    assert health.url is not None
    assert cancel is not None
    assert cancel.url is not None

    assert (health.method, health.url.host, health.url.path) == (
        "GET",
        "status.shop.test",
        "/health",
    )
    assert (cancel.method, cancel.url.path) == ("DELETE", "/v2/orders/:orderId")


def test_form_data_graphql_and_file_bodies(shop: ParsedCollection) -> None:
    form = item_named(shop, "Import products").request
    graphql = item_named(shop, "Public catalogue").request
    file = item_named(shop, "Upload price list").request
    assert form is not None
    assert form.body is not None
    assert graphql is not None
    assert graphql.body is not None
    assert file is not None
    assert file.body is not None

    assert [(field.key, field.type, field.src, field.value) for field in form.body.fields] == [
        ("file", "file", "products.csv", None),
        ("dryRun", "text", None, "true"),
    ]
    assert graphql.body.graphql == {"query": "{ products { id } }", "variables": ""}
    assert file.body.file_src == "prices.csv"


def test_request_scripts_are_joined_into_source(shop: ParsedCollection) -> None:
    [script] = item_named(shop, "Public catalogue").scripts

    assert script.listen == "test"
    assert script.source == "pm.test('ok', () => {\n  pm.response.to.have.status(200);\n});"


@pytest.mark.parametrize(
    ("url", "host", "path", "query"),
    [
        ("https://api.test/v1/users?active=true#top", "api.test", "/v1/users", "active"),
        ("{{baseUrl}}", "{{baseUrl}}", "/", None),
        ("/relative/path", None, "/relative/path", None),
        ("", None, "/", None),
    ],
)
def test_string_urls_are_split_into_host_path_and_query(
    url: str, host: str | None, path: str, query: str | None
) -> None:
    parsed = parse_url(url)

    assert parsed is not None
    assert (parsed.host, parsed.path) == (host, path)
    assert [param.key for param in parsed.query] == ([query] if query else [])


def test_url_object_without_raw_is_composed_from_its_parts() -> None:
    parsed = parse_url(
        {
            "protocol": "https",
            "host": ["api", "test"],
            "port": "8443",
            "path": ["v1", {"type": "string", "value": ":id"}],
            "query": [{"key": "q", "value": "1"}, {"key": "flag", "value": None}],
        }
    )

    assert parsed is not None
    assert parsed.raw == "https://api.test:8443/v1/:id?q=1&flag"
    assert parsed.path == "/v1/:id"


def test_missing_parts_give_empty_results() -> None:
    assert parse_url(None) is None
    assert parse_headers(None) == []
    assert parse_body(None) is None


# Auth


def test_each_level_keeps_only_its_own_auth(shop: ParsedCollection) -> None:
    assert shop.auth == Auth(
        type="bearer",
        parameters=[AuthParameter(key="token", value="{{accessToken}}", type="string")],
    )
    assert item_named(shop, "Admin").auth == Auth(
        type="basic",
        parameters=[
            AuthParameter(key="username", value="admin"),
            AuthParameter(key="password", value="{{adminPassword}}"),
        ],
    )
    assert item_named(shop, "Public catalogue").auth == Auth(type="noauth")
    # Not copied down from the collection or folder: these inherit.
    assert item_named(shop, "Orders").auth is None
    assert item_named(shop, "Import products").auth is None


def auth_chain(collection: ParsedCollection, name: str) -> list[tuple[Scope, Auth | None]]:
    item = item_named(collection, name)
    chain = [(Scope(level=ScopeLevel.REQUEST, name=item.name), item.auth)]
    while item.parent is not None:
        item = collection.items[item.parent]
        chain.append((Scope(level=ScopeLevel.FOLDER, name=item.name), item.auth))
    chain.append((Scope(level=ScopeLevel.COLLECTION, name=collection.name), collection.auth))
    return chain


@pytest.mark.parametrize(
    ("request_name", "expected_type", "expected_source"),
    [
        ("Restore order", "bearer", "Shop API"),  # two folders, neither sets auth
        ("Import products", "basic", "Admin"),
        ("Public catalogue", "noauth", "Public catalogue"),  # noauth stops inheritance
    ],
)
def test_requests_resolve_the_nearest_auth(
    shop: ParsedCollection, request_name: str, expected_type: str, expected_source: str
) -> None:
    resolved = resolve_auth(auth_chain(shop, request_name))

    assert resolved.auth is not None
    assert resolved.scope is not None
    assert (resolved.auth.type, resolved.scope.name) == (expected_type, expected_source)


def test_no_auth_anywhere_resolves_to_none() -> None:
    chain = [(Scope(level=ScopeLevel.REQUEST, name="r"), None)]

    assert resolve_auth(chain) == ResolvedAuth(auth=None, scope=None)


def test_older_object_style_auth_attributes_are_read() -> None:
    document = {
        "info": {"name": "Old", "schema": "v2.1.0"},
        "auth": {"type": "bearer", "bearer": {"token": "abc"}},
        "item": [],
    }

    assert parse_collection(document).auth == Auth(
        type="bearer", parameters=[AuthParameter(key="token", value="abc")]
    )


# Required and optional


@pytest.mark.parametrize(
    ("description", "required"),
    [
        ("(Required) Customer ID", True),
        ("[optional] filter", False),
        ("Required", True),
        ("Optional", False),
        ("  (REQUIRED)", True),
        ("Returns one customer with optional relations", None),  # not at the start
        ("Requirements differ by region", None),  # not the whole word
        ("Page size", None),
        (None, None),
    ],
)
def test_required_is_only_set_when_the_description_says_so(
    description: str | None, required: bool | None
) -> None:
    [param] = parse_headers([{"key": "X-Id", "value": "1", "description": description}])

    assert param.required is required


def test_requirement_markers_apply_to_variables_and_body_fields() -> None:
    url = parse_url({"raw": "x", "variable": [{"key": "id", "description": "(Required)"}]})
    body = parse_body(
        {"mode": "formdata", "formdata": [{"key": "a", "value": "", "description": "Optional"}]}
    )

    assert url is not None
    assert url.variables[0].required is True
    assert body is not None
    assert body.fields[0].required is False


# Rebuilding


@dataclass(frozen=True)
class Node:
    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: str
    position: int
    raw: dict[str, Any]


def as_stored(collection: ParsedCollection) -> list[Node]:
    ids = [uuid.uuid4() for _ in collection.items]
    return [
        Node(
            id=ids[index],
            parent_id=None if item.parent is None else ids[item.parent],
            kind=item.kind,
            position=item.position,
            raw=item.raw,
        )
        for index, item in enumerate(collection.items)
    ]


@pytest.mark.parametrize("fixture", ["nested_v2_1", "valid_v2_1", "empty_v2_1"])
def test_assembling_the_parsed_items_gives_back_the_original(fixture: str) -> None:
    document = load_collection(fixture)
    parsed = parse_collection(document)

    # Stored rows come back in any order; positions restore it.
    nodes = list(reversed(as_stored(parsed)))

    assert assemble_collection(parsed.raw, nodes) == document
