from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.documents.models import Document, DocumentAttempt
from app.modules.documents.schemas import Extraction
from app.modules.auth.permissions import PERMISSIONS
from app.modules.documents.service import checked, current_attempt


@dataclass(frozen=True)
class Claim:
    document_id: UUID
    attempt_id: UUID
    media_type: str
    digest: str
    page_count: int


def owner_can_manage(session: Session, owner_id: UUID) -> bool:
    owner = session.execute(select(User.role, User.is_active).where(User.id == owner_id)).one_or_none()
    return bool(owner and owner.is_active and "documents.manage" in PERMISSIONS[owner.role])


def claim(session: Session) -> Claim | None:
    with session.begin():
        doc = session.scalar(select(Document).where(or_(
            Document.status == "QUEUED",
            and_(Document.status == "PROCESSING", Document.lease_until <= func.clock_timestamp()),
        )).order_by(Document.created_at, Document.id).limit(1).with_for_update(skip_locked=True))
        if doc is None:
            return None
        now = session.scalar(select(func.clock_timestamp()))
        if doc.status == "PROCESSING":
            previous = current_attempt(session, doc)
            previous.status, previous.error_code, previous.finished_at = "INTERRUPTED", "INTERRUPTED", now
        if doc.attempt_count >= doc.max_attempts:
            doc.status, doc.lease_until = "FAILED", None
            doc.version += 1
            return None
        doc.attempt_count += 1
        doc.version += 1
        attempt_id = uuid4()
        attempt = DocumentAttempt(id=attempt_id, document_id=doc.id, number=doc.attempt_count, status="RUNNING")
        session.add(attempt)
        if not owner_can_manage(session, doc.owner_id):
            doc.status, doc.lease_until, doc.pages_done = "FAILED", None, 0
            attempt.status, attempt.error_code, attempt.finished_at = "FAILED", "ACCESS_REVOKED", now
            return None
        doc.status, doc.pages_done = "PROCESSING", 0
        # Use the database clock and give termination/publication time after the wall-clock deadline.
        doc.lease_until = now + timedelta(seconds=get_settings().document_timeout_seconds + 15)
        return Claim(doc.id, attempt_id, doc.media_type, doc.sha256, doc.page_count)


def owned(session: Session, job: Claim) -> tuple[Document | None, DocumentAttempt | None]:
    doc = session.scalar(select(Document).where(Document.id == job.document_id).with_for_update())
    if not doc or doc.status != "PROCESSING" or doc.lease_until <= session.scalar(select(func.clock_timestamp())):
        return None, None
    attempt = current_attempt(session, doc)
    return (doc, attempt) if attempt and attempt.id == job.attempt_id and attempt.status == "RUNNING" else (None, None)


def progress(session: Session, job: Claim, pages_done: int) -> bool:
    with session.begin():
        doc, _ = owned(session, job)
        if doc is None:
            return False
        doc.pages_done = max(doc.pages_done, min(pages_done, doc.page_count))
        return True


def finish(session: Session, job: Claim, *, extraction: Extraction | None = None, error: str | None = None) -> bool:
    with session.begin():
        doc, attempt = owned(session, job)
        if doc is None:
            return False
        if not owner_can_manage(session, doc.owner_id):
            extraction, error = None, "ACCESS_REVOKED"
        if extraction is not None:
            if [page.page for page in extraction.pages] != list(range(1, doc.page_count + 1)):
                raise ValueError("Document page count differs from the stored original")
            review = extraction.values()
            checks = checked(session, extraction, review)
            now = session.scalar(select(func.clock_timestamp()))
            if doc.lease_until <= now:
                return False
            doc.extraction = extraction.model_dump(mode="json")
            doc.review = review.model_dump(mode="json")
            doc.checks = checks
            doc.document_type = review.header.document_type
            doc.pages_done = doc.page_count
            doc.status, attempt.status = "REVIEW", "SUCCEEDED"
        else:
            now = session.scalar(select(func.clock_timestamp()))
            if doc.lease_until <= now:
                return False
            if error == "INTERRUPTED":
                doc.status = "QUEUED" if doc.attempt_count < doc.max_attempts else "FAILED"
                doc.pages_done = 0
                attempt.status = "INTERRUPTED"
            else:
                doc.status, attempt.status = "FAILED", "FAILED"
            attempt.error_code = error or "PROCESS_FAILED"
        doc.lease_until = None
        doc.version += 1
        attempt.finished_at = now
        return True
