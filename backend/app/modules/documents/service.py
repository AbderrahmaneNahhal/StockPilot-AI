import os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, load_only

from app.core.config import get_settings
from app.core.domain import audit
from app.core.models import AuditEvent
from app.modules.auth.models import User
from app.modules.auth.permissions import PERMISSIONS
from app.modules.documents.catalog_review import retain_confirmations
from app.modules.documents.checks import check_document
from app.modules.documents.decode import ERRORS, sync_directory
from app.modules.documents.models import Document, DocumentAttempt
from app.modules.documents.schemas import Extraction, ReviewInput, ReviewValues, ValidateInput
from app.modules.documents.storage import original, stage_upload, upload_directory


def can_manage(user: User | None) -> bool:
    return bool(user and user.is_active and "documents.manage" in PERMISSIONS[user.role])


def require_documents(user: User) -> None:
    if not can_manage(user):
        raise HTTPException(403, "Votre rôle ne permet pas l’accès aux documents.")


def access_scope(user: User) -> list:
    require_documents(user)
    return [] if user.role == "ADMIN" else [Document.owner_id == user.id]


def get_document(session: Session, user: User, document_id: UUID, *, lock: bool = False) -> Document:
    query = select(Document).where(Document.id == document_id, *access_scope(user))
    if lock:
        query = query.with_for_update()
    doc = session.scalar(query)
    if doc is None:
        raise HTTPException(404, "Document introuvable.")
    return doc


def add_document(session: Session, user: User, upload: UploadFile) -> tuple[Document, bool]:
    require_documents(user)
    # Authentication used the request DB session. Release its connection before decoding.
    session.rollback()
    with upload_directory() as temporary:
        source, name, size, sha, media, pages = stage_upload(upload, Path(temporary))
        require_documents(user)
        doc_id = uuid4()
        created = session.scalar(insert(Document).values(
            id=doc_id, owner_id=user.id, filename=name, size=size, sha256=sha, media_type=media,
            page_count=pages, status="QUEUED", pages_done=0, attempt_count=0,
            max_attempts=get_settings().document_max_attempts, version=1,
        ).on_conflict_do_nothing(constraint="uq_documents_owner_sha").returning(Document.id))
        if created is None:
            existing = session.scalar(select(Document).where(Document.owner_id == user.id, Document.sha256 == sha))
            return existing, False
        path = original(doc_id)
        path.parent.mkdir(mode=0o700)
        os.replace(source, path)
        sync_directory(path.parent)
        sync_directory(path.parent.parent)
        audit(session, user.id, "document", doc_id, "document.upload", {"bytes": size, "pages": pages})
        session.commit()
        return session.get(Document, doc_id), True


def list_documents(session: Session, user: User, q: str, status, kind, page: int, page_size: int):
    conditions = access_scope(user)
    if status:
        conditions.append(Document.status == status)
    if kind:
        conditions.append(Document.document_type == kind)
    if q:
        contains = f"%{q.replace('!', '!!').replace('%', '!%').replace('_', '!_')}%"
        conditions.append(Document.filename.ilike(contains, escape="!"))
    total = session.scalar(select(func.count()).select_from(Document).where(*conditions))
    docs = session.scalars(select(Document).options(load_only(
        Document.id, Document.filename, Document.media_type, Document.document_type, Document.created_at,
        Document.status, Document.page_count, Document.pages_done, Document.version,
    )).where(*conditions).order_by(Document.created_at.desc(), Document.id.desc()).offset((page - 1) * page_size).limit(page_size))
    return {"items": [summary(doc) for doc in docs], "page": page, "page_size": page_size, "total": total}


def summary(doc: Document) -> dict:
    return {key: getattr(doc, key) for key in (
        "id", "filename", "media_type", "document_type", "created_at", "status", "page_count", "pages_done", "version",
    )}


def current_attempt(session: Session, doc: Document) -> DocumentAttempt | None:
    return session.scalar(select(DocumentAttempt).where(
        DocumentAttempt.document_id == doc.id, DocumentAttempt.number == doc.attempt_count,
    )) if doc.attempt_count else None


