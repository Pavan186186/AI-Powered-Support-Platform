"""Retrieve logs and runbooks, ask Groq for a diagnosis, and store the investigation."""

from __future__ import annotations

from datetime import datetime, timezone
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.investigation import Investigation
from app.models.ticket import Ticket
from app.schemas.investigation import DiagnosisResult, TriageResult
from app.schemas.knowledge_base import KBSearchResult
from app.schemas.log import LogSearchResult
from app.services.embeddings import EmbeddingService
from app.services.groq_client import GroqClient
from app.services.retrieval import search_knowledge_base, search_ticket_logs
from app.services.tickets import ticket_embedding_text


def keep_cited_ids(cited: list[uuid.UUID], allowed: set[uuid.UUID]) -> list[uuid.UUID]:
    """Keep cited ids that were actually retrieved, in first-seen order."""
    kept: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()
    for item in cited:
        if item in allowed and item not in seen:
            kept.append(item)
            seen.add(item)
    return kept


def _format_logs(logs: list[LogSearchResult]) -> str:
    if not logs:
        return "No embedded error logs were retrieved."
    lines: list[str] = []
    for log in logs:
        lines.append(
            "\n".join(
                [
                    f"log_id: {log.log_id}",
                    f"level: {log.level}",
                    f"service: {log.service}",
                    f"error_code: {log.error_code}",
                    f"message: {log.message}",
                    f"stack_trace: {log.stack_trace or ''}",
                ]
            )
        )
    return "\n\n".join(lines)


def _format_kb(articles: list[KBSearchResult]) -> str:
    if not articles:
        return "No runbook chunks were retrieved."
    lines: list[str] = []
    for article in articles:
        lines.append(
            "\n".join(
                [
                    f"kb_id: {article.kb_id}",
                    f"title: {article.title or ''}",
                    f"source: {article.source}",
                    f"content: {article.content}",
                ]
            )
        )
    return "\n\n".join(lines)


def latest_investigation(db: Session, ticket_id: uuid.UUID) -> Investigation | None:
    """Return the newest investigation for a ticket."""
    stmt = (
        select(Investigation)
        .where(Investigation.ticket_id == ticket_id)
        .order_by(Investigation.created_at.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()


def run_investigation(
    db: Session,
    ticket: Ticket,
    embedding_service: EmbeddingService,
    groq_client: GroqClient,
    settings: Settings | None = None,
) -> Investigation:
    """Run triage and diagnosis for one ticket and persist the result."""
    active_settings = settings or get_settings()
    started = time.perf_counter()
    now = datetime.now(timezone.utc)
    investigation = Investigation(
        ticket_id=ticket.id,
        status="running",
        triage_model=active_settings.groq_triage_model,
        diagnosis_model=active_settings.groq_diagnosis_model,
        matched_log_ids=[],
        matched_kb_ids=[],
        created_at=now,
    )
    db.add(investigation)
    db.commit()
    db.refresh(investigation)

    try:
        query = ticket_embedding_text(ticket.title, ticket.description)
        logs = search_ticket_logs(
            db=db,
            query=query,
            embedding_service=embedding_service,
            ticket_id=ticket.id,
            top_k=5,
        )
        articles = search_knowledge_base(
            db=db,
            query=query,
            embedding_service=embedding_service,
            top_k=3,
            service=ticket.service,
        )
        triage = TriageResult.model_validate(
            groq_client.complete_json(
                model=active_settings.groq_triage_model,
                system=(
                    "You triage an incident. Reply with a JSON object containing "
                    "severity, suspected_service, and hypothesis. Use only the supplied logs."
                ),
                user=f"Ticket: {query}\n\nLogs:\n{_format_logs(logs)}",
            )
        )
        diagnosis = DiagnosisResult.model_validate(
            groq_client.complete_json(
                model=active_settings.groq_diagnosis_model,
                system=(
                    "You diagnose an incident. Reply with a JSON object containing root_cause, "
                    "summary, confidence from 0 to 1, remediation_steps as objects with order and "
                    "action, customer_response, cited_log_ids, and cited_kb_ids. Cite only ids "
                    "that appear in the supplied logs and runbooks."
                ),
                user=(
                    f"Ticket: {query}\n\nTriage: {triage.hypothesis}\n\n"
                    f"Logs:\n{_format_logs(logs)}\n\nRunbooks:\n{_format_kb(articles)}"
                ),
            )
        )
        investigation.status = "completed"
        investigation.triage_result = triage.model_dump(mode="json")
        investigation.root_cause = diagnosis.root_cause
        investigation.summary = diagnosis.summary
        investigation.confidence = diagnosis.confidence
        investigation.remediation_steps = [
            step.model_dump(mode="json") for step in diagnosis.remediation_steps
        ]
        investigation.customer_response = diagnosis.customer_response
        investigation.matched_log_ids = keep_cited_ids(
            diagnosis.cited_log_ids,
            {log.log_id for log in logs},
        )
        investigation.matched_kb_ids = keep_cited_ids(
            diagnosis.cited_kb_ids,
            {article.kb_id for article in articles},
        )
        investigation.raw_diagnosis = diagnosis.model_dump(mode="json")
    except Exception as exc:
        investigation.status = "failed"
        investigation.error_message = str(exc)
    investigation.latency_ms = int((time.perf_counter() - started) * 1000)
    db.commit()
    db.refresh(investigation)
    return investigation
