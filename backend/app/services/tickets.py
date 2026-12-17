"""Create and list support tickets, including their text embeddings."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.ticket import Ticket
from app.schemas.ticket import TicketCreate
from app.services.embeddings import EmbeddingService


def ticket_embedding_text(title: str, description: str) -> str:
    """Text embedded for a ticket: the title followed by the description."""
    return f"{title.strip()}\n{description.strip()}"


def create_ticket(
    db: Session,
    payload: TicketCreate,
    embedding_service: EmbeddingService,
) -> Ticket:
    """Persist a ticket and its 384-dimensional embedding."""
    now = datetime.now(timezone.utc)
    ticket = Ticket(
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=payload.status,
        priority=payload.priority,
        service=payload.service.strip() if payload.service else None,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        embedding=embedding_service.embed_text(
            ticket_embedding_text(payload.title, payload.description)
        ),
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def get_ticket(db: Session, ticket_id: uuid.UUID) -> Ticket | None:
    """Return one ticket, or None when the id is unknown."""
    return db.get(Ticket, ticket_id)


def list_tickets(
    db: Session,
    *,
    q: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    service: str | None = None,
) -> list[Ticket]:
    """List tickets, newest first, with optional search and exact filters."""
    stmt = select(Ticket)
    if status:
        stmt = stmt.where(Ticket.status == status)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if service and service.strip():
        stmt = stmt.where(Ticket.service == service.strip())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Ticket.title.ilike(pattern), Ticket.description.ilike(pattern))
        )
    stmt = stmt.order_by(Ticket.created_at.desc())
    return list(db.scalars(stmt).all())
