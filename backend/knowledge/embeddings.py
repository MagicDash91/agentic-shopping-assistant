"""Embedding provider: hosted API by default, local sentence-transformers as
a cost-controlled fallback (PRD 8.3). Every embedding is zero-padded or
truncated to `VECTOR_DIM` before being returned, so the two providers share
one pgvector column width -- see the module docstring on
backend/db/models.py for why that's safe for cosine similarity.
"""
import logging
from functools import lru_cache

from backend.config import get_settings
from backend.db.models import VECTOR_DIM

logger = logging.getLogger(__name__)
settings = get_settings()


def _fit_dim(vector: list[float]) -> list[float]:
    if len(vector) == VECTOR_DIM:
        return vector
    if len(vector) > VECTOR_DIM:
        return vector[:VECTOR_DIM]
    return vector + [0.0] * (VECTOR_DIM - len(vector))


class HostedEmbeddings:
    """Wraps an OpenAI-compatible embeddings endpoint."""

    def __init__(self) -> None:
        from langchain_openai import OpenAIEmbeddings

        self._client = OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=settings.embedding_api_key or "unset",
        )

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._client.embed_documents(texts)
        return [_fit_dim(v) for v in vectors]

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class LocalEmbeddings:
    """sentence-transformers fallback -- no API key, no network call, used
    when EMBEDDING_PROVIDER=local or when the hosted call fails."""

    def __init__(self) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(settings.embedding_fallback_model)

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(texts, convert_to_numpy=True)
        return [_fit_dim(v.tolist()) for v in vectors]

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


@lru_cache
def _local_embedder() -> LocalEmbeddings:
    return LocalEmbeddings()


class Embedder:
    """Tries the configured provider; falls back to local embeddings on any
    error so ingestion/retrieval never hard-fails for lack of an API key."""

    def __init__(self) -> None:
        self._hosted: HostedEmbeddings | None = None
        if settings.embedding_provider == "hosted" and settings.embedding_api_key:
            try:
                self._hosted = HostedEmbeddings()
            except Exception:  # pragma: no cover - defensive, provider optional
                logger.warning("Hosted embeddings unavailable, using local fallback.", exc_info=True)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._hosted is not None:
            try:
                return self._hosted.embed(texts)
            except Exception:
                logger.warning("Hosted embedding call failed, falling back to local model.", exc_info=True)
        return _local_embedder().embed(texts)

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


@lru_cache
def get_embedder() -> Embedder:
    return Embedder()
