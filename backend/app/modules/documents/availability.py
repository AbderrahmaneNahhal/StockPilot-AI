from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.schema import IncompatibleSchema, inspect_schema
from app.modules.documents.models import DocumentWorkerHealth


def record_heartbeat(session, worker_id: UUID) -> None:
    message = insert(DocumentWorkerHealth).values(worker_id=worker_id, seen_at=func.clock_timestamp())
    session.execute(message.on_conflict_do_update(index_elements=[DocumentWorkerHealth.worker_id],
                                                  set_={"seen_at": message.excluded.seen_at}))


def document_status(session) -> str:
    mode = get_settings().documents_mode
    if mode == "disabled":
        return "disabled"
    try:
        capabilities = inspect_schema(session.connection())
        if not capabilities.documents:
            return "schema_unavailable"
        if mode == "paused":
            return "paused"
        if capabilities.worker_status:
            recent = select(DocumentWorkerHealth.worker_id).where(
                DocumentWorkerHealth.seen_at >= func.clock_timestamp() - text("INTERVAL '15 seconds'"),
            ).exists()
            if session.scalar(select(recent)):
                return "ready"
    except (SQLAlchemyError, IncompatibleSchema):
        return "schema_unavailable"
    return "worker_unavailable"


def require_admission(session) -> None:
    if document_status(session) != "ready":
        raise HTTPException(503, "Admission documentaire indisponible. Réessayez ultérieurement.",
                            headers={"Retry-After": "5"})
