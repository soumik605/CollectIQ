"""Local embeddings with Sentence Transformers, so indexing uses no Gemini quota and no text
leaves the machine to be embedded."""

import asyncio
import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from app.core.errors import EmbeddingError
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

# The size of knowledge_documents.embedding. all-MiniLM-L6-v2 produces 384 values.
EMBEDDING_DIMENSIONS = 384

logger = get_logger(__name__)


class Embedder(Protocol):
    """Turns texts into unit-length vectors; tests use a fake one."""

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class SentenceTransformerEmbedder:
    """Loads the model on first use (it is downloaded once, about 90 MB) and keeps it."""

    def __init__(self, model_name: str) -> None:
        self._model_name = model_name
        self._model: SentenceTransformer | None = None
        self._lock = threading.Lock()

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        # Encoding is CPU-bound: run it in a worker thread so other requests keep being served.
        return await asyncio.to_thread(self._encode, list(texts))

    def _encode(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return [vector.tolist() for vector in vectors]

    def _load(self) -> "SentenceTransformer":
        with self._lock:
            if self._model is None:
                self._model = self._create_model()
            return self._model

    def _create_model(self) -> "SentenceTransformer":
        # Imported here: loading PyTorch takes seconds, and most requests never need it.
        from sentence_transformers import SentenceTransformer

        try:
            model = SentenceTransformer(self._model_name)
        except Exception as exc:
            logger.exception("embedding_model_load_failed", model=self._model_name)
            raise EmbeddingError(
                "The embedding model could not be loaded. The first use downloads it, "
                "so check the internet connection and EMBEDDING_MODEL."
            ) from exc
        dimensions = model.get_sentence_embedding_dimension()
        if dimensions != EMBEDDING_DIMENSIONS:
            raise EmbeddingError(
                f"EMBEDDING_MODEL produces {dimensions} values per text, but the database "
                f"stores {EMBEDDING_DIMENSIONS}. Use a {EMBEDDING_DIMENSIONS}-dimension model."
            )
        logger.info("embedding_model_loaded", model=self._model_name)
        return model
