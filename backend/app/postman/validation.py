"""Checks that a parsed JSON document is a Postman Collection v2.1 that CollectIQ can import.

Validation uses the official schema, saved in schemas/ from
https://schema.getpostman.com/json/collection/v2.1.0/collection.json (JSON Schema draft-04).

Two validators are used: fastjsonschema compiles the schema to Python and checks a 50 MB
collection about 10x faster, but only reports the first problem, tersely. jsonschema is slower
and reports every problem with its location, so it only runs when the fast check fails.
"""

import json
import re
from collections.abc import Callable, Iterable
from functools import cache
from itertools import islice
from pathlib import Path
from typing import Any

import fastjsonschema
from jsonschema import Draft4Validator, ValidationError
from jsonschema.exceptions import best_match

from app.core.errors import InvalidCollectionError, UnsupportedFormatError
from app.core.logging import get_logger

logger = get_logger(__name__)

SCHEMA_PATH = Path(__file__).parent / "schemas" / "collection-v2.1.0.json"
SUPPORTED_SCHEMA = re.compile(r"/collection/v2\.1\.0/")
EXPORT_AGAIN = "In Postman, export the collection again and choose Collection v2.1."

_ITEM_SHAPE = 'must be a request (with a "request" field) or a folder (with an "item" list)'
_AMBIGUOUS = "matches more than one allowed structure"

# Enough to fix a broken file without flooding the user, and stops early on huge invalid files.
MAX_REPORTED_ERRORS = 20


def ensure_supported_format(document: object) -> dict[str, Any]:
    """Reject well-formed JSON that is clearly something other than a v2.1 collection."""
    if not isinstance(document, dict):
        found = _json_type(document)
        raise UnsupportedFormatError(
            f"Expected a Postman collection (a JSON object), but this JSON is {found}."
        )
    if "openapi" in document or "swagger" in document:
        raise UnsupportedFormatError(
            "This is an OpenAPI (Swagger) definition. CollectIQ imports Postman Collection v2.1 "
            "files only."
        )
    if document.get("_postman_variable_scope") in {"environment", "globals"}:
        raise UnsupportedFormatError(
            "This is a Postman environment file. Import the collection file itself instead."
        )

    info = document.get("info")
    if info is None:
        if "requests" in document or "order" in document:
            raise UnsupportedFormatError(f"This is a Postman Collection v1 export. {EXPORT_AGAIN}")
        raise UnsupportedFormatError(
            'This is not a Postman collection: it has no "info" section. Export the collection '
            "from Postman as Collection v2.1."
        )

    schema_url = info.get("schema") if isinstance(info, dict) else None
    if isinstance(schema_url, str) and not SUPPORTED_SCHEMA.search(schema_url):
        if "/collection/v2.0.0/" in schema_url:
            raise UnsupportedFormatError(
                f"This is a Postman Collection v2.0 export. {EXPORT_AGAIN}"
            )
        raise UnsupportedFormatError(
            f'Unsupported collection schema "{schema_url}". CollectIQ supports Postman '
            "Collection v2.1."
        )
    # Anything else (for example a missing info.schema) is reported by the schema check.
    return document


def validate_against_schema(document: object) -> None:
    try:
        _fast_validator()(document)
    except fastjsonschema.JsonSchemaException:
        pass  # invalid: collect readable details below
    else:
        return

    errors = list(islice(_detailed_validator().iter_errors(document), MAX_REPORTED_ERRORS))
    if errors:
        raise InvalidCollectionError(
            "The file is not a valid Postman Collection v2.1.",
            details=[_describe(error) for error in errors],
        )
    # The validators disagree. The detailed one is the reference implementation, so accept.
    logger.warning("schema_validators_disagree")


@cache
def _schema() -> dict[str, Any]:
    schema: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return schema


@cache
def _fast_validator() -> Callable[[object], object]:
    # use_default=False: never fill in schema defaults, the original must stay byte-for-byte.
    validate: Callable[[object], object] = fastjsonschema.compile(_schema(), use_default=False)
    return validate


@cache
def _detailed_validator() -> Draft4Validator:
    return Draft4Validator(_schema())


def _describe(error: ValidationError) -> dict[str, str]:
    """Turn a schema error into a short message that never echoes the submitted values."""
    error = _closest_cause(error)
    return {"location": format_location(error.absolute_path), "message": _message(error)}


def _closest_cause(error: ValidationError) -> ValidationError:
    """For "matches none of the alternatives", find the alternative that got furthest.

    Example: a folder whose third request has a bad URL fails both "request" and "folder".
    The useful error is the one deep inside the folder, not "'request' is a required property".
    """
    while error.validator in {"anyOf", "oneOf"} and error.context:
        deepest = max(len(cause.absolute_path) for cause in error.context)
        candidates = [cause for cause in error.context if len(cause.absolute_path) == deepest]
        no_alternative_got_further = deepest == len(error.absolute_path) and all(
            cause.validator in {"required", "type"} for cause in candidates
        )
        closest = best_match(candidates)
        if no_alternative_got_further or closest is None:
            break
        error = closest
    return error


def _message(error: ValidationError) -> str:
    validator, expected = error.validator, error.validator_value
    if validator == "required":
        return str(error.message)  # "'name' is a required property": names the field only
    if validator == "type":
        return _must_be_types(expected if isinstance(expected, list) else [expected])
    if validator == "enum" and isinstance(expected, list):
        return "must be one of " + ", ".join(json.dumps(option) for option in expected)
    if validator in {"anyOf", "oneOf"}:
        # The schema titles the alternatives for an entry of an "item" list "Items".
        is_item = isinstance(error.schema, dict) and error.schema.get("title") == "Items"
        if validator == "oneOf" and not error.context:  # more than one alternative matched
            return "must be either a request or a folder, not both" if is_item else _AMBIGUOUS
        if is_item:
            return _ITEM_SHAPE
        if all(cause.validator == "type" for cause in error.context):
            return _must_be_types([cause.validator_value for cause in error.context])
        return "does not match any allowed structure"
    return f'fails the "{validator}" rule of the Postman schema'


def format_location(path: Iterable[Any]) -> str:
    """Render a JSON path like ["item", 2, "request"] as item[2].request."""
    location = ""
    for part in path:
        if isinstance(part, int):
            location += f"[{part}]"
        elif location:
            location += f".{part}"
        else:
            location = str(part)
    return location or "(collection root)"


def _must_be_types(type_names: list[Any]) -> str:
    words = [_with_article(str(name)) for name in type_names]
    if len(words) > 1:
        return f"must be {', '.join(words[:-1])} or {words[-1]}"
    return f"must be {words[0]}"


def _with_article(type_name: str) -> str:
    if type_name == "null":
        return "null"
    return f"an {type_name}" if type_name[0] in "aeiou" else f"a {type_name}"


def _json_type(value: object) -> str:
    if isinstance(value, list):
        return "an array"
    if isinstance(value, str):
        return "a string"
    if isinstance(value, bool):
        return "a boolean"
    if isinstance(value, int | float):
        return "a number"
    return "null"
