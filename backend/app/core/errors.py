"""Application errors and the handlers that turn every error into the same JSON shape."""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_id import REQUEST_ID_HEADER, get_request_id
from app.schemas.error import ErrorBody, ErrorResponse


class AppError(Exception):
    """Base class for errors that services raise deliberately."""

    status_code: int = HTTPStatus.INTERNAL_SERVER_ERROR
    code: str = "internal_error"

    def __init__(self, message: str, details: list[dict[str, Any]] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFoundError(AppError):
    status_code = HTTPStatus.NOT_FOUND
    code = "not_found"


class ConfigurationError(AppError):
    """The app is running but its setup is incomplete, for example migrations were not run."""

    code = "configuration_error"


class ContentTooLargeError(AppError):
    status_code = HTTPStatus.CONTENT_TOO_LARGE
    code = "content_too_large"


# Collection import errors. Each `details` entry is {"location": ..., "message": ...}.


class InvalidFileError(AppError):
    """The upload is not something we can read: wrong file type or not UTF-8 text."""

    status_code = HTTPStatus.UNPROCESSABLE_CONTENT
    code = "invalid_file"


class InvalidJsonError(AppError):
    status_code = HTTPStatus.UNPROCESSABLE_CONTENT
    code = "invalid_json"


class UnsupportedFormatError(AppError):
    """Valid JSON, but not a Postman Collection v2.1 (e.g. OpenAPI or a v2.0 export)."""

    status_code = HTTPStatus.UNPROCESSABLE_CONTENT
    code = "unsupported_format"


class InvalidCollectionError(AppError):
    """Claims to be Postman Collection v2.1 but does not match its schema."""

    status_code = HTTPStatus.UNPROCESSABLE_CONTENT
    code = "invalid_collection"


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    request_id = get_request_id()
    body = ErrorResponse(
        error=ErrorBody(code=code, message=message, details=details, request_id=request_id)
    )
    headers = {REQUEST_ID_HEADER: request_id} if request_id else None
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(exclude_none=True),
        headers=headers,
    )


def internal_error_response() -> JSONResponse:
    return error_response(
        HTTPStatus.INTERNAL_SERVER_ERROR, "internal_error", "An unexpected error occurred."
    )


def _status_code_name(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase.lower().replace(" ", "_")
    except ValueError:
        return "http_error"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error_response(exc.status_code, _status_code_name(exc.status_code), str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Leave out the submitted input so secrets in a request body are never echoed back.
        details = [
            {"location": list(error["loc"]), "message": error["msg"], "type": error["type"]}
            for error in exc.errors()
        ]
        return error_response(
            HTTPStatus.UNPROCESSABLE_CONTENT,
            "validation_error",
            "The request is not valid.",
            details,
        )
