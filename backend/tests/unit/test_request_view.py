"""Describing one request with what it inherits from its folders and collection."""

from typing import Any

import pytest

from app.postman.models import RequestView, Scope, ScopeLevel
from app.postman.request_view import describe_request
from tests.fixtures import load_collection

JsonObject = dict[str, Any]


def without_items(node: JsonObject) -> JsonObject:
    return {key: value for key, value in node.items() if key != "item"}


def describe(*names: str) -> RequestView:
    """Describe the request at the end of a path of item names in the nested fixture."""
    collection: JsonObject = load_collection("nested_v2_1")
    nodes: list[JsonObject] = []
    children: list[JsonObject] = collection["item"]
    for name in names:
        node = next(child for child in children if child["name"] == name)
        nodes.append(node)
        children = node.get("item", [])
    *folders, request = nodes
    return describe_request(
        without_items(collection), [without_items(folder) for folder in folders], request
    )


def test_the_request_fields_come_from_the_request_itself() -> None:
    view = describe("Orders", "Archive", "Restore order")

    assert (view.method, view.name) == ("POST", "Restore order")
    assert view.url is not None
    assert view.url.raw == "{{baseUrl}}/v2/orders/:orderId/restore"
    assert [variable.key for variable in view.url.variables] == ["orderId"]
    assert [header.key for header in view.headers] == ["Content-Type", "X-Trace"]
    assert view.body is not None
    assert (view.body.mode, view.body.language) == ("raw", "json")
    assert [example.name for example in view.examples] == ["Restored"]


@pytest.mark.parametrize(
    ("path", "auth_type", "scope"),
    [
        (
            ("Orders", "Archive", "Restore order"),
            "bearer",
            Scope(level=ScopeLevel.COLLECTION, name="Shop API"),
        ),
        (("Admin", "Import products"), "basic", Scope(level=ScopeLevel.FOLDER, name="Admin")),
        (
            ("Admin", "Public catalogue"),
            "noauth",
            Scope(level=ScopeLevel.REQUEST, name="Public catalogue"),
        ),
    ],
)
def test_auth_names_the_level_it_comes_from(
    path: tuple[str, ...], auth_type: str, scope: Scope
) -> None:
    view = describe(*path)

    assert view.auth.auth is not None
    assert view.auth.auth.type == auth_type
    assert view.auth.scope == scope


def test_scripts_are_listed_in_the_order_postman_runs_them() -> None:
    view = describe("Orders", "List orders")

    assert [(script.scope.name, script.listen) for script in view.scripts] == [
        ("Shop API", "prerequest"),
        ("Orders", "prerequest"),
    ]


def test_request_scripts_come_after_inherited_ones() -> None:
    view = describe("Admin", "Public catalogue")

    assert [(script.scope.level, script.listen) for script in view.scripts] == [
        (ScopeLevel.COLLECTION, "prerequest"),
        (ScopeLevel.REQUEST, "test"),
    ]


def test_a_variable_redefined_nearer_the_request_is_marked_overridden() -> None:
    view = describe("Orders", "Archive", "Restore order")

    assert [
        (variable.scope.name, variable.key, variable.overridden) for variable in view.variables
    ] == [
        ("Shop API", "baseUrl", True),
        ("Shop API", "accessToken", False),
        ("Orders", "baseUrl", False),
        ("Archive", "archiveYear", False),
    ]


def test_a_top_level_request_only_inherits_from_the_collection() -> None:
    view = describe("Health check")

    assert view.auth.scope == Scope(level=ScopeLevel.COLLECTION, name="Shop API")
    assert {variable.scope.level for variable in view.variables} == {ScopeLevel.COLLECTION}
    assert not any(variable.overridden for variable in view.variables)


def test_a_folder_cannot_be_described() -> None:
    collection: JsonObject = load_collection("nested_v2_1")
    orders = collection["item"][0]

    with pytest.raises(ValueError, match="folder"):
        describe_request(without_items(collection), [], without_items(orders))
