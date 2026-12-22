"""Turn a validated Postman v2.1 collection into the normalized models, and back again.

The input has passed schema validation, so its shape is known, but v2.1 allows several forms for
many fields: a URL may be a string or an object, a description a string or an object, headers a
list or a string. Each helper accepts every form the schema allows.
"""

import re
from collections.abc import Hashable, Iterable
from typing import Any, Protocol

from app.postman.models import (
    Auth,
    AuthParameter,
    Body,
    BodyField,
    Example,
    ItemKind,
    KeyValue,
    ParsedCollection,
    ParsedItem,
    RequestDetails,
    ResolvedAuth,
    Scope,
    Script,
    Url,
    Variable,
)
from app.postman.validation import format_location

JsonObject = dict[str, Any]

# (item JSON, parent index, position among siblings, JSON path)
_PendingItem = tuple[JsonObject, int | None, int, list[str | int]]

_URL_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")

# A description that starts with "Required" or "Optional", alone or in brackets: "(Required) ID".
_REQUIREMENT = re.compile(r"^\s*[(\[]?\s*(required|optional)\b", re.IGNORECASE)


def parse_collection(document: JsonObject) -> ParsedCollection:
    info = document["info"]
    return ParsedCollection(
        name=info["name"].strip(),
        postman_id=_optional_str(info.get("_postman_id")),
        description=description_text(info.get("description")),
        auth=parse_auth(document.get("auth")),
        variables=_variables(document.get("variable")),
        scripts=_scripts(document.get("event")),
        raw=_without_children(document),
        items=_flatten(document["item"]),
    )


def _flatten(root_items: list[JsonObject]) -> list[ParsedItem]:
    """List every folder and request, each parent before its children, in document order.

    Walks with an explicit stack rather than recursion, so a deep folder tree cannot hit
    Python's recursion limit.
    """
    items: list[ParsedItem] = []
    stack = _pending_children(root_items, parent=None, path=[])
    while stack:
        node, parent, position, path = stack.pop()
        item = parse_item(node, parent=parent, position=position, source_path=format_location(path))
        items.append(item)
        if item.kind is ItemKind.FOLDER:
            stack.extend(_pending_children(node["item"], parent=len(items) - 1, path=path))
    return items


def _pending_children(
    nodes: list[JsonObject], parent: int | None, path: list[str | int]
) -> list[_PendingItem]:
    # Reversed, so popping them off the stack visits them in document order.
    return [
        (node, parent, position, [*path, "item", position])
        for position, node in reversed(list(enumerate(nodes)))
    ]


def parse_item(
    node: JsonObject, *, parent: int | None = None, position: int = 0, source_path: str = ""
) -> ParsedItem:
    """Read one folder or request. A folder's child items, if present, are not read."""
    # Schema validation guarantees each item is either a request or a folder, never both.
    is_request = "request" in node
    request = node.get("request")
    request_object: JsonObject = request if isinstance(request, dict) else {}
    return ParsedItem(
        kind=ItemKind.REQUEST if is_request else ItemKind.FOLDER,
        parent=parent,
        position=position,
        name=_optional_str(node.get("name")) or "",
        postman_id=_optional_str(node.get("id")),
        source_path=source_path,
        # A request's description and auth live in its request object.
        description=description_text(request_object.get("description"))
        or description_text(node.get("description")),
        auth=parse_auth(request_object.get("auth") if is_request else node.get("auth")),
        variables=_variables(node.get("variable")),
        scripts=_scripts(node.get("event")),
        examples=_examples(node.get("response")) if is_request else [],
        request=parse_request(request) if is_request else None,
        raw=_without_children(node),
    )


def parse_request(request: Any) -> RequestDetails:
    if isinstance(request, str):  # a request may be just its URL
        return RequestDetails(method="GET", url=parse_url(request))
    method = request.get("method")
    return RequestDetails(
        method=method.strip().upper() if isinstance(method, str) and method.strip() else "GET",
        url=parse_url(request.get("url")),
        headers=parse_headers(request.get("header")),
        body=parse_body(request.get("body")),
    )


def parse_url(url: Any) -> Url | None:
    if isinstance(url, str):
        host, path, query_string = _split_raw_url(url)
        return Url(raw=url, host=host, path=path, query=_query_from_string(query_string))
    if not isinstance(url, dict):
        return None

    raw = _optional_str(url.get("raw"))
    if raw is None:
        raw = _compose_raw_url(url)
    raw_host, raw_path, raw_query = _split_raw_url(raw)
    query = url.get("query")
    return Url(
        raw=raw,
        host=_joined(url.get("host"), ".") or raw_host,
        path=_path_from_segments(url["path"]) if url.get("path") is not None else raw_path,
        query=(
            [_key_value(param) for param in query if isinstance(param, dict)]
            if isinstance(query, list)
            else _query_from_string(raw_query)
        ),
        variables=_variables(url.get("variable")),
    )


