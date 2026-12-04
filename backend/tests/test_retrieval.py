"""Offline tests for EmbeddingService, chunking, seeding, RAG retrieval, and search API."""

from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Any
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.dialects import postgresql

from app.api.v1.knowledge_base import get_embedding_service
from app.core.database import get_db
from app.main import app
from app.models.knowledge_base import KnowledgeBaseArticle
from app.scripts.seed_data import (
    chunk_markdown,
    estimate_tokens,
    seed_knowledge_base,
)
from app.services.embeddings import EmbeddingService
from app.services.retrieval import build_kb_search_statement, search_knowledge_base

SAMPLE_DATA_DIR = Path(__file__).resolve().parents[1] / "sample_data"
DOCS_DIR = SAMPLE_DATA_DIR / "docs"
LOGS_DIR = SAMPLE_DATA_DIR / "logs"

TOPIC_KEYWORDS: list[tuple[int, tuple[str, ...]]] = [
    (0, ("pool", "connection", "sqlalchemy", "queuepool", "pgbouncer", "sqlstate_53300", "billing-service")),
    (1, ("redis", "cache", "socket", "slowlog", "sentinel", "session-service")),
    (2, ("jwt", "token", "jwks", "clock", "leeway", "auth-api", "expired")),
    (3, ("oom", "oomkilled", "137", "sigkill", "memory", "rss", "report-worker")),
    (4, ("502", "gateway", "upstream", "keepalive", "nginx", "envoy", "api-gateway")),
    (5, ("s3", "accessdenied", "kms", "iam", "bucket", "export-service")),
    (6, ("429", "rate", "throttle", "retry-after", "webhook", "webhook-dispatcher")),
    (7, ("deadlock", "40p01", "lock", "sku", "inventory-service")),
]


class _FakeSentenceTransformer:
    """Offline mock replacing SentenceTransformer.encode()."""

    def __init__(self) -> None:
        self.encode_calls = 0

    def encode(
        self,
        texts: list[str],
        normalize_embeddings: bool = True,
        convert_to_numpy: bool = True,
    ) -> list[list[float]]:
        self.encode_calls += 1
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * EmbeddingService.EMBEDDING_DIM
            lowered = text.lower()
            for bucket_idx, keywords in TOPIC_KEYWORDS:
                score = sum(lowered.count(kw) for kw in keywords)
                if score > 0:
                    vec[bucket_idx] = float(score)
            # Small deterministic fallback feature so non-matching texts stay non-zero
            vec[100] = 0.05
            if normalize_embeddings:
                norm = math.sqrt(sum(v * v for v in vec))
                vec = [v / norm for v in vec]
            vectors.append(vec)
        return vectors


class _FakeScalarResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


