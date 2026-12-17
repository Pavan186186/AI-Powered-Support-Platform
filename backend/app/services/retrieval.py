"""RAG retrieval service using SQLAlchemy 2.0 and pgvector cosine distance."""

from __future__ import annotations

import uuid

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.knowledge_base import KnowledgeBaseArticle
from app.models.log import Log
from app.schemas.knowledge_base import KBSearchResult
from app.schemas.log import LogSearchResult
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


def build_log_search_statement(
    query_embedding: list[float],
    ticket_id: uuid.UUID,
    top_k: int = 5,
) -> Select[tuple[Log, float]]:
    """Order a ticket's embedded logs by cosine distance to the query."""
    distance_expr = Log.embedding.cosine_distance(query_embedding).label("distance")
    return (
        select(Log, distance_expr)
        .where(Log.ticket_id == ticket_id)
        .where(Log.embedding.is_not(None))
        .order_by(distance_expr.asc())
        .limit(top_k)
    )


def search_ticket_logs(
    db: Session,
    query: str,
    embedding_service: EmbeddingService,
    ticket_id: uuid.UUID,
    top_k: int = 5,
) -> list[LogSearchResult]:
    """Embed `query` and retrieve the closest ERROR or FATAL logs for one ticket."""
    query_embedding = embedding_service.embed_text(query)
    stmt = build_log_search_statement(
        query_embedding=query_embedding,
        ticket_id=ticket_id,
        top_k=top_k,
    )
    rows = db.execute(stmt).all()

    results: list[LogSearchResult] = []
    for log, distance in rows:
        results.append(
            LogSearchResult(
                log_id=log.id,
                level=log.level,
                service=log.service,
                message=log.message,
                error_code=log.error_code,
                stack_trace=log.stack_trace,
                similarity_score=round(1.0 - float(distance), 6),
            )
        )
    return results