def _split_raw_url(raw: str) -> tuple[str | None, str, str]:
    """Split "{{baseUrl}}/customers?page=1" into host, path and query string."""
    address, _, query = raw.split("#", 1)[0].partition("?")
    address = _URL_SCHEME.sub("", address, count=1)
    if address.startswith("/"):
        return None, address, query
    host, _, path = address.partition("/")
    return host or None, f"/{path}", query


def _compose_raw_url(url: JsonObject) -> str:
    """Build the URL string from its parts, for URL objects that have no "raw"."""
    protocol = _optional_str(url.get("protocol"))
    raw = f"{protocol}://" if protocol else ""
    raw += _joined(url.get("host"), ".") or ""
    if url.get("port"):
        raw += f":{url['port']}"
    if url.get("path") is not None:
        raw += _path_from_segments(url["path"])
    query = url.get("query")
    if isinstance(query, list):
        pairs = [_query_pair(param) for param in query if isinstance(param, dict)]
        if pairs:
            raw += "?" + "&".join(pairs)
    return raw


def _query_pair(param: JsonObject) -> str:
    key = _optional_str(param.get("key")) or ""
    value = _optional_str(param.get("value"))
    return key if value is None else f"{key}={value}"


def _path_from_segments(path: Any) -> str:
    """Join path segments into "/customers/:id". Segments may be strings or {type, value}."""
    if isinstance(path, str):
        return "/" + path.lstrip("/")
    segments = [
        segment if isinstance(segment, str) else _optional_str(segment.get("value")) or ""
        for segment in path
        if isinstance(segment, str | dict)
    ]
    return "/" + "/".join(segments).lstrip("/")


def _query_from_string(query: str) -> list[KeyValue]:
    params = []
    for pair in query.split("&"):
        if pair:
            key, equals, value = pair.partition("=")
            params.append(KeyValue(key=key, value=value if equals else None))
    return params


def parse_headers(headers: Any) -> list[KeyValue]:
    """Headers come as a list of objects or "Key: value" strings, or as one multi-line string."""
    if isinstance(headers, str):
        headers = headers.splitlines()
    if not isinstance(headers, list):
        return []
    parsed = []
    for header in headers:
        if isinstance(header, dict):
            parsed.append(_key_value(header))
        elif isinstance(header, str) and header.strip():
            key, _, value = header.partition(":")
            parsed.append(KeyValue(key=key.strip(), value=value.strip()))
    return parsed


def parse_body(body: Any) -> Body | None:
    if not isinstance(body, dict):
        return None
    mode = _optional_str(body.get("mode"))
    fields = body.get(mode) if mode in ("urlencoded", "formdata") else None
    file = body.get("file")
    graphql = body.get("graphql")
    return Body(
        mode=mode,
        raw=_optional_str(body.get("raw")),
        language=_optional_str(_nested(body, "options", "raw", "language")),
        fields=[_body_field(field) for field in fields if isinstance(field, dict)]
        if isinstance(fields, list)
        else [],
        file_src=_optional_str(file.get("src")) if isinstance(file, dict) else None,
        graphql=graphql if isinstance(graphql, dict) else None,
        disabled=body.get("disabled") is True,
    )


def _body_field(field: JsonObject) -> BodyField:
    src = field.get("src")
    is_src_list = isinstance(src, list) and all(isinstance(part, str) for part in src)
    return BodyField(
        key=_optional_str(field.get("key")),
        value=_optional_str(field.get("value")),
        type=_optional_str(field.get("type")) or "text",
        src=src if isinstance(src, str) or is_src_list else None,
        content_type=_optional_str(field.get("contentType")),
        disabled=field.get("disabled") is True,
        description=description_text(field.get("description")),
        required=_requirement(field.get("description")),
    )


def parse_auth(auth: Any) -> Auth | None:
    """Read an auth setting. None means none is set here, so it is inherited."""
    if not isinstance(auth, dict) or not isinstance(auth.get("type"), str):
        return None
    auth_type: str = auth["type"]
    attributes = auth.get(auth_type)
    if isinstance(attributes, list):
        parameters = [
            AuthParameter(
                key=attribute["key"],
                value=attribute.get("value"),
                type=_optional_str(attribute.get("type")),
            )
            for attribute in attributes
            if isinstance(attribute, dict) and isinstance(attribute.get("key"), str)
        ]
    elif isinstance(attributes, dict):  # older exports use {"token": "..."}
        parameters = [AuthParameter(key=key, value=value) for key, value in attributes.items()]
    else:
        parameters = []
    return Auth(type=auth_type, parameters=parameters)


