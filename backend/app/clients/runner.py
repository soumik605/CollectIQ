"""HTTP client for the runner service."""

import httpx2 as httpx

from app.core.config import Settings
from app.core.request_id import REQUEST_ID_HEADER, get_request_id


async def _forward_request_id(request: httpx.Request) -> None:
    # Lets one request be followed across backend and runner logs.
    request_id = get_request_id()
    if request_id:
        request.headers[REQUEST_ID_HEADER] = request_id


def create_runner_client(
    settings: Settings, transport: httpx.AsyncBaseTransport | None = None
) -> httpx.AsyncClient:
    """Create the shared runner client. Tests pass a transport to fake the runner."""
    return httpx.AsyncClient(
        base_url=str(settings.runner_url),
        timeout=settings.runner_timeout_seconds,
        event_hooks={"request": [_forward_request_id]},
        transport=transport,
    )
