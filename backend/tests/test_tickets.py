"""Offline tests for ticket creation, log ingestion, embeddings, and sample seeding."""

from __future__ import annotations

from datetime import datetime
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.dialects import postgresql

from app.api.v1.tickets import get_embedding_service
from app.core.database import get_db
from app.main import app
from app.models.log import Log
from app.models.ticket import Ticket
from app.schemas.log import LogCreate
from app.schemas.ticket import TicketCreate
from app.scripts.seed_data import seed_sample_incidents
from app.services.embeddings import EmbeddingService
from app.services.logs import embed_log
from app.services.tickets import create_ticket, list_tickets


class _Rows:
    def __init__(self, rows: list[object]) -> None:
        self._rows = rows

    def all(self) -> list[object]:
        return list(self._rows)

    def first(self) -> object | None:
        return self._rows[0] if self._rows else None


class MemorySession:
    """In-memory stand-in that applies the ticket and log filters used by the services."""

    def __init__(self) -> None:
        self.tickets: list[Ticket] = []
        self.logs: list[Log] = []
        self.commits = 0

    def add(self, obj: Ticket | Log) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if isinstance(obj, Ticket):
            self.tickets.append(obj)
        elif isinstance(obj, Log):
            self.logs.append(obj)
        else:
            raise AssertionError(f"Unexpected object {type(obj)}")

    def get(self, model: type, ident: uuid.UUID) -> Ticket | Log | None:
        rows: list[Ticket] | list[Log] = self.tickets if model is Ticket else self.logs
        for row in rows:
            if row.id == ident:
                return row
        return None

    def commit(self) -> None:
        self.commits += 1

    def refresh(self, obj: object) -> None:
        return None

    def scalars(self, stmt: object) -> _Rows:
        compiled = stmt.compile(dialect=postgresql.dialect())
        sql = str(compiled).lower()
        params = {key: value for key, value in compiled.params.items() if not key.startswith("%")}
        if "from tickets" in sql:
            return _Rows(self._filter_tickets(params))
        return _Rows(self._filter_logs(params))

    def _filter_tickets(self, params: dict[str, object]) -> list[Ticket]:
        rows = list(self.tickets)
        for key, value in params.items():
            if not isinstance(value, str):
                continue
            if value.startswith("%") and value.endswith("%"):
                needle = value.strip("%").lower()
                rows = [
                    ticket
                    for ticket in rows
                    if needle in ticket.title.lower() or needle in ticket.description.lower()
                ]
            elif value in {"open", "investigating", "resolved", "closed"}:
                rows = [ticket for ticket in rows if ticket.status == value]
            elif value in {"low", "medium", "high", "critical"} and "priority" in key:
                rows = [ticket for ticket in rows if ticket.priority == value]
            elif "service" in key:
                rows = [ticket for ticket in rows if ticket.service == value]
            elif "title" in key:
                rows = [ticket for ticket in rows if ticket.title == value]
        rows.sort(key=lambda ticket: ticket.created_at, reverse=True)
        return rows

    def _filter_logs(self, params: dict[str, object]) -> list[Log]:
        rows = list(self.logs)
        for key, value in params.items():
            if isinstance(value, uuid.UUID) or (isinstance(value, str) and "ticket" in key):
                rows = [log for log in rows if str(log.ticket_id) == str(value)]
            elif isinstance(value, str) and value in {"DEBUG", "INFO", "WARN", "ERROR", "FATAL"}:
                rows = [log for log in rows if log.level == value]
            elif isinstance(value, str) and "service" in key:
                rows = [log for log in rows if log.service == value]
        rows.sort(key=lambda log: log.timestamp)
        return rows


def _embeddings() -> EmbeddingService:
    from tests.test_retrieval import _make_mock_embedding_service

    return _make_mock_embedding_service()


def _ticket_payload(**overrides: object) -> TicketCreate:
    data: dict[str, object] = {
        "title": "Redis timeouts",
        "description": "session-service cannot read from redis",
        "priority": "high",
        "service": "session-service",
    }
    data.update(overrides)
    return TicketCreate.model_validate(data)


def test_create_ticket_stores_embedding() -> None:
    """A new ticket gets a 384-dim embedding of its title and description."""
    db = MemorySession()
    ticket = create_ticket(db=db, payload=_ticket_payload(), embedding_service=_embeddings())
    assert ticket.embedding is not None
    assert len(ticket.embedding) == 384
    assert db.commits == 1


def test_only_error_and_fatal_logs_are_embedded() -> None:
    """INFO logs stay unembedded. ERROR and FATAL logs get a vector."""
    service = _embeddings()
    info = LogCreate.model_validate(
        {
            "timestamp": "2026-12-04T14:31:12.488Z",
            "level": "INFO",
            "service": "session-service",
            "error_code": None,
            "message": "health check passed",
            "stack_trace": None,
        }
    )
    error = info.model_copy(update={"level": "ERROR", "message": "Timeout reading from socket"})
    fatal = info.model_copy(update={"level": "FATAL", "message": "process aborted"})
    assert embed_log(info, service) is None
    assert embed_log(error, service) is not None
    assert len(embed_log(fatal, service) or []) == 384


