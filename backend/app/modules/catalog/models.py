from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Timestamps
from app.db.base import Base


class Category(Timestamps, Base):
    __tablename__ = "categories"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class Brand(Timestamps, Base):
    __tablename__ = "brands"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(120), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class Product(Timestamps, Base):
    __tablename__ = "products"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    name_key: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    category_id: Mapped[UUID] = mapped_column(ForeignKey("categories.id"), index=True)
    brand_id: Mapped[UUID | None] = mapped_column(ForeignKey("brands.id"), index=True)
    supplier_reference: Mapped[str | None] = mapped_column(String(120))
    characteristics: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    pieces_per_box: Mapped[int | None] = mapped_column(Integer)
    image_key: Mapped[str | None] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), index=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    category: Mapped[Category] = relationship(lazy="selectin")
    brand: Mapped[Brand | None] = relationship(lazy="selectin")
    packagings: Mapped[list["ProductPackaging"]] = relationship(
        back_populates="product", lazy="selectin", order_by="ProductPackaging.factor"
    )
    __table_args__ = (
        CheckConstraint("pieces_per_box IS NULL OR pieces_per_box > 0", name="positive_pieces"),
        Index(
            "ix_products_name_trgm",
            "name_key",
            postgresql_using="gin",
            postgresql_ops={"name_key": "gin_trgm_ops"},
        ),
    )

    @property
    def has_image(self) -> bool:
        return self.image_key is not None


class ProductPackaging(Timestamps, Base):
    __tablename__ = "product_packagings"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(80))
    unit: Mapped[str] = mapped_column(String(20))
    factor: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    is_reference: Mapped[bool] = mapped_column(Boolean)
    is_saleable: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    product: Mapped[Product] = relationship(back_populates="packagings")
    barcodes: Mapped[list["Barcode"]] = relationship(
        back_populates="packaging", lazy="selectin", order_by="Barcode.created_at"
    )
    __table_args__ = (
        UniqueConstraint("id", "product_id", name="uq_packaging_id_product"),
        CheckConstraint("factor > 0", name="positive_factor"),
        CheckConstraint("NOT is_reference OR (factor = 1 AND is_active)", name="reference_factor"),
        CheckConstraint("unit IN ('BOX','CARTON','PACK','REAM','OTHER')", name="valid_unit"),
        CheckConstraint("version > 0", name="positive_version"),
        Index(
            "uq_packaging_reference",
            "product_id",
            unique=True,
            postgresql_where=text("is_reference"),
        ),
        Index("uq_packaging_name", "product_id", "name_key", unique=True),
    )


class Barcode(Timestamps, Base):
    __tablename__ = "barcodes"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    packaging_id: Mapped[UUID] = mapped_column(ForeignKey("product_packagings.id"), index=True)
    value: Mapped[str] = mapped_column(String(48), unique=True)
    kind: Mapped[str] = mapped_column(String(20))
    format: Mapped[str] = mapped_column(String(20))
    packaging: Mapped[ProductPackaging] = relationship(back_populates="barcodes")
    __table_args__ = (
        CheckConstraint("kind IN ('INTERNAL','MANUFACTURER')", name="valid_kind"),
        CheckConstraint("format IN ('CODE128','EAN13','EAN8','UPCA','ITF14')", name="valid_format"),
        CheckConstraint(
            "(kind = 'INTERNAL' AND value LIKE 'SP-%' AND format = 'CODE128') OR (kind = 'MANUFACTURER' AND value NOT LIKE 'SP-%')",
            name="separate_namespace",
        ),
    )
