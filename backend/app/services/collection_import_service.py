"""Import a Postman collection from an uploaded file or from pasted text.

The content is untrusted. It is fully checked before anything is written, and the write is a
single transaction, so a rejected import never changes existing data.
"""

import asyncio
import json
import time
import unicodedata
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, NoReturn

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AppError,
    ContentTooLargeError,
    InvalidCollectionError,
    InvalidFileError,
    InvalidJsonError,
)
from app.core.logging import get_logger
from app.models.collection import Collection, ImportSource
from app.models.user import User
from app.postman.models import ParsedCollection, ParsedItem
from app.postman.parser import parse_collection
from app.postman.validation import (
    ensure_supported_format,
    format_location,
    validate_against_schema,
)
from app.postman.versions import VersionCandidate, detect_versions
from app.repositories.collection_repository import CollectionRepository, NewCollectionItem

logger = get_logger(__name__)

MAX_FILENAME_LENGTH = 255


@dataclass(frozen=True)
class _PreparedImport:
    document: dict[str, Any]
    parsed: ParsedCollection
    collection_id: uuid.UUID
    items: list[NewCollectionItem]


@dataclass(frozen=True)
class ImportedCollection:
    collection: Collection
    request_count: int
    folder_count: int
    warnings: list[str]


async def import_from_file(
    session: AsyncSession, owner: User, content: bytes, filename: str | None
) -> ImportedCollection:
    safe_filename = sanitize_filename(filename)
    text = decode_text(content)
    return await _import(session, owner, text, ImportSource.FILE, safe_filename)


async def import_from_text(session: AsyncSession, owner: User, text: str) -> ImportedCollection:
    return await _import(session, owner, text, ImportSource.PASTE, filename=None)


def ensure_size_within_limit(size_bytes: int, max_bytes: int) -> None:
    if size_bytes > max_bytes:
        raise ContentTooLargeError(
            f"The collection is larger than the {max_bytes // (1024 * 1024)} MB import limit."
        )


def sanitize_filename(filename: str | None) -> str:
    """Keep only a safe, printable base name, and require the .json extension."""
    name = unicodedata.normalize("NFC", filename or "")
    name = PurePosixPath(name.replace("\\", "/")).name  # drop any directory part
    name = "".join(char for char in name if char.isprintable()).strip()

    stem, dot, extension = name.rpartition(".")
    if not dot or extension.lower() != "json" or not stem.strip():
        raise InvalidFileError("Only .json files can be imported.")
    max_stem_length = MAX_FILENAME_LENGTH - len(".json")
    return f"{stem[:max_stem_length]}.json"


def decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")  # also strips a byte order mark, if present
    except UnicodeDecodeError as exc:
        raise InvalidFileError(
            "The file is not UTF-8 text. Export the collection from Postman again.",
            details=[{"location": f"byte {exc.start}", "message": "invalid UTF-8"}],
        ) from None


def read_collection(text: str) -> dict[str, Any]:
    """Parse the JSON and validate it as a Postman v2.1 collection."""
    document = ensure_supported_format(parse_json(text))
    validate_against_schema(document)
    _ensure_has_name(document)
    if "\\u0000" in text:  # cheap test first; the full walk only runs when needed
        _ensure_no_null_characters(document)
    return document


def parse_json(text: str) -> object:
    if not text.strip():
        raise InvalidJsonError("The content is empty.")
    try:
        return json.loads(text, parse_constant=_reject_non_standard_number)
    except json.JSONDecodeError as exc:
        raise InvalidJsonError(
            "The content is not valid JSON.",
            details=[{"location": f"line {exc.lineno}, column {exc.colno}", "message": exc.msg}],
        ) from None
    except RecursionError:
        raise InvalidJsonError("The JSON is nested too deeply to import.") from None


def _reject_non_standard_number(name: str) -> NoReturn:
    # Python accepts NaN and Infinity, but they are not JSON and PostgreSQL rejects them.
    raise InvalidJsonError(f"The content is not valid JSON: {name} is not a JSON value.")


