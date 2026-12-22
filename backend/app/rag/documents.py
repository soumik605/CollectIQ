"""Knowledge documents: short, redacted text about a collection, its folders and its requests.

These are what gets embedded and what Gemini reads. They are built from the stored JSON (the
source of truth) with the same parser the rest of the app uses, and every value passes through
`redaction` first, so no credential ever reaches the vector store or the model.

Each request gets one primary document (kind "api") with everything a question usually needs,
and detail documents ("api_detail") for long descriptions, scripts and saved examples. Folders
and the collection get their own documents for shared descriptions, auth and variables.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.postman.models import (
    Auth,
    Body,
    Example,
    KeyValue,
    RequestView,
    ResolvedAuth,
    Scope,
    ScopeLevel,
    Script,
    Variable,
)
from app.postman.parser import parse_collection, parse_item
from app.rag.redaction import redact_json_text, redact_text, redact_value

# Change this whenever the text below changes, so every stored document is rebuilt.
DOCUMENT_FORMAT = 1

# Documents are kept short so that retrieval picks precise pieces and prompts stay small.
CHUNK_CHARS = 1500
SHORT_DESCRIPTION_CHARS = 600
BODY_PREVIEW_CHARS = 1200
SCRIPT_CHARS = 1500
EXAMPLE_BODY_CHARS = 2000


class DocumentKind(StrEnum):
    COLLECTION = "collection"
    FOLDER = "folder"
    API = "api"
    API_DETAIL = "api_detail"


@dataclass(frozen=True, slots=True)
class PreparedDocument:
    kind: DocumentKind
    title: str
    content: str


@dataclass(frozen=True, slots=True)
class RequestVersionInfo:
    """What the app knows about a request's version, for the primary document."""

    value: str | None
    assigned: bool
    source: str | None


