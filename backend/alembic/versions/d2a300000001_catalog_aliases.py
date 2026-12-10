"""Store reviewed commercial designations by product and supplier context."""

from alembic import op
import sqlalchemy as sa

revision = "d2a300000001"
down_revision = "d2a100000001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "product_aliases",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("product_id", sa.Uuid(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), sa.ForeignKey("suppliers.id")),
        sa.Column("original", sa.String(250), nullable=False),
        sa.Column("normalized", sa.String(350), nullable=False),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), sa.ForeignKey("documents.id")),
        sa.Column("source_line", sa.Integer()),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("validated_by", sa.Uuid(), sa.ForeignKey("users.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('PENDING','VALIDATED','REJECTED')", name="alias_status"),
        sa.CheckConstraint("status <> 'VALIDATED' OR validated_by IS NOT NULL", name="alias_reviewer"),
        sa.CheckConstraint("language IN ('fr','ar','darija','mixed','und')", name="alias_language"),
        sa.CheckConstraint("(source_document_id IS NULL AND source_line IS NULL) OR (source_document_id IS NOT NULL AND source_line >= 0 AND source_line IS NOT NULL)", name="alias_document_source"),
    )
    op.create_index("ix_product_aliases_lookup", "product_aliases", ["normalized", "supplier_id"],
                    postgresql_where=sa.text("status = 'VALIDATED'"))
    op.create_index("uq_product_aliases_context", "product_aliases", ["product_id", "supplier_id", "normalized", "language"],
                    unique=True, postgresql_nulls_not_distinct=True, postgresql_where=sa.text("status = 'VALIDATED'"))


def downgrade():
    op.drop_table("product_aliases")
