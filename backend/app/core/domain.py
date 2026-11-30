import unicodedata
from functools import wraps
from typing import Generic, TypeVar
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.models import AuditEvent

T = TypeVar("T")


class InputSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


def normalize_name(value: str) -> str:
    return " ".join(
        "".join(
            char
            for char in unicodedata.normalize("NFKD", value.casefold())
            if not unicodedata.combining(char)
        ).split()
    )


def audit(
    session: Session,
    actor_id: UUID | None,
    entity_type: str,
    entity_id: UUID,
    action: str,
    changes: dict,
) -> None:
    session.add(
        AuditEvent(
            actor_id=actor_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            changes=changes,
        )
    )


def commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            409, "Cette référence existe déjà ou une contrainte métier est violée."
        ) from None


def database_conflicts(function):
    @wraps(function)
    def guarded(session: Session, *args, **kwargs):
        try:
            return function(session, *args, **kwargs)
        except IntegrityError:
            session.rollback()
            raise HTTPException(
                409, "Cette référence existe déjà ou une contrainte métier est violée."
            ) from None

    return guarded
