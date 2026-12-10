from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Timestamps
from app.db.base import Base


class DocumentWorkerHealth(Base):
    __tablename__ = "document_worker_health"

    worker_id: Mapped[UUID] = mapped_column(primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Document(Timestamps, Base):
    __tablename__ = "documents"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    filename: Mapped[str] = mapped_column(String(200))
    media_type: Mapped[str] = mapped_column(String(32))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int]
    page_count: Mapped[int]
    document_type: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16), default="QUEUED")
    pages_done: Mapped[int] = mapped_column(default=0)
    attempt_count: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int]
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(default=1)
    extraction: Mapped[dict | None] = mapped_column(JSONB)
    review: Mapped[dict | None] = mapped_column(JSONB)
    checks: Mapped[dict | None] = mapped_column(JSONB)
    validated_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validated_version: Mapped[int | None]

    __table_args__ = (
        UniqueConstraint("owner_id", "sha256", name="uq_documents_owner_sha"),
        CheckConstraint("status IN ('QUEUED','PROCESSING','REVIEW','FAILED','VALIDATED')", name="document_status"),
        CheckConstraint("(lease_until IS NOT NULL) = (status = 'PROCESSING')", name="document_lease"),
        CheckConstraint("pages_done BETWEEN 0 AND page_count AND page_count > 0", name="document_progress"),
        CheckConstraint("attempt_count BETWEEN 0 AND max_attempts AND max_attempts > 0", name="document_attempt_budget"),
        Index("ix_documents_owner_created", "owner_id", "created_at"),
        Index("ix_documents_queue", "created_at", "id", postgresql_where=text("status IN ('QUEUED','PROCESSING')")),
    )


class DocumentAttempt(Base):
    __tablename__ = "document_attempts"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(ForeignKey("documents.id"))
    number: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    error_code: Mapped[str | None] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("document_id", "number", name="uq_document_attempt_number"),
        CheckConstraint("status IN ('RUNNING','SUCCEEDED','FAILED','INTERRUPTED')", name="document_attempt_status"),
    )
