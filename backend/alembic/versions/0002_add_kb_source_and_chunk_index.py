"""Add source and chunk_index columns to knowledge_base.

Revision ID: 0002_kb_source_chunk
Revises: 0001_initial_schema
Create Date: 2026-12-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "0002_kb_source_chunk"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_base",
        sa.Column("source", sa.String(length=255), server_default="", nullable=False),
    )
    op.add_column(
        "knowledge_base",
        sa.Column("chunk_index", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_unique_constraint(
        "uq_knowledge_base_source_chunk",
        "knowledge_base",
        ["source", "chunk_index"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_knowledge_base_source_chunk", "knowledge_base", type_="unique")
    op.drop_column("knowledge_base", "chunk_index")
    op.drop_column("knowledge_base", "source")
