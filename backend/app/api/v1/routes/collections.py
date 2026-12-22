import uuid
from http import HTTPStatus

from fastapi import APIRouter, UploadFile

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.repositories.collection_repository import CollectionWithCounts
from app.schemas.collection import (
    ArchivedRequestSummary,
    CollectionImportResponse,
    CollectionItemSummary,
    CollectionSummary,
    PastedCollectionRequest,
    RequestDetail,
    RequestVersion,
    VersionAssignment,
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
    return [_summary(item) for item in found]


@router.get("/{collection_id}")
async def get_collection(
    collection_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> CollectionSummary:
    found = await collection_service.get_collection(session, user, collection_id)
    return _summary(found)


@router.get("/{collection_id}/items")
async def list_collection_items(
    collection_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> list[CollectionItemSummary]:
    """Every folder and request as a flat list. Build the tree from parent_id and position.

    Archived requests are left out; list them with `/archived`.
    """
    rows = await collection_service.list_items(session, user, collection_id)
    return [CollectionItemSummary.model_validate(row) for row in rows]


@router.get("/{collection_id}/archived")
async def list_archived_requests(
    collection_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> list[ArchivedRequestSummary]:
    """Archived requests, most recently archived first."""
    archived = await collection_service.list_archived(session, user, collection_id)
    return [ArchivedRequestSummary.from_archived(request) for request in archived]


@router.get("/{collection_id}/requests/{request_id}")
async def get_request(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestDetail:
    """One request: its fields, and the auth, scripts and variables it inherits."""
    found = await collection_service.get_request(session, user, collection_id, request_id)
    return _detail(found)


@router.post("/{collection_id}/requests/{request_id}/archive")
async def archive_request(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestDetail:
    """Hide the request from browsing and search. Its stored JSON is kept as it is."""
    found = await collection_service.archive_request(session, user, collection_id, request_id)
    return _detail(found)


@router.post("/{collection_id}/requests/{request_id}/restore")
async def restore_request(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestDetail:
    """Bring an archived request back."""
    found = await collection_service.restore_request(session, user, collection_id, request_id)
    return _detail(found)


@router.put("/{collection_id}/requests/{request_id}/version")
async def assign_request_version(
    collection_id: uuid.UUID,
    request_id: uuid.UUID,
    body: VersionAssignment,
    session: DbSession,
    user: CurrentUser,
) -> RequestDetail:
    """Correct the request's version, or mark it as unknown with `{"version": null}`."""
    found = await collection_service.assign_version(
        session, user, collection_id, request_id, body.version
    )
    return _detail(found)


@router.delete("/{collection_id}/requests/{request_id}/version")
async def reset_request_version(
    collection_id: uuid.UUID, request_id: uuid.UUID, session: DbSession, user: CurrentUser
) -> RequestDetail:
    """Drop the user's correction and use the detected version again."""
    found = await collection_service.reset_version(session, user, collection_id, request_id)
    return _detail(found)


def _summary(found: CollectionWithCounts) -> CollectionSummary:
    return CollectionSummary.from_model(
        found.collection, found.request_count, found.folder_count, found.archived_count
    )


def _detail(found: collection_service.RequestDetail) -> RequestDetail:
    return RequestDetail(
        **found.view.model_dump(),
        id=found.item.id,
        collection_id=found.item.collection_id,
        postman_id=found.item.postman_id,
        folders=[folder.name for folder in found.folders],
        version=RequestVersion.from_item(found.item),
        archived_at=found.item.archived_at,
    )
