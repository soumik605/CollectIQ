"""Detecting API versions from explicit evidence in the collection, and nothing else."""

import pytest

from app.postman.models import ItemKind
from app.postman.versions import (
    DetectedVersion,
    VersionCandidate,
    VersionSource,
    detect_versions,
    normalize_version,
)


def folder(name: str, parent: int | None = None) -> VersionCandidate:
    return VersionCandidate(parent=parent, kind=ItemKind.FOLDER, name=name, path=None)


def request(name: str, path: str | None, parent: int | None = None) -> VersionCandidate:
    return VersionCandidate(parent=parent, kind=ItemKind.REQUEST, name=name, path=path)


def detect_one(name: str, path: str | None) -> DetectedVersion | None:
    return detect_versions([request(name, path)])[0]


@pytest.mark.parametrize(
    ("path", "version", "segment"),
    [
        ("/v2/orders", "v2", "v2"),
        ("/api/V3/orders/:id", "v3", "V3"),
        ("/v1.1/rates", "v1.1", "v1.1"),
        ("/orders/v2", "v2", "v2"),
    ],
)
def test_a_version_segment_in_the_url_path_is_used(path: str, version: str, segment: str) -> None:
    assert detect_one("Orders", path) == DetectedVersion(version, VersionSource.URL, segment)


@pytest.mark.parametrize("path", ["/orders/version", "/vendors", "/v2beta/orders", "/v/2"])
def test_path_segments_that_only_look_like_versions_are_ignored(path: str) -> None:
    assert detect_one("Orders", path) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Get exchange rates V3", "v3"),
        ("Get a balance (v1)", "v1"),
        ("Create order: version 2", "v2"),
        ("v2.1: list orders", "v2.1"),
    ],
)
def test_a_version_in_the_request_name_is_used(name: str, expected: str) -> None:
    found = detect_one(name, "/orders")

    assert found == DetectedVersion(expected, VersionSource.NAME, name)


@pytest.mark.parametrize("name", ["IPv4 lookup", "Movie list", "Get v2beta rates", "Level 2"])
def test_names_without_a_clear_version_are_ignored(name: str) -> None:
    assert detect_one(name, "/orders") is None


def test_the_url_wins_over_the_name_and_the_name_over_folders() -> None:
    items = [
        folder("Legacy v1"),
        request("Rates (v3)", "/v2/rates", parent=0),
        request("Rates (v3)", "/rates", parent=0),
        request("Rates", "/rates", parent=0),
    ]

    found = detect_versions(items)

    assert [(f.version, f.source) if f else None for f in found] == [
        None,
        ("v2", VersionSource.URL),
        ("v3", VersionSource.NAME),
        ("v1", VersionSource.FOLDER),
    ]


def test_the_nearest_folder_with_a_version_is_used() -> None:
    items = [
        folder("API v1"),
        folder("v2 (beta)", parent=0),
        folder("Orders", parent=1),
        request("List", "/orders", parent=2),
        request("Ping", "/ping"),
    ]

    found = detect_versions(items)

    assert found[3] == DetectedVersion("v2", VersionSource.FOLDER, "v2 (beta)")
    assert found[4] is None


def test_parents_may_come_after_their_children() -> None:
    items = [request("List", "/orders", parent=1), folder("Shop v4")]

    assert detect_versions(items)[0] == DetectedVersion("v4", VersionSource.FOLDER, "Shop v4")


def test_deeply_nested_folders_do_not_hit_the_recursion_limit() -> None:
    depth = 5000
    items = [folder("Root v9")] + [folder(f"Level {i}", parent=i) for i in range(depth)]
    items.append(request("Deep", "/deep", parent=depth))

    assert detect_versions(items)[-1] == DetectedVersion("v9", VersionSource.FOLDER, "Root v9")


@pytest.mark.parametrize(
    ("label", "expected"),
    [("V2", "v2"), ("2", "v2"), (" v1.1 ", "v1.1"), ("beta", "beta"), ("2024-01-01", "2024-01-01")],
)
def test_numbered_labels_are_written_one_way(label: str, expected: str) -> None:
    assert normalize_version(label) == expected
