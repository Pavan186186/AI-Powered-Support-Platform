"""Offline tests for log retrieval, citation checks, and the investigation API."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any
import uuid

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.v1.tickets import get_embedding_service, get_groq_client
from app.core.config import get_settings
from app.core.database import get_db
from app.main import app
from app.models.investigation import Investigation
from app.models.knowledge_base import KnowledgeBaseArticle
from app.models.log import Log
from app.models.ticket import Ticket
from app.services.embeddings import EmbeddingService
from app.services.groq_client import GroqClient
from app.services.investigation_pipeline import keep_cited_ids
from app.services.retrieval import build_log_search_statement


class _Rows:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return list(self._rows)

    def first(self) -> Any | None:
        return self._rows[0] if self._rows else None


class _ExecuteResult:
    def __init__(self, rows: list[tuple[Any, float]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[Any, float]]:
        return self._rows


class InvestigationSession:
    """In-memory session that ranks stored logs and runbooks by a fake cosine distance."""

    def __init__(self) -> None:
        self.tickets: list[Ticket] = []
        self.logs: list[Log] = []
        self.articles: list[KnowledgeBaseArticle] = []
        self.investigations: list[Investigation] = []

    def add(self, obj: Ticket | Log | KnowledgeBaseArticle | Investigation) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if isinstance(obj, Ticket):
            self.tickets.append(obj)
        elif isinstance(obj, Log):
            self.logs.append(obj)
        elif isinstance(obj, KnowledgeBaseArticle):
            self.articles.append(obj)
        elif isinstance(obj, Investigation):
            self.investigations.append(obj)
        else:
            raise AssertionError(f"Unexpected object {type(obj)}")

    def get(self, model: type, ident: uuid.UUID) -> Ticket | None:
        if model is not Ticket:
            return None
        for ticket in self.tickets:
            if ticket.id == ident:
                return ticket
        return None

    def commit(self) -> None:
        return None

    def refresh(self, obj: object) -> None:
        return None

    def scalars(self, stmt: Any) -> _Rows:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql = str(compiled).lower()
        if "from investigations" not in sql:
            return _Rows([])
        ticket_ids = [value for value in compiled.params.values() if isinstance(value, uuid.UUID)]
        rows = [
            row
            for row in self.investigations
            if not ticket_ids or row.ticket_id in ticket_ids
        ]
        rows.sort(key=lambda row: row.created_at, reverse=True)
        return _Rows(rows)

    def execute(self, stmt: Any) -> _ExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql = str(compiled).lower()
        params = compiled.params
        query_vec = next(
            ( [float(item) for item in value] for value in params.values() if isinstance(value, list) and len(value) == 384 ),
            None,
        )
        assert query_vec is not None
        if "from logs" in sql:
            ticket_ids = [value for value in params.values() if isinstance(value, uuid.UUID)]
            candidates = [
                log
                for log in self.logs
                if log.embedding is not None and (not ticket_ids or log.ticket_id in ticket_ids)
            ]
            scored = [(log, _distance(query_vec, log.embedding)) for log in candidates]
        else:
            service_filter = next(
                (value for key, value in params.items() if "service" in key and isinstance(value, str)),
                None,
            )
            candidates = [
                article
                for article in self.articles
                if service_filter is None or article.service == service_filter
            ]
            scored = [(article, _distance(query_vec, article.embedding)) for article in candidates]
        scored.sort(key=lambda item: item[1])
        limit = next((value for value in params.values() if isinstance(value, int)), 5)
        return _ExecuteResult(scored[:limit])


def _distance(query_vec: list[float], embedding: list[float]) -> float:
    dot = sum(left * right for left, right in zip(query_vec, embedding, strict=True))
    return max(0.0, 1.0 - dot)


def _embeddings() -> EmbeddingService:
    from tests.test_retrieval import _make_mock_embedding_service

    return _make_mock_embedding_service()


def _complete(*, model: str, system: str, user: str) -> dict[str, Any]:
    if model == get_settings().groq_triage_model:
        return {
            "severity": "high",
            "suspected_service": "session-service",
            "hypothesis": "Redis socket timed out",
        }
    log_ids = re.findall(r"log_id: ([0-9a-fA-F-]{36})", user)
    kb_ids = re.findall(r"kb_id: ([0-9a-fA-F-]{36})", user)
    return {
        "root_cause": "The session service timed out talking to Redis",
        "summary": "Session reads fail when Redis does not answer.",
        "confidence": 0.82,
        "remediation_steps": [{"order": 1, "action": "Restart the Redis client pool"}],
        "customer_response": "We are restoring session reads.",
        "cited_log_ids": log_ids[:1] + [str(uuid.uuid4())],
        "cited_kb_ids": kb_ids[:1] + [str(uuid.uuid4())],
    }


def test_keep_cited_ids_drops_unknown_and_duplicate_ids() -> None:
    """Only retrieved ids are kept, and each id is kept once."""
    kept_id = uuid.uuid4()
    other_id = uuid.uuid4()
    assert keep_cited_ids([kept_id, uuid.uuid4(), kept_id], {kept_id, other_id}) == [kept_id]


def test_log_search_statement_limits_to_one_ticket() -> None:
    """Embedded-log search is scoped to the ticket and uses cosine distance."""
    ticket_id = uuid.uuid4()
    statement = build_log_search_statement([0.1] * 384, ticket_id=ticket_id, top_k=5)
    sql = str(statement.compile(dialect=postgresql.dialect())).lower()
    assert "from logs" in sql
    assert "<=>" in sql
    assert "ticket_id" in sql


def test_run_investigation_keeps_only_retrieved_citations() -> None:
    """The endpoint stores a diagnosis and drops log or runbook ids the model invented."""
    db = InvestigationSession()
    embeddings = _embeddings()
    article = KnowledgeBaseArticle(
        source="redis-timeout.md",
        title="Redis timeout runbook",
        content="Restart the Redis client when session-service reports a socket timeout.",
        category="runbook",
        service="session-service",
        error_codes=["ERR_REDIS_TIMEOUT"],
        tags=["redis"],
        embedding=embeddings.embed_text("redis timeout session-service socket"),
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(article)

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_embedding_service] = lambda: embeddings
    app.dependency_overrides[get_groq_client] = lambda: GroqClient(api_key="test", complete=_complete)
    try:
        client = TestClient(app)
        missing = client.post(f"/api/v1/tickets/{uuid.uuid4()}/investigations")
        assert missing.status_code == 404

        created = client.post(
            "/api/v1/tickets",
            json={
                "title": "Session service Redis timeouts",
                "description": "session-service cannot read from redis",
                "priority": "high",
                "service": "session-service",
            },
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]
        assert client.get(f"/api/v1/tickets/{ticket_id}/investigations/latest").status_code == 404

        attached = client.post(
            f"/api/v1/tickets/{ticket_id}/logs",
            json={
                "logs": [
                    {
                        "timestamp": "2026-12-04T14:31:14.920Z",
                        "level": "ERROR",
                        "service": "session-service",
                        "error_code": "ERR_REDIS_TIMEOUT",
                        "message": "Timeout reading from redis socket",
                        "stack_trace": None,
                    },
                    {
                        "timestamp": "2026-12-04T14:31:15.920Z",
                        "level": "INFO",
                        "service": "session-service",
                        "error_code": None,
                        "message": "health check ok",
                        "stack_trace": None,
                    },
                ]
            },
        )
        assert attached.status_code == 201

        response = client.post(f"/api/v1/tickets/{ticket_id}/investigations")
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "completed"
        assert body["root_cause"].startswith("The session service")
        assert body["confidence"] == 0.82
        assert body["triage_model"] == get_settings().groq_triage_model
        assert body["diagnosis_model"] == get_settings().groq_diagnosis_model
        error_log_id = attached.json()["logs"][0]["id"]
        assert body["matched_log_ids"] == [error_log_id]
        assert body["matched_kb_ids"] == [str(article.id)]
        assert "invented" not in body["customer_response"]

        latest = client.get(f"/api/v1/tickets/{ticket_id}/investigations/latest")
        assert latest.status_code == 200
        assert latest.json()["id"] == body["id"]
    finally:
        app.dependency_overrides.clear()


def test_investigation_records_a_groq_failure() -> None:
    """A Groq error is stored on the investigation instead of being left running."""
    db = InvestigationSession()

    def fail(*, model: str, system: str, user: str) -> dict[str, Any]:
        raise RuntimeError("GROQ_API_KEY is not set")

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_embedding_service] = lambda: _embeddings()
    app.dependency_overrides[get_groq_client] = lambda: GroqClient(api_key="", complete=fail)
    try:
        client = TestClient(app)
        created = client.post(
            "/api/v1/tickets",
            json={
                "title": "Auth failures",
                "description": "jwt tokens expire immediately",
                "priority": "high",
                "service": "auth-api",
            },
        )
        ticket_id = created.json()["id"]
        response = client.post(f"/api/v1/tickets/{ticket_id}/investigations")
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "failed"
        assert "GROQ_API_KEY" in body["error_message"]
    finally:
        app.dependency_overrides.clear()
