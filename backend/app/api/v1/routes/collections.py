import uuid
from http import HTTPStatus

from fastapi import APIRouter, UploadFile

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.schemas.collection import (
    CollectionImportResponse,
    CollectionItemSummary,
    CollectionSummary,
    PastedCollectionRequest,
    RequestOverview,
)
from app.services import collection_import_service, collection_service

router = APIRouter(prefix="/collections", tags=["collections"])

READ_CHUNK_BYTES = 1024 * 1024


async def read_upload(file: UploadFile, max_bytes: int) -> bytes:
    """Read the upload in chunks, stopping as soon as it goes over the limit."""
    chunks: list[bytes] = []
    size = 0
    while chunk := await file.read(READ_CHUNK_BYTES):
        size += len(chunk)
        collection_import_service.ensure_size_within_limit(size, max_bytes)
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/import/file", status_code=HTTPStatus.CREATED)
async def import_collection_file(
    file: UploadFile, session: DbSession, user: CurrentUser, settings: AppSettings
) -> CollectionImportResponse:
    """Import a Postman Collection v2.1 .json file (multipart form field "file")."""
    content = await read_upload(file, settings.max_upload_size_bytes)
    imported = await collection_import_service.import_from_file(
        session, user, content, file.filename
    )
    return CollectionImportResponse.from_import(imported)


@router.post("/import/text", status_code=HTTPStatus.CREATED)
async def import_collection_text(
    body: PastedCollectionRequest, session: DbSession, user: CurrentUser, settings: AppSettings
) -> CollectionImportResponse:
    """Import Postman Collection v2.1 JSON pasted as text."""
    collection_import_service.ensure_size_within_limit(
        len(body.content.encode()), settings.max_upload_size_bytes
    )
    imported = await collection_import_service.import_from_text(session, user, body.content)
    return CollectionImportResponse.from_import(imported)


@router.get("")
async def list_collections(session: DbSession, user: CurrentUser) -> list[CollectionSummary]:
    """The user's collections, newest first."""
    found = await collection_service.list_collections(session, user)
    return [
        CollectionSummary.from_model(item.collection, item.request_count, item.folder_count)
        for item in found
    ]


@router.get("/{collection_id}")
async def get_collection(
    collection_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> CollectionSummary:
    found = await collection_service.get_collection(session, user, collection_id)
    return CollectionSummary.from_model(found.collection, found.request_count, found.folder_count)


@router.get("/{collection_id}/items")
async def list_collection_items(
    collection_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> list[CollectionItemSummary]:
    """Every folder and request as a flat list. Build the tree from parent_id and position."""
    rows = await collection_service.list_items(session, user, collection_id)
    return [CollectionItemSummary.model_validate(row) for row in rows]


@router.get("/{collection_id}/requests/{request_id}")
async def get_request(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestOverview:
    item, folders = await collection_service.get_request(session, user, collection_id, request_id)
    return RequestOverview(
        id=item.id,
        collection_id=item.collection_id,
        name=item.name,
        method=item.method or "",  # never empty: the database requires a method on requests
        url=item.url,
        path=item.path,
        description=item.description,
        postman_id=item.postman_id,
        folders=folders,
    )
