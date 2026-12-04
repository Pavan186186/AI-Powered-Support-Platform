"""Tests for the /api/v1/health endpoint and ORM schema metadata."""

from fastapi.testclient import TestClient

import app.models  # noqa: F401 - register ORM models on Base.metadata
from app.core.database import Base
from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_ok() -> None:
    """GET /api/v1/health returns 200 with configured model names."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "support-platform-api"
    assert payload["triage_model"] == "llama-3.1-8b-instant"
    assert payload["diagnosis_model"] == "llama-3.3-70b-versatile"


def test_orm_metadata_registers_pgvector_tables() -> None:
    """All four core tables and 384-dim pgvector columns are registered."""
    expected_tables = {"tickets", "logs", "knowledge_base", "investigations"}
    assert expected_tables.issubset(Base.metadata.tables.keys())

    assert Base.metadata.tables["tickets"].c.embedding.type.dim == 384
    assert Base.metadata.tables["logs"].c.embedding.type.dim == 384
    assert Base.metadata.tables["knowledge_base"].c.embedding.type.dim == 384
