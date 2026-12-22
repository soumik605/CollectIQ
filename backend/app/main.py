"""Application factory. Run with: uvicorn --factory app.main:create_app"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.clients.gemini import create_chat_models
from app.clients.runner import create_runner_client
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import DeclaredBodySizeMiddleware, RequestContextMiddleware
from app.core.request_id import REQUEST_ID_HEADER
from app.db.session import create_engine, create_session_factory
from app.rag.embeddings import SentenceTransformerEmbedder

API_PREFIX = "/api/v1"

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        app.state.session_factory = create_session_factory(engine)
        app.state.runner_client = create_runner_client(settings)
        # The embedding model loads on first use; Gemini is not called until someone chats.
        app.state.embedder = SentenceTransformerEmbedder(settings.embedding_model)
        app.state.chat_models = create_chat_models(settings)
        logger.info(
            "app_started",
            app_env=settings.app_env,
            gemini_configured=settings.gemini_api_key is not None,
        )
        try:
            yield
        finally:
            await app.state.runner_client.aclose()
            await engine.dispose()
            logger.info("app_stopped")

    # Pasted JSON is escaped inside a JSON body, so allow headroom over the import limit;
    # the import service checks the exact content size.
    max_body_bytes = 2 * settings.max_upload_size_bytes
    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )

    app.state.settings = settings

    # Middleware added last runs first: CORS wraps everything, including error responses.
    app.add_middleware(DeclaredBodySizeMiddleware, max_body_bytes=max_body_bytes)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
    )

    register_exception_handlers(app)
    # Stops bodies that grow too large while streaming in. It is set on the router, not the
    # app, so it runs inside our middleware and its 413 keeps our error format.
    app.include_router(api_router, prefix=API_PREFIX, max_body_size=max_body_bytes)
    return app
