"""Add independently versioned pgvector catalogue representations."""

from alembic import op

revision = "d2b000000001"
down_revision = "d2a300000001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE product_embeddings (
            product_id uuid REFERENCES products(id), space_key varchar(64), source_key varchar(110),
            source_kind varchar(16) NOT NULL, supplier_id uuid REFERENCES suppliers(id),
            modality varchar(5) NOT NULL, model varchar(120) NOT NULL, revision varchar(64) NOT NULL,
            preprocessing varchar(64) NOT NULL, dimensions integer NOT NULL,
            content_sha256 varchar(64) NOT NULL, calculated_at timestamptz NOT NULL DEFAULT now(),
            state varchar(5) NOT NULL, embedding vector NOT NULL,
            CONSTRAINT pk_product_embeddings PRIMARY KEY (product_id, space_key, source_key),
            CONSTRAINT ck_product_embeddings_source_kind CHECK (source_kind IN ('name','enriched','combined','alias','image')),
            CONSTRAINT ck_product_embeddings_modality CHECK ((modality = 'image' AND source_kind = 'image') OR
                                                            (modality = 'text' AND source_kind <> 'image')),
            CONSTRAINT ck_product_embeddings_scope CHECK (supplier_id IS NULL OR source_kind = 'alias'),
            CONSTRAINT ck_product_embeddings_state CHECK (state IN ('READY','STALE')),
            CONSTRAINT ck_product_embeddings_valid_vector CHECK (dimensions BETWEEN 1 AND 2048 AND
                vector_dims(embedding) = dimensions AND vector_norm(embedding) > 0)
        )
    """)
    op.execute("CREATE INDEX ix_product_embeddings_lookup ON product_embeddings (space_key, state, source_kind)")
    op.execute("""
        CREATE FUNCTION invalidate_catalog_embeddings() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE affected uuid[];
        BEGIN
            IF TG_TABLE_NAME = 'products' THEN
                affected := ARRAY[NEW.id];
            ELSE
                affected := ARRAY[CASE WHEN TG_OP <> 'INSERT' THEN OLD.product_id END,
                                  CASE WHEN TG_OP <> 'DELETE' THEN NEW.product_id END];
            END IF;
            PERFORM id FROM products WHERE id = ANY(affected) ORDER BY id FOR NO KEY UPDATE;
            UPDATE product_embeddings SET state = 'STALE' WHERE product_id = ANY(affected) AND state = 'READY';
            RETURN NULL;
        END $$
    """)
    op.execute("""
        CREATE TRIGGER catalogue_embedding_product AFTER UPDATE OF name, sku, description, brand_id, category_id,
            characteristics, image_key, is_active ON products
            FOR EACH ROW WHEN (OLD IS DISTINCT FROM NEW) EXECUTE FUNCTION invalidate_catalog_embeddings()
    """)
    for table in ("product_aliases", "product_packagings"):
        op.execute(f"""
            CREATE TRIGGER catalogue_embedding_content AFTER INSERT OR UPDATE OR DELETE ON {table}
              FOR EACH ROW EXECUTE FUNCTION invalidate_catalog_embeddings()
        """)
    op.execute("""
        CREATE FUNCTION invalidate_catalog_taxonomy_embeddings() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE affected uuid[];
        BEGIN
            SELECT array_agg(id ORDER BY id) INTO affected FROM (
                SELECT id FROM products WHERE (TG_TABLE_NAME = 'brands' AND brand_id = NEW.id) OR
                    (TG_TABLE_NAME = 'categories' AND category_id = NEW.id) ORDER BY id FOR NO KEY UPDATE
            ) AS catalogued;
            UPDATE product_embeddings SET state = 'STALE' WHERE product_id = ANY(affected) AND state = 'READY';
            RETURN NULL;
        END $$
    """)
    for table in ("brands", "categories"):
        op.execute(f"""
            CREATE TRIGGER catalogue_embedding_taxonomy AFTER UPDATE OF name ON {table}
              FOR EACH ROW WHEN (OLD.name IS DISTINCT FROM NEW.name)
              EXECUTE FUNCTION invalidate_catalog_taxonomy_embeddings()
        """)


def downgrade():
    op.execute("DROP TRIGGER catalogue_embedding_taxonomy ON categories")
    op.execute("DROP TRIGGER catalogue_embedding_taxonomy ON brands")
    op.execute("DROP FUNCTION invalidate_catalog_taxonomy_embeddings()")
    op.execute("DROP TRIGGER catalogue_embedding_content ON product_packagings")
    op.execute("DROP TRIGGER catalogue_embedding_content ON product_aliases")
    op.execute("DROP TRIGGER catalogue_embedding_product ON products")
    op.execute("DROP FUNCTION invalidate_catalog_embeddings()")
    op.drop_table("product_embeddings")
