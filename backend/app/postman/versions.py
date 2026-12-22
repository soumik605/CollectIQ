"""Find the API version a request belongs to, from explicit evidence in the collection only.

The rules, in order: a URL path segment such as `/v2/`, then a version in the request's name such
as "Get rates (v3)", then one in the name of the nearest folder that has one, such as
"v1 (deprecated)". Anything else is unknown. `info.version` is the collection's own version,
not an API version, so it is never used.
"""

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.postman.models import ItemKind

# Longest label a user may assign; detected labels are much shorter.
MAX_VERSION_LENGTH = 32

_PATH_SEGMENT = re.compile(r"v(\d+(?:\.\d+)*)", re.IGNORECASE)
# "v2", "V2.1" or "version 2" as a word of its own: "IPv4" and "v2beta" do not count.
_IN_NAME = re.compile(
    r"(?<![A-Za-z0-9])(?:v|version\s+)(\d+(?:\.\d+)*)(?![A-Za-z0-9])", re.IGNORECASE
)
_NUMBERED = re.compile(r"v?(\d+(?:\.\d+)*)", re.IGNORECASE)


class VersionSource(StrEnum):
    URL = "url"
    NAME = "name"
    FOLDER = "folder"


@dataclass(frozen=True, slots=True)
class DetectedVersion:
    version: str  # e.g. "v2"
    source: VersionSource
    evidence: str  # the path segment, request name or folder name it was found in


@dataclass(frozen=True, slots=True)
class VersionCandidate:
    """What detection looks at for one folder or request."""

    parent: int | None  # index of its folder in the same list; None at the top level
    kind: ItemKind
    name: str
    path: str | None  # requests only, e.g. "/v2/orders/:id"


def normalize_version(label: str) -> str:
    """Write "V2", "v2" and "2" all as "v2"; other labels, such as "beta", stay as written."""
    label = label.strip()
    match = _NUMBERED.fullmatch(label)
    return f"v{match[1]}" if match else label


def detect_versions(items: Sequence[VersionCandidate]) -> list[DetectedVersion | None]:
    """The detected version of each request, in the same order; None for folders and unknowns."""
    children: dict[int | None, list[int]] = defaultdict(list)
    for index, item in enumerate(items):
        children[item.parent].append(index)

    detected: list[DetectedVersion | None] = [None] * len(items)
    # Each entry carries the version from the nearest folder above it. Iterative, not recursive,
    # because folders can nest thousands deep.
    stack: list[tuple[int, DetectedVersion | None]] = [(i, None) for i in children[None]]
    while stack:
        index, from_folder = stack.pop()
        item = items[index]
        if item.kind == ItemKind.FOLDER:
            nearest = _from_name(item.name, VersionSource.FOLDER) or from_folder
            stack.extend((child, nearest) for child in children[index])
        else:
            detected[index] = (
                _from_path(item.path) or _from_name(item.name, VersionSource.NAME) or from_folder
            )
    return detected


def _from_path(path: str | None) -> DetectedVersion | None:
    for segment in (path or "").split("/"):
        if match := _PATH_SEGMENT.fullmatch(segment):
            return DetectedVersion(f"v{match[1]}", VersionSource.URL, segment)
    return None


def _from_name(name: str, source: VersionSource) -> DetectedVersion | None:
    if match := _IN_NAME.search(name):
        return DetectedVersion(f"v{match[1]}", source, name)
    return None
