import time
from http import HTTPStatus

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.core.errors import error_response, internal_error_response
from app.core.logging import get_logger
from app.core.request_id import REQUEST_ID_HEADER, request_id_var, resolve_request_id

logger = get_logger(__name__)


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns a request ID, logs each request, and turns unexpected exceptions into a 500."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))
        # Each request runs in its own task, so this value never leaks into other requests.
        request_id_var.set(request_id)
        started = time.perf_counter()

        try:
            response = await call_next(request)
        except Exception:
            logger.exception("unhandled_error", method=request.method, path=request.url.path)
            response = internal_error_response()

        response.headers[REQUEST_ID_HEADER] = request_id
        logger.info(
            "request_finished",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return response


class DeclaredBodySizeMiddleware(BaseHTTPMiddleware):
    """Rejects a request whose Content-Length is over the limit before any of it is read.

    FastAPI's `max_body_size` stops bodies that grow too large while streaming, but answers an
    oversized Content-Length in plain text; checking it here first keeps our error format.
    """

    def __init__(self, app: ASGIApp, max_body_bytes: int) -> None:
        super().__init__(app)
        self.max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > self.max_body_bytes:
            return error_response(
                HTTPStatus.CONTENT_TOO_LARGE, "content_too_large", "The request body is too large."
            )
        return await call_next(request)
