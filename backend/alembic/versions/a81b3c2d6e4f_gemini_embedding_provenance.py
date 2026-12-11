"""add embedding provider provenance to knowledge documents

Revision ID: a81b3c2d6e4f
Revises: d23fe6517abc
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a81b3c2d6e4f"
down_revision: str | Sequence[str] | None = "d23fe6517abc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_provider", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "knowledge_documents",
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
    )
    op.create_check_constraint(
        "ck_knowledge_documents_embedding_dimensions",
        "knowledge_documents",
        "embedding_dimensions IS NULL OR embedding_dimensions = 1536",
    )
    op.execute(
        "UPDATE knowledge_documents "
        "SET embedding_provider = 'legacy_unverified', embedding_dimensions = 1536 "
        "WHERE status = 'completed' AND chunk_count > 0"
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_knowledge_documents_embedding_dimensions",
        "knowledge_documents",
        type_="check",
    )
    op.drop_column("knowledge_documents", "embedding_dimensions")
    op.drop_column("knowledge_documents", "embedding_provider")