def detail(session: Session, doc: Document) -> dict:
    attempts = session.scalars(select(DocumentAttempt).where(DocumentAttempt.document_id == doc.id).order_by(DocumentAttempt.number.desc()))
    corrections = session.execute(
        select(AuditEvent.created_at, AuditEvent.actor_id, AuditEvent.changes, User.display_name)
        .outerjoin(User, User.id == AuditEvent.actor_id)
        .where(AuditEvent.entity_id == doc.id, AuditEvent.entity_type == "document", AuditEvent.action == "document.correct")
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(20)
    ) if doc.review else []
    return {
        **summary(doc), "sha256": doc.sha256, "size": doc.size, "max_attempts": doc.max_attempts,
        "matching_enabled": get_settings().document_matching_enabled,
        "extraction": doc.extraction, "review": doc.review, "checks": doc.checks,
        "validated_at": doc.validated_at, "validated_version": doc.validated_version, "validated_by": doc.validated_by,
        "attempts": [
            {"number": attempt.number, "status": attempt.status, "error_code": attempt.error_code,
             "error": ERRORS.get(attempt.error_code), "started_at": attempt.started_at, "finished_at": attempt.finished_at}
            for attempt in attempts
        ],
        "corrections": [
            {"created_at": date, "actor_id": actor, "actor": name, "changes": changes}
            for date, actor, changes, name in corrections
        ],
    }


def retry(session: Session, user: User, document_id: UUID) -> Document:
    doc = get_document(session, user, document_id, lock=True)
    if doc.status != "FAILED" or doc.attempt_count >= doc.max_attempts:
        raise HTTPException(409, "Ce document ne peut plus être relancé.")
    if not can_manage(session.get(User, doc.owner_id)):
        raise HTTPException(409, "Le propriétaire du document ne dispose plus des droits requis.")
    doc.status = "QUEUED"
    doc.pages_done = 0
    doc.version += 1
    audit(session, user.id, "document", doc.id, "document.retry", {"version": doc.version})
    session.commit()
    return doc


def checked(session: Session, result: Extraction, values: ReviewValues) -> dict:
    checks = check_document(session, values)
    for name, field in result.header.items():
        if field.state == "AMBIGUOUS" and getattr(values.header, name) is None:
            checks["issues"].append({"code": "AMBIGUOUS_FIELD", "message": "Le document comporte une valeur ambiguë ou contradictoire.", "line": None, "field": name})
    for index, source in enumerate(values.source_lines):
        if source is None:
            continue
        for name, field in result.lines[source].items():
            if field.state == "AMBIGUOUS" and getattr(values.lines[index], name) is None:
                checks["issues"].append({"code": "AMBIGUOUS_FIELD", "message": "La valeur de cette ligne est ambiguë ou illisible.", "line": index, "field": name})
    if result.truncated:
        checks["issues"].append({"code": "TRUNCATED", "message": "La limite de lignes a été atteinte. Vérifiez la pièce intégralement.", "line": None, "field": None})
    return checks


def require_review(doc: Document, version: int) -> None:
    if doc.status != "REVIEW" or doc.version != version:
        raise HTTPException(409, "La version a changé. Rechargez le document avant de continuer.")


def correct(session: Session, user: User, document_id: UUID, data: ReviewInput) -> Document:
    doc = get_document(session, user, document_id, lock=True)
    require_review(doc, data.version)
    result = Extraction.model_validate(doc.extraction)
    if any(index is not None and index >= len(result.lines) for index in data.source_lines):
        raise HTTPException(422, "Une ligne pointe vers une preuve absente.")
    values = ReviewValues.model_validate(data.model_dump(exclude={"version"}))
    before = doc.review
    after = values.model_dump(mode="json")
    checks = checked(session, result, values)
    confirmations = retain_confirmations(before, after, doc.checks)
    if confirmations:
        checks["catalog_confirmations"] = confirmations
    if before == after and doc.checks == checks:
        return doc
    doc.review = after
    doc.document_type = values.header.document_type
    doc.checks = checks
    doc.version += 1
    changed_fields = [key for key in after if before[key] != after[key]]
    audit(session, user.id, "document", doc.id, "document.correct", {"version": doc.version, "fields": changed_fields})
    session.commit()
    return doc


def validate(session: Session, user: User, document_id: UUID, data: ValidateInput) -> Document:
    doc = get_document(session, user, document_id, lock=True)
    require_review(doc, data.version)
    if not doc.document_type:
        raise HTTPException(422, "Indiquez le type de pièce avant de valider.")
    if doc.checks["issues"] and not data.acknowledge_issues:
        raise HTTPException(422, "Confirmez avoir examiné les points à vérifier avant de valider.")
    doc.status = "VALIDATED"
    doc.validated_by = user.id
    doc.validated_at = datetime.now(timezone.utc)
    doc.validated_version = data.version
    doc.version += 1
    audit(session, user.id, "document", doc.id, "document.validate", {"version": data.version, "acknowledged_issues": len(doc.checks["issues"])})
    session.commit()
    return doc