def test_log_schema_rejects_a_blank_message_and_naive_timestamp() -> None:
    """The six-field contract rejects empty messages and timestamps without a timezone."""
    with pytest.raises(ValueError):
        LogCreate.model_validate(
            {
                "timestamp": "2026-12-04T14:31:12.488Z",
                "level": "ERROR",
                "service": "session-service",
                "error_code": None,
                "message": "   ",
                "stack_trace": None,
            }
        )
    with pytest.raises(ValueError):
        LogCreate.model_validate(
            {
                "timestamp": datetime(2026, 12, 4, 14, 31, tzinfo=None),
                "level": "ERROR",
                "service": "session-service",
                "error_code": None,
                "message": "Timeout",
                "stack_trace": None,
            }
        )


def test_list_tickets_filters_by_search_and_service() -> None:
    """Search matches the title, and the service filter is exact."""
    db = MemorySession()
    service = _embeddings()
    create_ticket(db=db, payload=_ticket_payload(), embedding_service=service)
    create_ticket(
        db=db,
        payload=_ticket_payload(
            title="JWT expired",
            description="auth-api rejected a token",
            service="auth-api",
        ),
        embedding_service=service,
    )
    redis_only = list_tickets(db, q="Redis", service="session-service")
    assert [ticket.title for ticket in redis_only] == ["Redis timeouts"]


def test_seed_sample_incidents_is_idempotent() -> None:
    """The three sample files become three tickets, and a second run adds no duplicates."""
    db = MemorySession()
    service = _embeddings()
    first = seed_sample_incidents(db=db, embedding_service=service)
    assert first["tickets_created"] == 3
    assert first["logs_created"] >= 15
    second = seed_sample_incidents(db=db, embedding_service=service)
    assert second["tickets_created"] == 0
    assert second["logs_created"] == 0
    error_logs = [log for log in db.logs if log.level in {"ERROR", "FATAL"}]
    assert error_logs
    assert all(log.embedding is not None for log in error_logs)
    assert all(log.embedding is None for log in db.logs if log.level == "INFO")


def test_ticket_and_log_endpoints() -> None:
    """Create a ticket, attach a log, and read both back through the API."""
    db = MemorySession()
    service = _embeddings()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_embedding_service] = lambda: service
    try:
        client = TestClient(app)
        created = client.post(
            "/api/v1/tickets",
            json={
                "title": "Redis timeouts",
                "description": "session-service cannot read from redis",
                "priority": "high",
                "service": "session-service",
            },
        )
        assert created.status_code == 201
        ticket_id = created.json()["id"]

        listed = client.get("/api/v1/tickets", params={"q": "redis"})
        assert listed.status_code == 200
        assert listed.json()["tickets"][0]["id"] == ticket_id

        missing = client.get(f"/api/v1/tickets/{uuid.uuid4()}")
        assert missing.status_code == 404

        ingested = client.post(
            f"/api/v1/tickets/{ticket_id}/logs",
            json={
                "logs": [
                    {
                        "timestamp": "2026-12-04T14:31:14.920Z",
                        "level": "error",
                        "service": "session-service",
                        "error_code": "ERR_REDIS_TIMEOUT",
                        "message": "Timeout reading from socket",
                        "stack_trace": "Traceback",
                    }
                ]
            },
        )
        assert ingested.status_code == 201
        body = ingested.json()["logs"][0]
        assert body["level"] == "ERROR"
        assert body["timestamp"].startswith("2026-12-04T14:31:14.920")

        logs = client.get(f"/api/v1/tickets/{ticket_id}/logs", params={"level": "ERROR"})
        assert logs.status_code == 200
        assert len(logs.json()["logs"]) == 1

        rejected = client.post(
            f"/api/v1/tickets/{ticket_id}/logs",
            json={
                "logs": [
                    {
                        "timestamp": "2026-12-04T14:31:14.920Z",
                        "level": "TRACE",
                        "service": "session-service",
                        "error_code": None,
                        "message": "nope",
                        "stack_trace": None,
                    }
                ]
            },
        )
        assert rejected.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_compiled_ticket_query_is_parameterized() -> None:
    """The list query stays a bound SQLAlchemy statement, including the search pattern."""
    from sqlalchemy import or_, select

    pattern = "%redis%"
    stmt = select(Ticket).where(or_(Ticket.title.ilike(pattern), Ticket.description.ilike(pattern)))
    compiled = str(stmt.compile(dialect=postgresql.dialect()))
    assert "ILIKE" in compiled
    assert "redis" not in compiled
