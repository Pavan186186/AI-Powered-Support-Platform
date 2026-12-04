"""Singleton embedding service backed by sentence-transformers all-MiniLM-L6-v2."""

from __future__ import annotations

import threading
from typing import Any, ClassVar

from app.core.config import get_settings


class EmbeddingService:
    """Thread-safe singleton wrapper around SentenceTransformer (384-dim L2-normalized)."""

    EMBEDDING_DIM: ClassVar[int] = 384
    _instance: ClassVar[EmbeddingService | None] = None
    _lock: ClassVar[threading.Lock] = threading.Lock()

    def __init__(
        self,
        model_name: str | None = None,
        model: Any | None = None,
    ) -> None:
        self._model_name: str = model_name or get_settings().embedding_model
        self._model: Any | None = model
        self._model_lock = threading.Lock()

    @classmethod
    def get_instance(cls) -> EmbeddingService:
        """Return the singleton EmbeddingService instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset the cached singleton instance (primarily for testing)."""
        with cls._lock:
            cls._instance = None

    def _get_model(self) -> Any:
        """Lazy-load SentenceTransformer once on first encoding call."""
        if self._model is None:
            with self._model_lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self._model_name)
        return self._model

    def embed_text(self, text: str) -> list[float]:
        """Generate a 384-dimensional L2-normalized embedding for a single text string."""
        cleaned = text.strip()
        if not cleaned:
            raise ValueError("Input text for embedding must not be empty.")
        return self.embed_batch([cleaned])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Generate 384-dimensional L2-normalized embeddings for a batch of texts."""
        if not texts:
            return []

        cleaned_texts: list[str] = []
        for idx, item in enumerate(texts):
            stripped = item.strip()
            if not stripped:
                raise ValueError(f"Input text at index {idx} must not be empty.")
            cleaned_texts.append(stripped)

        model = self._get_model()
        raw_vectors = model.encode(
            cleaned_texts,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )

        vectors: list[list[float]] = []
        for row in raw_vectors:
            vec = [float(val) for val in row.tolist()] if hasattr(row, "tolist") else [float(val) for val in row]
            if len(vec) != self.EMBEDDING_DIM:
                raise ValueError(
                    f"Expected {self.EMBEDDING_DIM}-dim embedding, got {len(vec)}."
                )
            vectors.append(vec)
        return vectors


def get_embedding_service() -> EmbeddingService:
    """FastAPI dependency returning the singleton EmbeddingService."""
    return EmbeddingService.get_instance()