def _ensure_has_name(document: dict[str, Any]) -> None:
    name = document["info"]["name"]
    if not name.strip():
        raise InvalidCollectionError(
            "The collection has no name.",
            details=[{"location": "info.name", "message": "must not be empty"}],
        )


def _ensure_no_null_characters(document: dict[str, Any]) -> None:
    """PostgreSQL cannot store the \\u0000 character in JSON, so report where it is."""
    stack: list[tuple[Any, list[str | int]]] = [(document, [])]
    while stack:
        value, path = stack.pop()
        if isinstance(value, dict):
            for key, child in value.items():
                if "\x00" in key:
                    _raise_null_character(path)
                stack.append((child, [*path, key]))
        elif isinstance(value, list):
            stack.extend((child, [*path, index]) for index, child in enumerate(value))
        elif isinstance(value, str) and "\x00" in value:
            _raise_null_character(path)


def _raise_null_character(path: list[str | int]) -> NoReturn:
    raise InvalidCollectionError(
        "The collection contains a null character (\\u0000), which cannot be stored.",
        details=[{"location": format_location(path), "message": "remove the \\u0000 character"}],
    )


def _prepare_import(text: str) -> _PreparedImport:
    """Everything CPU-heavy, so it can run in a worker thread and keep the event loop free."""
    document = read_collection(text)
    parsed = parse_collection(document)
    collection_id = uuid.uuid4()
    return _PreparedImport(
        document=document,
        parsed=parsed,
        collection_id=collection_id,
        items=_new_items(collection_id, parsed.items),
    )


def _new_items(collection_id: uuid.UUID, items: list[ParsedItem]) -> list[NewCollectionItem]:
    """IDs are made here, rather than by the database, so each child can point at its parent."""
    ids = [uuid.uuid4() for _ in items]
    versions = detect_versions(
        [
            VersionCandidate(
                parent=item.parent,
                kind=item.kind,
                name=item.name,
                path=item.request.url.path if item.request and item.request.url else None,
            )
            for item in items
        ]
    )
    return [
        NewCollectionItem(
            id=ids[index],
            collection_id=collection_id,
            parent_id=None if item.parent is None else ids[item.parent],
            kind=item.kind,
            position=item.position,
            name=item.name,
            postman_id=item.postman_id,
            source_path=item.source_path,
            description=item.description,
            method=item.request.method if item.request else None,
            url=item.request.url.raw if item.request and item.request.url else None,
            path=item.request.url.path if item.request and item.request.url else None,
            raw=json.dumps(item.raw),
            detected_version=version.version if version else None,
            version_source=version.source if version else None,
            version_evidence=version.evidence if version else None,
        )
        for index, (item, version) in enumerate(zip(items, versions, strict=True))
    ]


def _warnings_for(parsed: ParsedCollection) -> list[str]:
    if parsed.request_count > 0:
        return []
    if parsed.folder_count > 0:
        return ["The collection has folders but no requests."]
    return ["The collection is empty: it has no folders or requests."]


async def _import(
    session: AsyncSession,
    owner: User,
    text: str,
    source: ImportSource,
    filename: str | None,
) -> ImportedCollection:
    started = time.perf_counter()
    size_bytes = len(text.encode())
    try:
        prepared = await asyncio.to_thread(_prepare_import, text)
    except AppError as exc:
        logger.info(
            "collection_import_rejected", source=source, reason=exc.code, size_bytes=size_bytes
        )
        raise

    parsed = prepared.parsed
    repository = CollectionRepository(session)
    collection = await repository.add(
        Collection(
            id=prepared.collection_id,
            user_id=owner.id,
            name=parsed.name,
            description=parsed.description,
            postman_id=parsed.postman_id,
            source=source,
            source_filename=filename,
            raw=parsed.raw,
            original_json=prepared.document,
        )
    )
    await repository.add_items(prepared.items)
    await session.commit()

    logger.info(
        "collection_imported",
        collection_id=collection.id,
        source=source,
        size_bytes=size_bytes,
        request_count=parsed.request_count,
        folder_count=parsed.folder_count,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return ImportedCollection(
        collection=collection,
        request_count=parsed.request_count,
        folder_count=parsed.folder_count,
        warnings=_warnings_for(parsed),
    )
