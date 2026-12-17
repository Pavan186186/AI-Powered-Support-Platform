"""Ticket and log routes for API v1."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.investigation import InvestigationRead
from app.schemas.log import LogBatchCreate, LogListResponse, LogRead
from app.schemas.ticket import TicketCreate, TicketListResponse, TicketRead
from app.services.embeddings import EmbeddingService, get_embedding_service
from app.services.groq_client import GroqClient, get_groq_client
from app.services.investigation_pipeline import latest_investigation, run_investigation
from app.services.logs import add_logs, list_logs
from app.services.tickets import create_ticket, get_ticket, list_tickets

router = APIRouter(prefix="/tickets", tags=["tickets"])


@router.post("", response_model=TicketRead, status_code=status.HTTP_201_CREATED)
def create_ticket_endpoint(
    payload: TicketCreate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> TicketRead:
    """Create a ticket and store an embedding of its title and description."""
    ticket = create_ticket(db=db, payload=payload, embedding_service=embedding_service)
    return TicketRead.model_validate(ticket)


@router.get("", response_model=TicketListResponse)
def list_tickets_endpoint(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    priority: str | None = Query(default=None),
    service: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TicketListResponse:
    """List tickets, optionally filtered by text, status, priority, or service."""
    tickets = list_tickets(
        db,
        q=q,
        status=status_filter,
        priority=priority,
        service=service,
    )
    return TicketListResponse(tickets=[TicketRead.model_validate(ticket) for ticket in tickets])


@router.get("/{ticket_id}", response_model=TicketRead)
def get_ticket_endpoint(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> TicketRead:
    """Return one ticket."""
    ticket = get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return TicketRead.model_validate(ticket)


@router.post("/{ticket_id}/logs", response_model=LogListResponse, status_code=status.HTTP_201_CREATED)
def add_logs_endpoint(
    ticket_id: uuid.UUID,
    payload: LogBatchCreate,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
) -> LogListResponse:
    """Attach standard JSON logs to a ticket. ERROR and FATAL logs are embedded."""
    ticket = get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    logs = add_logs(
        db=db,
        ticket_id=ticket_id,
        payloads=payload.logs,
        embedding_service=embedding_service,
    )
    return LogListResponse(logs=[LogRead.model_validate(log) for log in logs])


@router.get("/{ticket_id}/logs", response_model=LogListResponse)
def list_logs_endpoint(
    ticket_id: uuid.UUID,
    level: str | None = Query(default=None),
    service: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> LogListResponse:
    """List logs for a ticket, optionally filtered by level or service."""
    ticket = get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    logs = list_logs(db, ticket_id, level=level, service=service)
    return LogListResponse(logs=[LogRead.model_validate(log) for log in logs])


@router.post(
    "/{ticket_id}/investigations",
    response_model=InvestigationRead,
    status_code=status.HTTP_201_CREATED,
)
def run_investigation_endpoint(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
    embedding_service: EmbeddingService = Depends(get_embedding_service),
    groq_client: GroqClient = Depends(get_groq_client),
) -> InvestigationRead:
    """Retrieve logs and runbooks, then store a Groq triage and diagnosis."""
    ticket = get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    investigation = run_investigation(
        db=db,
        ticket=ticket,
        embedding_service=embedding_service,
        groq_client=groq_client,
    )
    return InvestigationRead.model_validate(investigation)


@router.get("/{ticket_id}/investigations/latest", response_model=InvestigationRead)
def latest_investigation_endpoint(
    ticket_id: uuid.UUID,
    db: Session = Depends(get_db),
) -> InvestigationRead:
    """Return the newest investigation for a ticket."""
    ticket = get_ticket(db, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    investigation = latest_investigation(db, ticket_id)
    if investigation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No investigation yet")
    return InvestigationRead.model_validate(investigation)
