"""Knowledge base search router for API v1."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.knowledge_base import KBSearchResponse
from app.services.embeddings import EmbeddingService, get_embedding_service
from app.services.retrieval import search_knowledge_base

router = APIRouter(prefix="/knowledge-base", tags=["knowledge-base"])


@router.get("/search", response_model=KBSearchResponse)
def search_knowledge_base_endpoint(
    q: str = Query(..., min_length=1, description="Natural-language incident query"),
    top_k: int = Query(default=3, ge=1, le=20),
    service: str | None = Query(default=None),
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> KBSearchResponse:
    """Search knowledge base chunks semantically using pgvector cosine similarity."""
    results = search_knowledge_base(
        db=db,
        query=q,
        embedding_service=embedding_service,
        top_k=top_k,
        service=service,
    )
    return KBSearchResponse(query=q, top_k=top_k, results=results)
