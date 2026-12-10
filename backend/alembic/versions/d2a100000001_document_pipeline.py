"""Add private documents and durable processing attempts."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "d2a100000001"
down_revision = "a21e5173b804"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("filename", sa.String(200), nullable=False),
        sa.Column("media_type", sa.String(32), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(20)),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("pages_done", sa.Integer(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("extraction", JSONB()),
        sa.Column("review", JSONB()),
        sa.Column("checks", JSONB()),
        sa.Column("validated_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("validated_at", sa.DateTime(timezone=True)),
        sa.Column("validated_version", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("owner_id", "sha256", name="uq_documents_owner_sha"),
        sa.CheckConstraint("status IN ('QUEUED','PROCESSING','REVIEW','FAILED','VALIDATED')", name="document_status"),
        sa.CheckConstraint("(lease_until IS NOT NULL) = (status = 'PROCESSING')", name="document_lease"),
        sa.CheckConstraint("pages_done BETWEEN 0 AND page_count AND page_count > 0", name="document_progress"),
        sa.CheckConstraint("attempt_count BETWEEN 0 AND max_attempts AND max_attempts > 0", name="document_attempt_budget"),
    )
    op.create_index("ix_documents_owner_created", "documents", ["owner_id", "created_at"])
    op.create_index("ix_documents_queue", "documents", ["created_at", "id"], postgresql_where=sa.text("status IN ('QUEUED','PROCESSING')"))
    op.create_table(
        "document_attempts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error_code", sa.String(32)),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("document_id", "number", name="uq_document_attempt_number"),
        sa.CheckConstraint("status IN ('RUNNING','SUCCEEDED','FAILED','INTERRUPTED')", name="document_attempt_status"),
    )


def downgrade():
    raise RuntimeError("Conserver les documents. Utiliser le plan de retour arrière de la phase 2A.1.")
