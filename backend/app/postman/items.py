"""Helpers for walking the folder and request tree of a validated Postman v2.1 collection."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ItemCounts:
    requests: int
    folders: int


def count_items(items: list[Any]) -> ItemCounts:
    """Count requests and folders at every depth.

    Uses an explicit stack rather than recursion so very deep folder trees cannot hit
    Python's recursion limit.
    """
    requests = folders = 0
    stack: list[Any] = list(items)
    while stack:
        item = stack.pop()
        if not isinstance(item, dict):
            continue
        if "request" in item:
            requests += 1
        elif isinstance(item.get("item"), list):
            folders += 1
            stack.extend(item["item"])
    return ItemCounts(requests=requests, folders=folders)
