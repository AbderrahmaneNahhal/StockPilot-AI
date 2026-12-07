import unicodedata
from functools import wraps
from typing import Generic, Literal, TypeVar
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.models import AuditEvent

T = TypeVar("T")
NameSort = Literal["name", "name_desc"]
ProductSort = Literal["name", "name_desc", "sku", "sku_desc", "newest"]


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


def name_order(name_key, item_id, sort: NameSort):
    # La clé est déjà normalisée par l'application. Une collation explicite
    # fixe l'ordre de cette clé quel que soit le fournisseur de la base.
    key = name_key.collate("C")
    if sort == "name_desc":
        return key.desc(), item_id.desc()
    return key, item_id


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
