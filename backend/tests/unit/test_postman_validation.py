from typing import Any

import pytest

from app.core.errors import InvalidCollectionError, UnsupportedFormatError
from app.postman.validation import (
    MAX_REPORTED_ERRORS,
    ensure_supported_format,
    format_location,
    validate_against_schema,
)
from tests.fixtures import load_collection


def schema_errors(document: Any) -> list[dict[str, Any]]:
    with pytest.raises(InvalidCollectionError) as raised:
        validate_against_schema(document)
    assert raised.value.details is not None
    return raised.value.details


@pytest.mark.parametrize("name", ["valid_v2_1", "empty_v2_1", "folders_only_v2_1"])
def test_valid_collections_pass(name: str) -> None:
    document = load_collection(name)

    ensure_supported_format(document)
    validate_against_schema(document)


@pytest.mark.parametrize(
    ("document", "expected"),
    [
        (load_collection("openapi"), "OpenAPI"),
        (load_collection("v1"), "Collection v1"),
        (load_collection("v2_0"), "Collection v2.0"),
        (load_collection("environment"), "environment file"),
        ([], "this JSON is an array"),
        ("text", "this JSON is a string"),
        ({"name": "x"}, 'no "info" section'),
        ({"info": {"name": "x", "schema": "https://example.com/v9"}, "item": []}, "Unsupported"),
    ],
)
def test_other_formats_are_rejected_with_a_helpful_message(document: Any, expected: str) -> None:
    with pytest.raises(UnsupportedFormatError, match=expected):
        ensure_supported_format(document)


def test_newer_schema_host_is_accepted() -> None:
    document = load_collection("empty_v2_1")
    document["info"]["schema"] = "https://schema.postman.com/json/collection/v2.1.0/collection.json"

    ensure_supported_format(document)


def test_error_inside_a_folder_points_at_the_exact_field() -> None:
    document = load_collection("valid_v2_1")
    document["item"][0]["item"][2]["item"][0]["request"]["url"] = 123

    assert schema_errors(document) == [
        {
            "location": "item[0].item[2].item[0].request.url",
            "message": "must be an object or a string",
        }
    ]


def test_entry_that_is_neither_request_nor_folder_is_explained() -> None:
    document = load_collection("valid_v2_1")
    document["item"][0]["item"].append({"name": "Draft"})

    [error] = schema_errors(document)
    assert error["location"] == "item[0].item[3]"
    assert "request" in error["message"]
    assert "folder" in error["message"]


def test_missing_required_metadata_is_reported() -> None:
    document = load_collection("valid_v2_1")
    del document["info"]["name"]

    assert schema_errors(document) == [
        {"location": "info", "message": "'name' is a required property"}
    ]


def test_messages_never_echo_submitted_values() -> None:
    document = load_collection("valid_v2_1")
    document["item"][1]["request"]["method"] = {"token": "super-secret-value"}

    errors = schema_errors(document)

    assert errors[0]["location"] == "item[1].request.method"
    assert "super-secret-value" not in str(errors)


def test_number_of_reported_errors_is_capped() -> None:
    document = load_collection("empty_v2_1")
    document["item"] = [{"name": f"Broken {index}"} for index in range(MAX_REPORTED_ERRORS + 10)]

    assert len(schema_errors(document)) == MAX_REPORTED_ERRORS


@pytest.mark.parametrize(
    ("path", "expected"),
    [([], "(collection root)"), (["info"], "info"), (["item", 0, "request"], "item[0].request")],
)
def test_format_location(path: list[str | int], expected: str) -> None:
    assert format_location(path) == expected
