import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.models.collection import Collection, ImportSource
from app.models.collection_item import CollectionItem
from app.postman.models import ItemKind, RequestView
from app.postman.versions import MAX_VERSION_LENGTH, VersionSource
from app.services.collection_import_service import ImportedCollection
from app.services.collection_service import ArchivedRequest


class PastedCollectionRequest(BaseModel):
    content: str


class CollectionSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    postman_id: str | None
    source: ImportSource
    source_filename: str | None
    request_count: int  # not counting archived requests
    archived_count: int
    folder_count: int
    created_at: datetime  # when it was imported

    @classmethod
    def from_model(
        cls,
        collection: Collection,
        request_count: int,
        folder_count: int,
        archived_count: int = 0,
    ) -> "CollectionSummary":
        return cls(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            postman_id=collection.postman_id,
            source=collection.source,
            source_filename=collection.source_filename,
            request_count=request_count,
            archived_count=archived_count,
            folder_count=folder_count,
            created_at=collection.created_at,
        )


class CollectionImportResponse(CollectionSummary):
    warnings: list[str]

    @classmethod
    def from_import(cls, imported: ImportedCollection) -> "CollectionImportResponse":
        summary = CollectionSummary.from_model(
            imported.collection, imported.request_count, imported.folder_count
        )
        return cls(**summary.model_dump(), warnings=imported.warnings)


class CollectionItemSummary(BaseModel):
    """One folder or request in the collection tree. Kept small: large collections list all."""

    id: uuid.UUID
    parent_id: uuid.UUID | None
    kind: ItemKind
    position: int
    name: str
    method: str | None
    path: str | None
    version: str | None  # requests only; None when unknown


class ArchivedRequestSummary(BaseModel):
    id: uuid.UUID
    name: str
    method: str
    path: str | None
    version: str | None
    folders: list[str]  # names of the folders it is in, outermost first
    archived_at: datetime

    @classmethod
    def from_archived(cls, archived: ArchivedRequest) -> "ArchivedRequestSummary":
        return cls(**archived.row, folders=archived.folders)


class RequestVersion(BaseModel):
    """The version in effect, and the evidence for it, so the UI can explain it."""

    value: str | None  # None: unknown
    assigned: bool  # True when a user set `value` (possibly to unknown)
    detected: str | None
    source: VersionSource | None  # where `detected` was found
    evidence: str | None  # the path segment, request name or folder name it was found in

    @classmethod
    def from_item(cls, item: CollectionItem) -> "RequestVersion":
        return cls(
            value=item.version,
            assigned=item.version_assigned,
            detected=item.detected_version,
            source=VersionSource(item.version_source) if item.version_source else None,
            evidence=item.version_evidence,
        )


class RequestDetail(RequestView):
    """A request with everything it inherits. All values come from the stored collection."""

    id: uuid.UUID
    collection_id: uuid.UUID
    postman_id: str | None
    folders: list[str]  # names of the folders it is in, outermost first
    version: RequestVersion
    archived_at: datetime | None


VersionLabel = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=MAX_VERSION_LENGTH,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    ),
]


class VersionAssignment(BaseModel):
    """A user's correction: a label such as "v2" or "beta", or null to mark it unknown."""

    version: VersionLabel | None
