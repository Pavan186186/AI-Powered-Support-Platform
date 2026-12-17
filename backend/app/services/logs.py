"""Attach and list standard JSON application logs for a ticket."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.log import Log
from app.schemas.log import LogCreate
from app.services.embeddings import EmbeddingService

ERROR_LOG_LEVELS: frozenset[str] = frozenset({"ERROR", "FATAL"})


def log_embedding_text(message: str, stack_trace: str | None) -> str:
    """Text embedded for an error log."""
    if stack_trace:
        return f"{message.strip()}\n{stack_trace.strip()}"
    return message.strip()


def embed_log(payload: LogCreate, embedding_service: EmbeddingService) -> list[float] | None:
    """Embed ERROR and FATAL logs. Other levels stay unembedded."""
    if payload.level not in ERROR_LOG_LEVELS:
        return None
    return embedding_service.embed_text(
        log_embedding_text(payload.message, payload.stack_trace)
    )


def add_logs(
    db: Session,
    ticket_id: uuid.UUID,
    payloads: list[LogCreate],
    embedding_service: EmbeddingService,
) -> list[Log]:
    """Persist logs for a ticket that is already known to exist."""
    created: list[Log] = []
    now = datetime.now(timezone.utc)
    for payload in payloads:
        log = Log(
            ticket_id=ticket_id,
            timestamp=payload.timestamp,
            level=payload.level,
            service=payload.service,
            error_code=payload.error_code,
            message=payload.message,
            stack_trace=payload.stack_trace,
            embedding=embed_log(payload, embedding_service),
            created_at=now,
        )
        db.add(log)
        created.append(log)
    db.commit()
    for log in created:
        db.refresh(log)
    return created


def list_logs(
    db: Session,
    ticket_id: uuid.UUID,
    *,
    level: str | None = None,
    service: str | None = None,
) -> list[Log]:
    """List a ticket's logs in timestamp order."""
    stmt = select(Log).where(Log.ticket_id == ticket_id)
    if level:
        stmt = stmt.where(Log.level == level.strip().upper())
    if service and service.strip():
        stmt = stmt.where(Log.service == service.strip())
    stmt = stmt.order_by(Log.timestamp.asc())
    return list(db.scalars(stmt).all())
