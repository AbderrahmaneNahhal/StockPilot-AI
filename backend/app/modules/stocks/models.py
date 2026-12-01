from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
from app.core.models import Timestamps

Q = Numeric(30, 6)


class StockLocation(Timestamps, Base):
    __tablename__ = "stock_locations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    type: Mapped[str] = mapped_column(String(20))
    address: Mapped[str] = mapped_column(String(500), default="")
    description: Mapped[str] = mapped_column(String(1000), default="")
    vehicle_plate: Mapped[str] = mapped_column(String(40), default="")
    responsible_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    sales_agent_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("type IN ('WAREHOUSE','VEHICLE')", name="location_type"),)


class StockBalance(Base):
    __tablename__ = "stock_balances"
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("stock_locations.id"), primary_key=True)
    saleable: Mapped[Decimal] = mapped_column(Q, default=0, server_default="0")
    damaged: Mapped[Decimal] = mapped_column(Q, default=0, server_default="0")
    quarantine: Mapped[Decimal] = mapped_column(Q, default=0, server_default="0")
    reserved: Mapped[Decimal] = mapped_column(Q, default=0, server_default="0")
    version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    initialized: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    __table_args__ = (
        CheckConstraint(
            "saleable >= 0 AND damaged >= 0 AND quarantine >= 0 AND reserved >= 0 AND reserved <= saleable",
            name="stock_nonnegative",
        ),
    )


class StockOperation(Base):
    __tablename__ = "stock_operations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    idempotency_key: Mapped[UUID] = mapped_column(unique=True)
    digest: Mapped[str] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(30), index=True)
    reason: Mapped[str] = mapped_column(String(1000))
    document_reference: Mapped[str] = mapped_column(String(150), default="")
    supplier_id: Mapped[UUID | None] = mapped_column(ForeignKey("suppliers.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reversal_of: Mapped[UUID | None] = mapped_column(ForeignKey("stock_operations.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="VALIDATED", server_default="VALIDATED")
    __table_args__ = (CheckConstraint("status = 'VALIDATED'", name="validated_operation"),)


class StockMovement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    operation_id: Mapped[UUID] = mapped_column(ForeignKey("stock_operations.id"), index=True)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), index=True)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("stock_locations.id"), index=True)
    packaging_id: Mapped[UUID] = mapped_column(ForeignKey("product_packagings.id"))
    packaging_name: Mapped[str] = mapped_column(String(80))
    packaging_unit: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[Decimal] = mapped_column(Q)
    factor: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    packaging_version: Mapped[int] = mapped_column(Integer)
    normalized_quantity: Mapped[Decimal] = mapped_column(Q)
    reason: Mapped[str] = mapped_column(String(1000), default="", server_default="")
    saleable_delta: Mapped[Decimal] = mapped_column(Q)
    damaged_delta: Mapped[Decimal] = mapped_column(Q)
    quarantine_delta: Mapped[Decimal] = mapped_column(Q)
    __table_args__ = (
        CheckConstraint(
            "factor > 0 AND quantity >= 0 AND normalized_quantity >= 0", name="movement_quantity"
        ),
    )


class StockReservation(Timestamps, Base):
    __tablename__ = "stock_reservations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    idempotency_key: Mapped[UUID] = mapped_column(unique=True)
    digest: Mapped[str] = mapped_column(String(64))
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), index=True)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("stock_locations.id"), index=True)
    packaging_id: Mapped[UUID] = mapped_column(ForeignKey("product_packagings.id"))
    quantity: Mapped[Decimal] = mapped_column(Q)
    factor: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    packaging_version: Mapped[int] = mapped_column(Integer)
    remaining: Mapped[Decimal] = mapped_column(Q)
    reason: Mapped[str] = mapped_column(String(1000))
    external_reference: Mapped[str] = mapped_column(String(150), default="")
    customer_id: Mapped[UUID | None] = mapped_column(ForeignKey("customers.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    __table_args__ = (
        CheckConstraint(
            "remaining >= 0 AND remaining <= quantity * factor AND status IN ('ACTIVE','RELEASED','EXPIRED')",
            name="reservation_valid",
        ),
    )


class StockReservationEvent(Base):
    __tablename__ = "stock_reservation_events"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reservation_id: Mapped[UUID] = mapped_column(ForeignKey("stock_reservations.id"), index=True)
    idempotency_key: Mapped[UUID] = mapped_column(unique=True)
    quantity: Mapped[Decimal] = mapped_column(Q)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class StockInventory(Timestamps, Base):
    __tablename__ = "stock_inventories"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    location_id: Mapped[UUID] = mapped_column(ForeignKey("stock_locations.id"), index=True)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(25), default="DRAFT")
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    operation_id: Mapped[UUID | None] = mapped_column(ForeignKey("stock_operations.id"))
    reason: Mapped[str] = mapped_column(String(1000))
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT','IN_PROGRESS','PENDING_VALIDATION','VALIDATED','CANCELLED')",
            name="inventory_status",
        ),
    )


class StockInventoryLine(Base):
    __tablename__ = "stock_inventory_lines"
    inventory_id: Mapped[UUID] = mapped_column(ForeignKey("stock_inventories.id"), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    balance_version: Mapped[int | None] = mapped_column(Integer)
    theoretical: Mapped[dict | None] = mapped_column(JSONB)
    counted: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str] = mapped_column(String(1000), default="")


class StockThreshold(Base):
    __tablename__ = "stock_thresholds"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), index=True)
    location_id: Mapped[UUID | None] = mapped_column(ForeignKey("stock_locations.id"), index=True)
    minimum: Mapped[Decimal] = mapped_column(Q)
    target: Mapped[Decimal | None] = mapped_column(Q)
    __table_args__ = (
        UniqueConstraint("product_id", "location_id", postgresql_nulls_not_distinct=True),
        CheckConstraint(
            "minimum >= 0 AND (target IS NULL OR target >= minimum)", name="threshold_valid"
        ),
    )
