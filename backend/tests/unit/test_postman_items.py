from typing import Any

from app.postman.items import ItemCounts, count_items
from tests.fixtures import load_collection


def test_counts_requests_and_folders_at_every_depth() -> None:
    document = load_collection("valid_v2_1")

    assert count_items(document["item"]) == ItemCounts(requests=5, folders=2)


def test_empty_collection_has_nothing() -> None:
    assert count_items([]) == ItemCounts(requests=0, folders=0)


def test_very_deep_folder_tree_does_not_hit_the_recursion_limit() -> None:
    root: dict[str, Any] = {"name": "level 0", "item": []}
    current = root
    for level in range(1, 5000):
        child: dict[str, Any] = {"name": f"level {level}", "item": []}
        current["item"].append(child)
        current = child
    current["item"].append({"name": "deepest", "request": "https://example.com"})

    assert count_items([root]) == ItemCounts(requests=1, folders=5000)