def source_hash(*parts: Any) -> str:
    """A fingerprint of what documents are built from; when it changes, they are rebuilt."""
    encoded = json.dumps([DOCUMENT_FORMAT, *parts], sort_keys=True, default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def collection_documents(collection_raw: dict[str, Any]) -> list[PreparedDocument]:
    collection = parse_collection({**collection_raw, "item": []})
    title = f"Collection: {collection.name}"
    lines = [title]
    description = (collection.description or "").strip()
    short, rest = _split_description(description)
    if short:
        lines += ["", "Description:", redact_text(short)]
    lines += _auth_lines(collection.auth, "Auth for the whole collection")
    lines += _variable_lines(collection.variables, "Collection variables")
    lines += _script_summary_lines(collection.scripts)
    documents = [PreparedDocument(DocumentKind.COLLECTION, title, "\n".join(lines))]
    documents += _chunks(DocumentKind.COLLECTION, f"{title} (description, continued)", rest)
    documents += _script_documents(DocumentKind.COLLECTION, title, collection.scripts)
    return documents


def folder_documents(folder_raw: dict[str, Any], path: Sequence[str]) -> list[PreparedDocument]:
    folder = parse_item(folder_raw)
    title = f"Folder: {' / '.join(path) or folder.name}"
    lines = [title]
    short, rest = _split_description((folder.description or "").strip())
    if short:
        lines += ["", "Description:", redact_text(short)]
    lines += _auth_lines(folder.auth, "Auth for requests in this folder")
    lines += _variable_lines(folder.variables, "Folder variables")
    lines += _script_summary_lines(folder.scripts)
    documents = [PreparedDocument(DocumentKind.FOLDER, title, "\n".join(lines))]
    documents += _chunks(DocumentKind.FOLDER, f"{title} (description, continued)", rest)
    documents += _script_documents(DocumentKind.FOLDER, title, folder.scripts)
    return documents


def api_documents(
    view: RequestView, folders: Sequence[str], version: RequestVersionInfo
) -> list[PreparedDocument]:
    """The primary document for a request, then its detail documents."""
    title = f"API: {view.name or '(unnamed request)'}"
    url = view.url
    lines = [title, f"Request: {view.method} {redact_text(url.raw) if url else '(no URL)'}"]
    if url:
        lines.append(f"Path: {url.path}")
    if folders:
        lines.append(f"Folder: {' / '.join(folders)}")
    lines.append(f"Version: {_version_text(version)}")

    short, rest = _split_description((view.description or "").strip())
    if short:
        lines += ["", "Description:", redact_text(short)]

    lines += _resolved_auth_lines(view.auth)
    if url:
        lines += _key_value_lines(url.query, "Query parameters")
        lines += _variable_lines(url.variables, "Path variables")
    lines += _key_value_lines(view.headers, "Headers")
    lines += _body_lines(view.body)
    lines += _scoped_script_summary(view)
    lines += _example_summary_lines(view.examples)

    documents = [PreparedDocument(DocumentKind.API, title, "\n".join(lines))]
    documents += _chunks(DocumentKind.API_DETAIL, f"{title}: description, continued", rest)
    documents += _full_body_documents(title, view.body)
    for script in view.scripts:
        documents += _script_documents(
            DocumentKind.API_DETAIL, f"{title}: {_script_kind(script)}", [script]
        )
    for example in view.examples:
        documents += _example_documents(title, example)
    return documents


# --- Sections -------------------------------------------------------------------------------


def _version_text(version: RequestVersionInfo) -> str:
    if version.value is None:
        return "unknown"
    if version.assigned:
        return f"{version.value} (set by a user)"
    where = {"url": "the URL path", "name": "the request name", "folder": "its folder name"}
    return f"{version.value} (detected from {where.get(version.source or '', 'the collection')})"


def _resolved_auth_lines(resolved: ResolvedAuth) -> list[str]:
    if resolved.auth is None or resolved.scope is None:
        return ["", "Auth: none is set on the request, its folders or the collection."]
    where = _scope_text(resolved.scope)
    if resolved.auth.type == "noauth":
        return ["", f"Auth: explicitly turned off ({where})."]
    return ["", f"Auth: {resolved.auth.type}, {where}.", *_auth_parameter_lines(resolved.auth)]


def _auth_lines(auth: Auth | None, heading: str) -> list[str]:
    if auth is None:
        return []
    if auth.type == "noauth":
        return ["", f"{heading}: none (explicitly turned off)."]
    return ["", f"{heading}: {auth.type}.", *_auth_parameter_lines(auth)]


def _auth_parameter_lines(auth: Auth) -> list[str]:
    # Auth values are always credentials: only placeholders survive redaction.
    return [
        f"- {parameter.key} = {redact_value(parameter.key, parameter.value, secret=True)}"
        for parameter in auth.parameters
        if parameter.key not in ("in", "addTokenTo", "headerPrefix")
    ]


def _scope_text(scope: Scope) -> str:
    if scope.level == ScopeLevel.REQUEST:
        return "set on the request itself"
    if scope.level == ScopeLevel.FOLDER:
        return f'inherited from folder "{scope.name}"'
    return f'inherited from the collection "{scope.name}"'


def _key_value_lines(rows: Sequence[KeyValue], heading: str) -> list[str]:
    if not rows:
        return []
    lines = ["", f"{heading}:"]
    for row in rows:
        lines.append(
            _field_line(row.key, redact_value(row.key, row.value), row.required, row.description)
            + (" (disabled)" if row.disabled else "")
        )
    return lines


def _variable_lines(variables: Sequence[Variable], heading: str) -> list[str]:
    if not variables:
        return []
    lines = ["", f"{heading}:"]
    for variable in variables:
        value = redact_value(variable.key, variable.value, secret=variable.type == "secret")
        lines.append(
            _field_line(variable.key, value, variable.required, variable.description)
            + (" (disabled)" if variable.disabled else "")
        )
    return lines


def _field_line(key: str | None, value: str, required: bool | None, description: str | None) -> str:
    line = f"- {key or '(no name)'}"
    if value:
        line += f" = {value}"
    if required is not None:
        line += " (required)" if required else " (optional)"
    if description:
        line += f": {redact_text(_one_line(description, 200))}"
    return line


def _body_lines(body: Body | None) -> list[str]:
    if body is None or body.mode is None:
        return ["", "Body: none."]
    if body.disabled:
        return ["", f"Body: {body.mode}, disabled."]
    if body.mode == "raw":
        language = body.language or "text"
        text = _redacted_body(body.raw or "", body.language)
        preview = _truncate(text, BODY_PREVIEW_CHARS)
        suffix = " (shortened; the full body is in a detail document)" if preview != text else ""
        return ["", f"Body ({language}){suffix}:", preview]
    if body.mode in ("urlencoded", "formdata"):
        lines = ["", f"Body ({body.mode} fields):"]
        for field in body.fields:
            is_file = field.type == "file"
            value = f"file {field.src}" if is_file else redact_value(field.key, field.value)
            lines.append(_field_line(field.key, value, field.required, field.description))
        return lines
    if body.mode == "graphql" and body.graphql:
        query = redact_text(str(body.graphql.get("query", "")))
        return ["", "Body (GraphQL query):", _truncate(query, BODY_PREVIEW_CHARS)]
    if body.mode == "file":
        return ["", f"Body: a file ({body.file_src or 'not chosen'})."]
    return ["", f"Body: {body.mode}."]


def _full_body_documents(title: str, body: Body | None) -> list[PreparedDocument]:
    if body is None or body.mode != "raw" or body.disabled:
        return []
    text = _redacted_body(body.raw or "", body.language)
    if len(text) <= BODY_PREVIEW_CHARS:
        return []
    return _chunks(DocumentKind.API_DETAIL, f"{title}: full request body", text)


def _redacted_body(text: str, language: str | None) -> str:
    return redact_json_text(text) if language == "json" else redact_text(text)


def _script_summary_lines(scripts: Sequence[Script]) -> list[str]:
    active = [script for script in scripts if not script.disabled and script.source.strip()]
    if not active:
        return []
    kinds = sorted({_script_kind(script) for script in active})
    return ["", f"Scripts: {', '.join(kinds)} (see the script documents)."]


def _scoped_script_summary(view: RequestView) -> list[str]:
    if not view.scripts:
        return []
    lines = ["", "Scripts that run, in order:"]
    for script in view.scripts:
        state = " (disabled)" if script.disabled else ""
        lines.append(f"- {_script_kind(script)} from {_scope_label(script.scope)}{state}")
    return lines


def _script_documents(
    kind: DocumentKind, title: str, scripts: Sequence[Script]
) -> list[PreparedDocument]:
    documents: list[PreparedDocument] = []
    for script in scripts:
        if script.disabled or not script.source.strip():
            continue
        source = _truncate(redact_text(script.source), SCRIPT_CHARS)
        heading = title if kind == DocumentKind.API_DETAIL else f"{title}: {_script_kind(script)}"
        documents.append(PreparedDocument(kind, heading, f"{heading}\n{source}"))
    return documents


def _script_kind(script: Script) -> str:
    return "pre-request script" if script.listen == "prerequest" else "test script"


def _scope_label(scope: Scope) -> str:
    if scope.level == ScopeLevel.REQUEST:
        return "the request"
    return f'{scope.level.value} "{scope.name}"'


def _example_summary_lines(examples: Sequence[Example]) -> list[str]:
    if not examples:
        return ["", "Saved example responses: none."]
    lines = ["", "Saved example responses:"]
    for example in examples:
        status = " ".join(str(part) for part in (example.code, example.status) if part)
        lines.append(f"- {example.name or '(unnamed)'}" + (f": {status}" if status else ""))
    return lines


def _example_documents(title: str, example: Example) -> list[PreparedDocument]:
    status = " ".join(str(part) for part in (example.code, example.status) if part)
    heading = f"{title}: example response {example.name or '(unnamed)'}"
    lines = [heading]
    if status:
        lines.append(f"Status: {status}")
    for header in example.headers:
        if header.key:
            lines.append(f"Header {header.key}: {redact_value(header.key, header.value)}")
    if example.body:
        body = redact_json_text(example.body)
        lines += ["Body:", _truncate(body, EXAMPLE_BODY_CHARS)]
    return [PreparedDocument(DocumentKind.API_DETAIL, heading, "\n".join(lines))]


# --- Text helpers -----------------------------------------------------------------------------


def _split_description(description: str) -> tuple[str, str]:
    """The first part of a description for the main document, and the rest for detail chunks."""
    if len(description) <= SHORT_DESCRIPTION_CHARS:
        return description, ""
    cut = description.rfind("\n", 0, SHORT_DESCRIPTION_CHARS)
    if cut < SHORT_DESCRIPTION_CHARS // 2:
        cut = description.rfind(" ", 0, SHORT_DESCRIPTION_CHARS)
    if cut <= 0:
        cut = SHORT_DESCRIPTION_CHARS
    return description[:cut].rstrip(), redact_text(description[cut:].strip())


def _chunks(kind: DocumentKind, title: str, text: str) -> list[PreparedDocument]:
    """Split text into pieces of at most CHUNK_CHARS, at line breaks where possible."""
    text = text.strip()
    documents: list[PreparedDocument] = []
    while text:
        piece = text[:CHUNK_CHARS]
        if len(text) > CHUNK_CHARS:
            cut = piece.rfind("\n")
            if cut > CHUNK_CHARS // 2:
                piece = piece[:cut]
        documents.append(PreparedDocument(kind, title, f"{title}\n{piece.strip()}"))
        text = text[len(piece) :].strip()
    return documents


def _truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit].rstrip() + "\n…"


def _one_line(text: str, limit: int) -> str:
    return _truncate(" ".join(text.split()), limit)
