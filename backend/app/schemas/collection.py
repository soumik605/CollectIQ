import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.collection import Collection, ImportSource
from app.postman.models import ItemKind, RequestView
from app.services.collection_import_service import ImportedCollection


class PastedCollectionRequest(BaseModel):
    content: str


class CollectionSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    postman_id: str | None
    source: ImportSource
    source_filename: str | None
    request_count: int
    folder_count: int
    created_at: datetime  # when it was imported

    @classmethod
    def from_model(
        cls, collection: Collection, request_count: int, folder_count: int
    ) -> "CollectionSummary":
        return cls(
            id=collection.id,
            name=collection.name,
            description=collection.description,
            postman_id=collection.postman_id,
            source=collection.source,
            source_filename=collection.source_filename,
            request_count=request_count,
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


class RequestDetail(RequestView):
    """A request with everything it inherits. All values come from the stored collection."""

    id: uuid.UUID
    collection_id: uuid.UUID
    postman_id: str | None
    folders: list[str]  # names of the folders it is in, outermost first
