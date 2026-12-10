from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String, Table, Uuid, func
from sqlalchemy.types import UserDefinedType

from app.db.base import Base


class Vector(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **_):
        return "vector"


embeddings = Table(
    "product_embeddings", Base.metadata,
    Column("product_id", Uuid, ForeignKey("products.id"), primary_key=True),
    Column("space_key", String(64), primary_key=True),
    Column("source_key", String(110), primary_key=True),
    Column("source_kind", String(16), nullable=False),
    Column("supplier_id", Uuid, ForeignKey("suppliers.id")),
    Column("modality", String(5), nullable=False),
    Column("model", String(120), nullable=False),
    Column("revision", String(64), nullable=False),
    Column("preprocessing", String(64), nullable=False),
    Column("dimensions", Integer, nullable=False),
    Column("content_sha256", String(64), nullable=False),
    Column("calculated_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("state", String(5), nullable=False),
    Column("embedding", Vector(), nullable=False),
    CheckConstraint("source_kind IN ('name','enriched','combined','alias','image')", name="source_kind"),
    CheckConstraint("(modality = 'image' AND source_kind = 'image') OR (modality = 'text' AND source_kind <> 'image')", name="modality"),
    CheckConstraint("supplier_id IS NULL OR source_kind = 'alias'", name="scope"),
    CheckConstraint("state IN ('READY','STALE')", name="state"),
    CheckConstraint("dimensions BETWEEN 1 AND 2048 AND vector_dims(embedding) = dimensions AND vector_norm(embedding) > 0", name="valid_vector"),
    Index("ix_product_embeddings_lookup", "space_key", "state", "source_kind"),
)
