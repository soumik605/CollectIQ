from http import HTTPStatus

from fastapi import APIRouter, UploadFile

from app.api.deps import AppSettings, CurrentUser, DbSession
from app.schemas.collection import CollectionImportResponse, PastedCollectionRequest
from app.services import collection_import_service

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
