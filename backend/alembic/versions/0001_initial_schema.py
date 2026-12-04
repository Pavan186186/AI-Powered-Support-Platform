"""Initial schema with pgvector extension and core tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
from pgvector.sqlalchemy import Vector
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")

    op.create_table(
        "tickets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("priority", sa.String(length=20), server_default="medium", nullable=False),
        sa.Column("service", sa.String(length=100), nullable=True),
        sa.Column("customer_email", sa.String(length=255), nullable=True),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('open', 'investigating', 'resolved', 'closed')",
            name="ck_tickets_status",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'medium', 'high', 'critical')",
            name="ck_tickets_priority",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tickets_status_priority", "tickets", ["status", "priority"], unique=False)
    op.create_index("ix_tickets_service", "tickets", ["service"], unique=False)
    op.create_index("ix_tickets_created_at", "tickets", ["created_at"], unique=False)
    op.execute(
        "CREATE INDEX ix_tickets_embedding_hnsw ON tickets USING hnsw (embedding vector_cosine_ops);"
    )

    op.create_table(
        "logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("level", sa.String(length=10), nullable=False),
        sa.Column("service", sa.String(length=100), nullable=False),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("stack_trace", sa.Text(), nullable=True),
        sa.Column("embedding", Vector(384), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "level IN ('DEBUG', 'INFO', 'WARN', 'ERROR', 'FATAL')",
            name="ck_logs_level",
        ),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_logs_ticket_timestamp", "logs", ["ticket_id", "timestamp"], unique=False)
    op.create_index("ix_logs_service_level_ts", "logs", ["service", "level", "timestamp"], unique=False)
    op.create_index("ix_logs_error_code", "logs", ["error_code"], unique=False)
    op.execute(
        "CREATE INDEX ix_logs_embedding_hnsw ON logs USING hnsw (embedding vector_cosine_ops);"
    )

    op.create_table(
        "knowledge_base",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("category", sa.String(length=30), nullable=False),
        sa.Column("service", sa.String(length=100), nullable=True),
        sa.Column(
            "error_codes",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("embedding", Vector(384), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('runbook', 'postmortem', 'faq', 'known_issue')",
            name="ck_knowledge_base_category",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_kb_category_service", "knowledge_base", ["category", "service"], unique=False)
    op.execute(
        "CREATE INDEX ix_kb_error_codes_gin ON knowledge_base USING gin (error_codes);"
    )
    op.execute(
        "CREATE INDEX ix_kb_embedding_hnsw ON knowledge_base USING hnsw (embedding vector_cosine_ops);"
    )

    op.create_table(
        "investigations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("triage_model", sa.String(length=100), nullable=False),
        sa.Column("diagnosis_model", sa.String(length=100), nullable=False),
        sa.Column("triage_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("remediation_steps", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("customer_response", sa.Text(), nullable=True),
        sa.Column(
            "matched_log_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column(
            "matched_kb_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.Column("raw_diagnosis", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'failed')",
            name="ck_investigations_status",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="ck_investigations_confidence",
        ),
        sa.ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_investigations_ticket_created",
        "investigations",
        ["ticket_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_investigations_status", "investigations", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_investigations_status", table_name="investigations")
    op.drop_index("ix_investigations_ticket_created", table_name="investigations")
    op.drop_table("investigations")

    op.execute("DROP INDEX IF EXISTS ix_kb_embedding_hnsw;")
    op.execute("DROP INDEX IF EXISTS ix_kb_error_codes_gin;")
    op.drop_index("ix_kb_category_service", table_name="knowledge_base")
    op.drop_table("knowledge_base")

    op.execute("DROP INDEX IF EXISTS ix_logs_embedding_hnsw;")
    op.drop_index("ix_logs_error_code", table_name="logs")
    op.drop_index("ix_logs_service_level_ts", table_name="logs")
    op.drop_index("ix_logs_ticket_timestamp", table_name="logs")
    op.drop_table("logs")

    op.execute("DROP INDEX IF EXISTS ix_tickets_embedding_hnsw;")
    op.drop_index("ix_tickets_created_at", table_name="tickets")
    op.drop_index("ix_tickets_service", table_name="tickets")
    op.drop_index("ix_tickets_status_priority", table_name="tickets")
    op.drop_table("tickets")
