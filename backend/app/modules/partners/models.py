from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Timestamps
from app.db.base import Base


class Contact(Timestamps):
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    name_key: Mapped[str] = mapped_column(String(200), index=True)
    contact_name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(40), default="", index=True)
    whatsapp: Mapped[str] = mapped_column(String(40), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(String(1000), default="")
    city: Mapped[str] = mapped_column(String(120), default="", index=True)
    classification: Mapped[str] = mapped_column(String(80), default="", index=True)
    tax_identifier: Mapped[str] = mapped_column(String(120), default="")
    ice: Mapped[str] = mapped_column(String(120), default="")
    internal_notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true(), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class Customer(Contact, Base):
    __tablename__ = "customers"
    customer_type: Mapped[str] = mapped_column(String(20), default="PROFESSIONAL", index=True)
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), unique=True)
    payment_methods: Mapped[list[str]] = mapped_column(JSONB, default=list)
    credit_limit: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    payment_days: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="MAD")
    commercial_notes: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (
        CheckConstraint("customer_type IN ('INDIVIDUAL','PROFESSIONAL')", name="valid_type"),
        CheckConstraint("credit_limit IS NULL OR credit_limit >= 0", name="positive_credit"),
        CheckConstraint(
            "payment_days IS NULL OR payment_days BETWEEN 0 AND 3650", name="valid_days"
        ),
    )


class Supplier(Contact, Base):
    __tablename__ = "suppliers"
    country: Mapped[str] = mapped_column(String(120), default="Maroc", index=True)


class ProductSupplier(Timestamps, Base):
    __tablename__ = "product_suppliers"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), index=True)
    supplier_id: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"), index=True)
    reference: Mapped[str] = mapped_column(String(120), default="")
    reference_key: Mapped[str] = mapped_column(String(120), default="")
    designation: Mapped[str] = mapped_column(String(200), default="")
    packaging_id: Mapped[UUID | None] = mapped_column(index=True)
    last_purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    price_packaging_id: Mapped[UUID | None] = mapped_column(index=True)
    currency: Mapped[str] = mapped_column(String(3), default="MAD")
    minimum_order_quantity: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    lead_time_days: Mapped[int | None] = mapped_column(Integer)
    is_preferred: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    supplier: Mapped[Supplier] = relationship(lazy="selectin")

    @property
    def supplier_name(self):
        return self.supplier.name

    @property
    def supplier_code(self):
        return self.supplier.code

    __table_args__ = (
        ForeignKeyConstraint(
            ["packaging_id", "product_id"],
            ["product_packagings.id", "product_packagings.product_id"],
        ),
        ForeignKeyConstraint(
            ["price_packaging_id", "product_id"],
            ["product_packagings.id", "product_packagings.product_id"],
        ),
        Index(
            "uq_supplier_reference",
            "supplier_id",
            "reference_key",
            unique=True,
            postgresql_where=text("reference_key <> ''"),
        ),
        Index(
            "uq_product_supplier_reference",
            "product_id",
            "supplier_id",
            "reference_key",
            unique=True,
        ),
        Index(
            "uq_preferred_supplier",
            "product_id",
            unique=True,
            postgresql_where=text("is_preferred AND is_active"),
        ),
        CheckConstraint(
            "last_purchase_price IS NULL OR (last_purchase_price >= 0 AND price_packaging_id IS NOT NULL)",
            name="valid_reference_price",
        ),
        CheckConstraint(
            "minimum_order_quantity IS NULL OR (minimum_order_quantity > 0 AND packaging_id IS NOT NULL)",
            name="valid_minimum",
        ),
        CheckConstraint(
            "lead_time_days IS NULL OR lead_time_days BETWEEN 0 AND 3650", name="valid_lead_time"
        ),
    )
