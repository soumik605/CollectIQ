"""The normalized view of a Postman v2.1 collection.

These models are read from the collection's JSON, which stays the source of truth: anything not
modelled here (for example `protocolProfileBehavior`) is kept in each item's raw JSON.
"""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict


class ItemKind(StrEnum):
    FOLDER = "folder"
    REQUEST = "request"


class ScopeLevel(StrEnum):
    """Where a setting such as auth, a script or a variable is defined."""

    REQUEST = "request"
    FOLDER = "folder"
    COLLECTION = "collection"


class Model(BaseModel):
    model_config = ConfigDict(frozen=True)


class Scope(Model):
    level: ScopeLevel
    name: str  # the collection, folder or request's name


class KeyValue(Model):
    """A header or query parameter. Postman allows a null key or value in query parameters."""

    key: str | None
    value: str | None
    disabled: bool = False
    description: str | None = None
    # Only set when the description says so, e.g. "(Required) ..." or "Optional": never guessed.
    required: bool | None = None


class Variable(Model):
    """A collection, folder or path variable. Its value may be any JSON value."""

    key: str | None
    value: Any = None
    type: str | None = None
    disabled: bool = False
    description: str | None = None
    required: bool | None = None  # as for KeyValue


class AuthParameter(Model):
    key: str
    value: Any = None
    type: str | None = None


class Auth(Model):
    """An auth setting, such as bearer or apikey. Type "noauth" explicitly turns auth off."""

    type: str
    parameters: list[AuthParameter] = []


class ResolvedAuth(Model):
    """The auth a request actually uses, and where it is set. Both are None when nothing sets it."""

    auth: Auth | None
    scope: Scope | None


class Script(Model):
    listen: str  # "prerequest" or "test"
    source: str
    disabled: bool = False


class BodyField(Model):
    """A urlencoded or form-data field. Form-data fields of type "file" use `src`."""

    key: str | None
    value: str | None = None
    type: str = "text"
    src: str | list[str] | None = None
    content_type: str | None = None
    disabled: bool = False
    description: str | None = None
    required: bool | None = None  # as for KeyValue


class Body(Model):
    mode: str | None  # raw, urlencoded, formdata, file or graphql
    raw: str | None = None
    language: str | None = None  # options.raw.language, e.g. "json"
    fields: list[BodyField] = []
    file_src: str | None = None
    graphql: dict[str, Any] | None = None
    disabled: bool = False


class Url(Model):
    raw: str  # as written, with {{variables}} left in place
    host: str | None
    path: str  # e.g. "/customers/:id"; "/" when there is none
    query: list[KeyValue] = []
    variables: list[Variable] = []


class Example(Model):
    """A saved response."""

    name: str | None
    status: str | None
    code: int | None
    headers: list[KeyValue] = []
    body: str | None = None


class RequestDetails(Model):
    method: str
    url: Url | None
    headers: list[KeyValue] = []
    body: Body | None = None


class ParsedItem(Model):
    """A folder or request, flattened. Items are listed parents first, in document order."""

    kind: ItemKind
    parent: int | None  # index of the parent folder in ParsedCollection.items; None at the root
    position: int  # order among its siblings
    name: str
    postman_id: str | None
    source_path: str  # where it is in the imported JSON, e.g. "item[0].item[2]"
    description: str | None
    auth: Auth | None  # set on this item (for a request, in its request object); None: inherited
    variables: list[Variable] = []
    scripts: list[Script] = []
    examples: list[Example] = []
    request: RequestDetails | None = None
    raw: dict[str, Any]  # the item's JSON without its child items


class ParsedCollection(Model):
    name: str
    postman_id: str | None
    description: str | None
    auth: Auth | None
    variables: list[Variable] = []
    scripts: list[Script] = []
    raw: dict[str, Any]  # the collection's JSON without its items
    items: list[ParsedItem]

    @property
    def request_count(self) -> int:
        return sum(item.kind is ItemKind.REQUEST for item in self.items)

    @property
    def folder_count(self) -> int:
        return sum(item.kind is ItemKind.FOLDER for item in self.items)


class ScopedScript(Script):
    scope: Scope


class ScopedVariable(Variable):
    scope: Scope
    # A nearer folder or the request defines the same key, so this value is not the one used.
    overridden: bool = False


class RequestView(Model):
    """Everything about one request, with what it inherits from its folders and collection."""

    name: str
    description: str | None
    method: str
    url: Url | None
    headers: list[KeyValue] = []
    body: Body | None = None
    auth: ResolvedAuth
    # In the order Postman runs them: collection, then outer to inner folders, then the request.
    scripts: list[ScopedScript] = []
    examples: list[Example] = []
    # Variables defined in the collection, its folders and the request, outermost first.
    variables: list[ScopedVariable] = []
