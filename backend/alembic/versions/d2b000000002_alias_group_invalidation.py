"""Invalidate shared global alias projections across the affected products."""

from alembic import op

revision = "d2b000000002"
down_revision = "d2b000000001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE FUNCTION invalidate_catalog_alias_groups() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE labels text[];
        DECLARE affected uuid[];
        BEGIN
            labels := ARRAY[CASE WHEN TG_OP <> 'INSERT' AND OLD.supplier_id IS NULL THEN OLD.normalized END,
                            CASE WHEN TG_OP <> 'DELETE' AND NEW.supplier_id IS NULL THEN NEW.normalized END];
            SELECT array_agg(id ORDER BY id) INTO affected FROM (
                SELECT id FROM products WHERE id IN (
                    SELECT product_id FROM product_aliases WHERE supplier_id IS NULL AND normalized=ANY(labels)
                ) ORDER BY id FOR NO KEY UPDATE
            ) AS products_with_alias;
            UPDATE product_embeddings SET state='STALE'
                WHERE product_id=ANY(affected) AND source_kind='combined' AND state='READY';
            RETURN NULL;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER catalogue_embedding_alias_groups AFTER INSERT OR UPDATE OR DELETE ON product_aliases
          FOR EACH ROW EXECUTE FUNCTION invalidate_catalog_alias_groups()
    """)


def downgrade():
    op.execute("DROP TRIGGER catalogue_embedding_alias_groups ON product_aliases")
    op.execute("DROP FUNCTION invalidate_catalog_alias_groups()")