def resolve_auth(levels: Iterable[tuple[Scope, Auth | None]]) -> ResolvedAuth:
    """Find the auth a request uses: its own, else the nearest folder's, else the collection's.

    `levels` runs from the request up to the collection. Postman inherits only when a level
    sets nothing, so an explicit "noauth" stops the search.
    """
    for scope, auth in levels:
        if auth is not None:
            return ResolvedAuth(auth=auth, scope=scope)
    return ResolvedAuth(auth=None, scope=None)


def _requirement(description: Any) -> bool | None:
    """True or False only when the description says "Required" or "Optional" up front."""
    match = _REQUIREMENT.match(description_text(description) or "")
    return None if match is None else match.group(1).lower() == "required"


def description_text(description: Any) -> str | None:
    """A description is a string or an object with a "content" string. Blank counts as none."""
    if isinstance(description, dict):
        description = description.get("content")
    return description if isinstance(description, str) and description.strip() else None


def _variables(variables: Any) -> list[Variable]:
    if not isinstance(variables, list):
        return []
    return [
        Variable(
            key=_optional_str(variable.get("key")) or _optional_str(variable.get("id")),
            value=variable.get("value"),
            type=_optional_str(variable.get("type")),
            disabled=variable.get("disabled") is True,
            description=description_text(variable.get("description")),
            required=_requirement(variable.get("description")),
        )
        for variable in variables
        if isinstance(variable, dict)
    ]


def _scripts(events: Any) -> list[Script]:
    if not isinstance(events, list):
        return []
    scripts = []
    for event in events:
        script = event.get("script") if isinstance(event, dict) else None
        if not isinstance(script, dict) or not isinstance(event.get("listen"), str):
            continue
        lines = script.get("exec")
        if isinstance(lines, list):
            source = "\n".join(line for line in lines if isinstance(line, str))
        else:
            source = lines if isinstance(lines, str) else ""
        scripts.append(
            Script(listen=event["listen"], source=source, disabled=event.get("disabled") is True)
        )
    return scripts


def _examples(responses: Any) -> list[Example]:
    if not isinstance(responses, list):
        return []
    return [
        Example(
            name=_optional_str(response.get("name")),
            status=_optional_str(response.get("status")),
            code=_optional_int(response.get("code")),
            headers=parse_headers(response.get("header")),
            body=_optional_str(response.get("body")),
        )
        for response in responses
        if isinstance(response, dict)
    ]


def _key_value(entry: JsonObject) -> KeyValue:
    return KeyValue(
        key=_optional_str(entry.get("key")),
        value=_optional_str(entry.get("value")),
        disabled=entry.get("disabled") is True,
        description=description_text(entry.get("description")),
        required=_requirement(entry.get("description")),
    )


def _without_children(node: JsonObject) -> JsonObject:
    return {key: value for key, value in node.items() if key != "item"}


def _joined(value: Any, separator: str) -> str | None:
    """A host may be a string or a list of its parts."""
    if isinstance(value, list):
        return separator.join(part for part in value if isinstance(part, str)) or None
    return _optional_str(value)


def _nested(value: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def _optional_str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _optional_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


class StoredItem(Protocol):
    """What `assemble_collection` needs from a stored folder or request."""

    @property
    def id(self) -> Hashable: ...
    @property
    def parent_id(self) -> Hashable | None: ...
    @property
    def kind(self) -> str: ...
    @property
    def position(self) -> int: ...
    @property
    def raw(self) -> JsonObject: ...


def assemble_collection(root: JsonObject, items: Iterable[StoredItem]) -> JsonObject:
    """Rebuild the collection JSON from its own JSON and its items: the reverse of parsing."""
    ordered = sorted(items, key=lambda item: item.position)
    nodes: dict[Hashable, JsonObject] = {}
    for item in ordered:
        node = dict(item.raw)
        if item.kind == ItemKind.FOLDER:
            node["item"] = []
        nodes[item.id] = node

    document = {**root, "item": []}
    for item in ordered:
        siblings = document["item"] if item.parent_id is None else nodes[item.parent_id]["item"]
        siblings.append(nodes[item.id])
    return document
