from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Timestamps
from app.db.base import Base


class ProductAlias(Timestamps, Base):
    __tablename__ = "product_aliases"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"))
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    original: Mapped[str] = mapped_column(String(250))
    normalized: Mapped[str] = mapped_column(String(350))
    language: Mapped[str] = mapped_column(String(8))
    source: Mapped[str] = mapped_column(String(24))
    source_document_id: Mapped[UUID | None] = mapped_column(ForeignKey("documents.id"))
    source_line: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12))
    validated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (
        CheckConstraint("status IN ('PENDING','VALIDATED','REJECTED')", name="alias_status"),
        CheckConstraint("status <> 'VALIDATED' OR validated_by IS NOT NULL", name="alias_reviewer"),
        CheckConstraint("language IN ('fr','ar','darija','mixed','und')", name="alias_language"),
        CheckConstraint("(source_document_id IS NULL AND source_line IS NULL) OR (source_document_id IS NOT NULL AND source_line >= 0 AND source_line IS NOT NULL)", name="alias_document_source"),
        Index("ix_product_aliases_lookup", "normalized", "supplier_id", postgresql_where=text("status = 'VALIDATED'")),
        Index("uq_product_aliases_context", "product_id", "supplier_id", "normalized", "language", unique=True,
              postgresql_nulls_not_distinct=True, postgresql_where=text("status = 'VALIDATED'")),
    )
