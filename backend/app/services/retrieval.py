"""RAG retrieval service using SQLAlchemy 2.0 and pgvector cosine distance."""

from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.knowledge_base import KnowledgeBaseArticle
from app.schemas.knowledge_base import KBSearchResult
from app.services.embeddings import EmbeddingService


def build_kb_search_statement(
    query_embedding: list[float],
    top_k: int = 3,
    service: str | None = None,
) -> Select[tuple[KnowledgeBaseArticle, float]]:
    """Build a SQLAlchemy 2.0 select statement ordering KB chunks by cosine distance."""
    distance_expr = KnowledgeBaseArticle.embedding.cosine_distance(
        query_embedding
    ).label("distance")

    stmt = select(KnowledgeBaseArticle, distance_expr)
    if service is not None:
        cleaned_service = service.strip()
        if cleaned_service:
            stmt = stmt.where(KnowledgeBaseArticle.service == cleaned_service)

    return stmt.order_by(distance_expr.asc()).limit(top_k)


def search_knowledge_base(
    db: Session,
    query: str,
    embedding_service: EmbeddingService,
    top_k: int = 3,
    service: str | None = None,
) -> list[KBSearchResult]:
    """Embed `query` and retrieve top-k matching knowledge base chunks."""
    query_embedding = embedding_service.embed_text(query)
    stmt = build_kb_search_statement(
        query_embedding=query_embedding,
        top_k=top_k,
        service=service,
    )
    rows = db.execute(stmt).all()

    results: list[KBSearchResult] = []
    for article, distance in rows:
        similarity = round(1.0 - float(distance), 6)
        results.append(
            KBSearchResult(
                kb_id=article.id,
                source=article.source,
                content=article.content,
                similarity_score=similarity,
                title=article.title,
                chunk_index=article.chunk_index,
            )
        )
    return results
