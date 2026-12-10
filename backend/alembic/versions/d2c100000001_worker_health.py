"""Expose worker freshness in the same database as the durable queue."""

import sqlalchemy as sa
from alembic import op

revision = "d2c100000001"
down_revision = "d2b000000002"
branch_labels = None
depends_on = None
INVALIDATORS = ("invalidate_catalog_embeddings", "invalidate_catalog_taxonomy_embeddings", "invalidate_catalog_alias_groups")


def upgrade():
    op.create_table(
        "document_worker_health",
        sa.Column("worker_id", sa.Uuid(), primary_key=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
    )
    for function in INVALIDATORS:
        op.execute(f"ALTER FUNCTION public.{function}() SECURITY DEFINER SET search_path TO pg_catalog, public, pg_temp")
        op.execute(f"REVOKE EXECUTE ON FUNCTION public.{function}() FROM PUBLIC")
    op.execute("""
        CREATE FUNCTION public.lock_catalog_embedding_source(uuid) RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path TO pg_catalog, pg_temp AS $$
            SELECT is_active FROM public.products WHERE id = $1 FOR NO KEY UPDATE
        $$
    """)
    op.execute("REVOKE EXECUTE ON FUNCTION public.lock_catalog_embedding_source(uuid) FROM PUBLIC")


def downgrade():
    op.execute("DROP FUNCTION public.lock_catalog_embedding_source(uuid)")
    for function in INVALIDATORS:
        op.execute(f"ALTER FUNCTION public.{function}() SECURITY INVOKER RESET search_path")
        op.execute(f"GRANT EXECUTE ON FUNCTION public.{function}() TO PUBLIC")
    op.drop_table("document_worker_health")
