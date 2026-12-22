import json

import pytest

from app.core.errors import (
    ContentTooLargeError,
    InvalidCollectionError,
    InvalidFileError,
    InvalidJsonError,
)
from app.services.collection_import_service import (
    decode_text,
    ensure_size_within_limit,
    parse_json,
    read_collection,
    sanitize_filename,
)
from tests.fixtures import collection_path, load_collection


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("Customer API.postman_collection.json", "Customer API.postman_collection.json"),
        ("../../etc/passwd.json", "passwd.json"),
        ("C:\\Users\\ana\\export.JSON", "export.json"),
        ("bad\x00\x1fname.json", "badname.json"),
        ("  spaced.json  ", "spaced.json"),
        ("x" * 300 + ".json", "x" * 250 + ".json"),
    ],
)
def test_filenames_are_reduced_to_a_safe_base_name(filename: str, expected: str) -> None:
    assert sanitize_filename(filename) == expected


@pytest.mark.parametrize(
    "filename", [None, "", "collection.yaml", "collection", ".json", "a.json.exe"]
)
def test_only_json_files_are_accepted(filename: str | None) -> None:
    with pytest.raises(InvalidFileError, match=r"\.json"):
        sanitize_filename(filename)


def test_decode_strips_byte_order_mark() -> None:
    assert decode_text(b'\xef\xbb\xbf{"a": 1}') == '{"a": 1}'


def test_decode_rejects_non_utf8() -> None:
    with pytest.raises(InvalidFileError, match="UTF-8") as raised:
        decode_text(b'{"name": "caf\xe9"}')

    assert raised.value.details == [{"location": "byte 13", "message": "invalid UTF-8"}]


def test_parse_reports_line_and_column_of_malformed_json() -> None:
    with pytest.raises(InvalidJsonError) as raised:
        parse_json('{\n  "info": {\n    "name": "x",\n  }\n}')

    assert raised.value.details == [
        {"location": "line 3, column 16", "message": "Illegal trailing comma before end of object"}
    ]


@pytest.mark.parametrize("text", ["", "   \n"])
def test_parse_rejects_empty_content(text: str) -> None:
    with pytest.raises(InvalidJsonError, match="empty"):
        parse_json(text)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_parse_rejects_non_standard_numbers(constant: str) -> None:
    with pytest.raises(InvalidJsonError, match=constant):
        parse_json(f'{{"value": {constant}}}')


def test_parse_rejects_absurdly_deep_nesting() -> None:
    with pytest.raises(InvalidJsonError, match="nested too deeply"):
        parse_json("[" * 100_000 + "]" * 100_000)


def test_read_collection_returns_the_validated_document() -> None:
    text = collection_path("valid_v2_1").read_text(encoding="utf-8")

    assert read_collection(text) == load_collection("valid_v2_1")


def test_read_collection_rejects_a_blank_name() -> None:
    document = load_collection("empty_v2_1")
    document["info"]["name"] = "   "

    with pytest.raises(InvalidCollectionError, match="no name"):
        read_collection(json.dumps(document))


def test_read_collection_reports_where_a_null_character_is() -> None:
    document = load_collection("valid_v2_1")
    document["item"][1]["name"] = "Get\u0000token"

    with pytest.raises(InvalidCollectionError, match="null character") as raised:
        read_collection(json.dumps(document))

    assert raised.value.details is not None
    assert raised.value.details[0]["location"] == "item[1].name"


def test_size_limit() -> None:
    ensure_size_within_limit(100, max_bytes=100)
    with pytest.raises(ContentTooLargeError):
        ensure_size_within_limit(101, max_bytes=100)
