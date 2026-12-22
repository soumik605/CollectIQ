"""Put together everything about one request, including what it inherits from above."""

from collections.abc import Sequence
from typing import Any

from app.postman.models import (
    ParsedCollection,
    ParsedItem,
    RequestView,
    Scope,
    ScopedScript,
    ScopedVariable,
    ScopeLevel,
)
from app.postman.parser import parse_collection, parse_item, resolve_auth

JsonObject = dict[str, Any]

# A level of the hierarchy, and what is set there.
_Level = tuple[Scope, ParsedCollection | ParsedItem]


def describe_request(
    collection_root: JsonObject, folders: Sequence[JsonObject], request: JsonObject
) -> RequestView:
    """Describe a request from the stored JSON of its collection, its folders and itself.

    `collection_root` is the collection's JSON without its items. `folders` are the folders the
    request is in, outermost first, each without its child items.
    """
    # The stored root JSON has no items; parse it as a collection with none.
    collection = parse_collection({**collection_root, "item": []})
    item = parse_item(request)
    if item.request is None:
        raise ValueError("Only a request can be described, not a folder.")

    levels: list[_Level] = [
        (Scope(level=ScopeLevel.COLLECTION, name=collection.name), collection),
        *(
            (Scope(level=ScopeLevel.FOLDER, name=folder.name), folder)
            for folder in map(parse_item, folders)
        ),
        (Scope(level=ScopeLevel.REQUEST, name=item.name), item),
    ]
    return RequestView(
        name=item.name,
        description=item.description,
        method=item.request.method,
        url=item.request.url,
        headers=item.request.headers,
        body=item.request.body,
        auth=resolve_auth((scope, settings.auth) for scope, settings in reversed(levels)),
        scripts=[
            ScopedScript(**script.model_dump(), scope=scope)
            for scope, settings in levels
            for script in settings.scripts
        ],
        examples=item.examples,
        variables=_scoped_variables(levels),
    )


def _scoped_variables(levels: list[_Level]) -> list[ScopedVariable]:
    """Every variable, outermost first, marked when a nearer level defines the same key."""
    variables: list[ScopedVariable] = []
    for index, (scope, settings) in enumerate(levels):
        defined_nearer = {
            variable.key
            for _, nearer in levels[index + 1 :]
            for variable in nearer.variables
            if not variable.disabled
        }
        variables.extend(
            ScopedVariable(
                **variable.model_dump(),
                scope=scope,
                overridden=variable.key in defined_nearer,
            )
            for variable in settings.variables
        )
    return variables
