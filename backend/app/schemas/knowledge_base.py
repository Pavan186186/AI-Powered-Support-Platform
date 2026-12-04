"""Pydantic v2 schemas for knowledge base retrieval and search responses."""

import uuid

from pydantic import BaseModel, ConfigDict


class KBSearchResult(BaseModel):
    """Single knowledge base chunk match returned by semantic vector retrieval."""

    model_config = ConfigDict(from_attributes=True)

    kb_id: uuid.UUID
    source: str
    content: str
    similarity_score: float
    title: str | None = None
    chunk_index: int | None = None


class KBSearchResponse(BaseModel):
    """Response payload for GET /api/v1/knowledge-base/search."""

    query: str
    top_k: int
    results: list[KBSearchResult]