class _FakeExecuteResult:
    def __init__(self, rows: list[tuple[KnowledgeBaseArticle, float]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[KnowledgeBaseArticle, float]]:
        return self._rows


class FakeSession:
    """Minimal in-memory SQLAlchemy Session double for offline seeding & vector retrieval tests."""

    def __init__(self) -> None:
        self.articles: list[KnowledgeBaseArticle] = []
        self.commits = 0

    def add(self, obj: KnowledgeBaseArticle) -> None:
        if obj.id is None:
            obj.id = uuid.uuid4()
        self.articles.append(obj)

    def delete(self, obj: KnowledgeBaseArticle) -> None:
        self.articles = [a for a in self.articles if a is not obj]

    def commit(self) -> None:
        self.commits += 1

    def scalars(self, stmt: Any) -> _FakeScalarResult:
        params = stmt.compile().params
        source_filter = next(
            (val for key, val in params.items() if "source" in key), None
        )
        if source_filter is not None:
            matched = [a for a in self.articles if a.source == source_filter]
        else:
            matched = list(self.articles)
        return _FakeScalarResult(matched)

    def execute(self, stmt: Any) -> _FakeExecuteResult:
        compiled = stmt.compile(dialect=postgresql.dialect())
        params = compiled.params

        query_vec: list[float] | None = None
        service_filter: str | None = None
        limit_val = 3

        for key, val in params.items():
            if isinstance(val, list) and len(val) == EmbeddingService.EMBEDDING_DIM:
                query_vec = [float(x) for x in val]
            elif "service" in key and isinstance(val, str):
                service_filter = val
            elif "param" in key and isinstance(val, int):
                limit_val = val

        assert query_vec is not None, "Expected 384-dim query vector in compiled statement"

        candidates = [
            a
            for a in self.articles
            if service_filter is None or a.service == service_filter
        ]

        scored: list[tuple[KnowledgeBaseArticle, float]] = []
        for article in candidates:
            dot = sum(q * d for q, d in zip(query_vec, article.embedding, strict=True))
            distance = max(0.0, 1.0 - dot)
            scored.append((article, distance))

        scored.sort(key=lambda item: item[1])
        return _FakeExecuteResult(scored[:limit_val])


def _make_mock_embedding_service() -> EmbeddingService:
    return EmbeddingService(model=_FakeSentenceTransformer())


def test_embedding_service_singleton_and_validation() -> None:
    """EmbeddingService normalizes vectors to 384 dims and validates non-empty inputs."""
    EmbeddingService.reset_instance()
    service = _make_mock_embedding_service()

    vec = service.embed_text("database connection pool exhausted")
    assert len(vec) == 384
    norm = math.sqrt(sum(v * v for v in vec))
    assert math.isclose(norm, 1.0, rel_tol=1e-6)

    assert service.embed_batch([]) == []

    with pytest.raises(ValueError):
        service.embed_text("   ")


def test_chunk_markdown_splits_with_overlap_and_covers_all_sample_guides() -> None:
    """chunk_markdown splits guides into ~300-500 token overlapping chunks."""
    short_text = "Short diagnostic note about Redis timeout."
    assert chunk_markdown(short_text) == [short_text]

    guide_files = sorted(DOCS_DIR.glob("*.md"))
    assert len(guide_files) == 8

    for guide_file in guide_files:
        text = guide_file.read_text(encoding="utf-8")
        chunks = chunk_markdown(text, min_tokens=300, max_tokens=500, overlap_tokens=60)
        assert len(chunks) >= 2, f"Expected multi-chunk split for {guide_file.name}"
        for chunk in chunks:
            tokens = estimate_tokens(chunk)
            assert 150 <= tokens <= 520, f"Unexpected chunk token size {tokens} in {guide_file.name}"

        # Adjacent chunks should share overlapping words from the boundary
        first_tail_words = set(chunks[0].split()[-25:])
        second_head_words = set(chunks[1].split()[:45])
        assert first_tail_words.intersection(second_head_words), (
            f"Expected overlap between chunk 0 and chunk 1 in {guide_file.name}"
        )


def test_sample_json_logs_follow_strict_six_field_schema() -> None:
    """All 3 sample log files strictly match the 6-field JSON log contract in AGENTS.md."""
    log_files = sorted(LOGS_DIR.glob("*.json"))
    assert len(log_files) == 3

    expected_keys = {"timestamp", "level", "service", "error_code", "message", "stack_trace"}
    allowed_levels = {"DEBUG", "INFO", "WARN", "ERROR", "FATAL"}

    for log_file in log_files:
        payload = json.loads(log_file.read_text(encoding="utf-8"))
        assert isinstance(payload, list) and len(payload) >= 5
        for entry in payload:
            assert set(entry.keys()) == expected_keys
            datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
            assert entry["level"] in allowed_levels
            assert isinstance(entry["service"], str) and entry["service"].strip()
            assert entry["error_code"] is None or isinstance(entry["error_code"], str)
            assert isinstance(entry["message"], str) and entry["message"].strip()
            assert entry["stack_trace"] is None or isinstance(entry["stack_trace"], str)


def test_seed_knowledge_base_is_idempotent() -> None:
    """Running seed_knowledge_base twice inserts on run 1 and updates without duplicates on run 2."""
    db = FakeSession()
    emb_service = _make_mock_embedding_service()

    first_run = seed_knowledge_base(db=db, embedding_service=emb_service, docs_dir=DOCS_DIR)
    assert first_run["files_processed"] == 8
    assert first_run["chunks_created"] >= 16
    assert first_run["chunks_updated"] == 0
    total_chunks = len(db.articles)
    assert total_chunks == first_run["chunks_created"]

    second_run = seed_knowledge_base(db=db, embedding_service=emb_service, docs_dir=DOCS_DIR)
    assert second_run["files_processed"] == 8
    assert second_run["chunks_created"] == 0
    assert second_run["chunks_updated"] == total_chunks
    assert len(db.articles) == total_chunks


def test_pgvector_statement_and_retrieval_ordering() -> None:
    """build_kb_search_statement compiles pgvector cosine_distance and search orders descending."""
    emb_service = _make_mock_embedding_service()
    query_vec = emb_service.embed_text("Redis socket timeout")
    stmt = build_kb_search_statement(query_embedding=query_vec, top_k=3)
    compiled_sql = str(stmt.compile(dialect=postgresql.dialect()))
    assert "<=>" in compiled_sql
    assert "ORDER BY distance ASC" in compiled_sql
    assert "LIMIT" in compiled_sql

    db = FakeSession()
    seed_knowledge_base(db=db, embedding_service=emb_service, docs_dir=DOCS_DIR)

    results = search_knowledge_base(
        db=db,
        query="Redis timeout reading from socket on session-service",
        embedding_service=emb_service,
        top_k=3,
    )
    assert len(results) == 3
    assert results[0].source == "docs/redis_timeout.md"
    assert results[0].similarity_score >= results[1].similarity_score >= results[2].similarity_score
    assert all(0.0 <= r.similarity_score <= 1.0 for r in results)


def test_knowledge_base_search_endpoint() -> None:
    """GET /api/v1/knowledge-base/search returns top-k ranked KB search results."""
    emb_service = _make_mock_embedding_service()
    db = FakeSession()
    seed_knowledge_base(db=db, embedding_service=emb_service, docs_dir=DOCS_DIR)

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_embedding_service] = lambda: emb_service

    try:
        client = TestClient(app)
        resp = client.get(
            "/api/v1/knowledge-base/search",
            params={"q": "QueuePool connection pool exhausted SQLSTATE_53300", "top_k": 3},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["top_k"] == 3
        assert len(body["results"]) == 3

        top_hit = body["results"][0]
        assert set(top_hit.keys()) >= {"kb_id", "source", "content", "similarity_score"}
        assert top_hit["source"] == "docs/db_connection_pool_exhaustion.md"
        scores = [r["similarity_score"] for r in body["results"]]
        assert scores == sorted(scores, reverse=True)

        bad_resp = client.get("/api/v1/knowledge-base/search", params={"q": ""})
        assert bad_resp.status_code == 422
    finally:
        app.dependency_overrides.clear()
