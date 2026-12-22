import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.collection import ImportSource
from app.services.collection_import_service import ImportedCollection


class PastedCollectionRequest(BaseModel):
    content: str


class CollectionImportResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    postman_id: str | None
    source: ImportSource
    source_filename: str | None
    request_count: int
    folder_count: int
    warnings: list[str]
    created_at: datetime

    @classmethod
    def from_import(cls, imported: ImportedCollection) -> "CollectionImportResponse":
        collection = imported.collection
        return cls(
            id=collection.id,
            name=collection.name,
            description=imported.description,
            postman_id=collection.postman_id,
            source=collection.source,
            source_filename=collection.source_filename,
            request_count=imported.counts.requests,
            folder_count=imported.counts.folders,
            warnings=imported.warnings,
            created_at=collection.created_at,
        )
