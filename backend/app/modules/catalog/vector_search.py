"""Versioned exact search in PostgreSQL with a caller-supplied local encoder."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from typing import Protocol
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from app.db.schema import has_tables

from app.modules.catalog.models import Product


@dataclass(frozen=True)
class Space:
    model: str
    revision: str
    dimensions: int
    preprocessing: str

    def __post_init__(self):
        if isinstance(self.dimensions, bool) or not 1 <= self.dimensions <= 2048:
            raise ValueError("Dimension vectorielle hors limites.")
        if not all((self.model, self.revision, self.preprocessing)):
            raise ValueError("L’espace nécessite un modèle, une révision et un prétraitement.")

    @property
    def key(self):
        return sha256(json.dumps([self.model, self.revision, self.dimensions, self.preprocessing], separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Source:
    key: str
    kind: str
    modality: str
    content: str | bytes
    supplier_id: UUID | None = None

    @property
    def fingerprint(self):
        content = self.content.encode() if isinstance(self.content, str) else self.content
        header = json.dumps([self.key, self.kind, self.modality, str(self.supplier_id)]).encode()
        return sha256(header + b"\0" + content).hexdigest()


class TextEncoder(Protocol):
    def text(self, values: Sequence[str], *, query: bool) -> list[list[float]]: ...


class ImageEncoder(Protocol):
    def images(self, values: Sequence) -> list[list[float]]: ...


def vector_literal(space: Space, values: Sequence[float]) -> str:
    if len(values) != space.dimensions or not all(isfinite(value) and abs(value) < 1e19 for value in values) or not any(abs(value) >= 1e-30 for value in values):
        raise ValueError("Vecteur de dimension incorrecte, nul ou non fini.")
    return "[" + ",".join(format(value, ".9g") for value in values) + "]"


class VectorStore:
    def __init__(self, session: Session):
        self.session = session

    def state(self, product_id: UUID, space: Space):
        return {row.source_key: (row.content_sha256, row.state) for row in self.session.execute(text("""
            SELECT source_key, content_sha256, state FROM product_embeddings
            WHERE product_id=:product AND space_key=:space
        """), {"product": product_id, "space": space.key})}

    def publish(self, product_id: UUID, space: Space, planned: Sequence[Source],
                generated: dict[str, Sequence[float]], read_current: Callable[[], Sequence[Source]]) -> bool:
        """Publish one product atomically after checking the sources again under its row lock."""
        if has_tables(self.session.connection(), "document_worker_health"):
            active = self.session.scalar(text("SELECT public.lock_catalog_embedding_source(:id)"), {"id": product_id})
        else:
            active = self.session.scalar(select(Product.is_active).where(Product.id == product_id).with_for_update(key_share=True))
        current = read_current() if active else []
        if {row.key: row.fingerprint for row in planned} != {row.key: row.fingerprint for row in current}:
            return False
        existing = self.state(product_id, space)
        for source in planned:
            before = existing.get(source.key)
            params = {"product": product_id, "space": space.key, "source": source.key, "hash": source.fingerprint}
            if before and before[0] == source.fingerprint:
                if before[1] == "STALE":
                    self.session.execute(text("""
                        UPDATE product_embeddings SET state='READY'
                        WHERE product_id=:product AND space_key=:space AND source_key=:source AND content_sha256=:hash
                    """), params)
                continue
            values = vector_literal(space, generated[source.key])
            self.session.execute(text("""
                INSERT INTO product_embeddings (product_id,space_key,source_key,source_kind,supplier_id,
                    modality,model,revision,preprocessing,dimensions,content_sha256,state,embedding)
                VALUES (:product,:space,:source,:kind,:supplier,:modality,:model,:revision,:preprocessing,
                    :dimensions,:hash,'READY',CAST(:vector AS vector))
                ON CONFLICT (product_id,space_key,source_key) DO UPDATE SET
                    supplier_id=EXCLUDED.supplier_id, source_kind=EXCLUDED.source_kind, modality=EXCLUDED.modality,
                    content_sha256=EXCLUDED.content_sha256, state='READY', embedding=EXCLUDED.embedding, calculated_at=now()
            """), {**params, "kind": source.kind, "supplier": source.supplier_id, "modality": source.modality,
                    "model": space.model, "revision": space.revision, "preprocessing": space.preprocessing,
                    "dimensions": space.dimensions, "vector": values})
        self.session.execute(text("""
            UPDATE product_embeddings SET state='STALE' WHERE product_id=:product AND space_key=:space
              AND state='READY' AND NOT (source_key = ANY(CAST(:live_keys AS varchar[])))
        """), {"product": product_id, "space": space.key, "live_keys": [row.key for row in planned]})
        return True

    def search(self, space: Space, values: Sequence[float], *, kinds: Sequence[str], supplier_id: UUID | None = None,
               category_id: UUID | None = None, limit=8) -> list[dict]:
        if not 1 <= limit <= 50 or not kinds:
            raise ValueError("Limite ou sources vectorielles invalides.")
        rows = self.session.execute(text("""
            SELECT product_id,source_key,source_kind,supplier_id,distance FROM (
                SELECT DISTINCT ON (e.product_id) e.product_id,e.source_key,e.source_kind,e.supplier_id,
                    e.embedding <=> CAST(:vector AS vector) AS distance
                FROM product_embeddings e JOIN products p ON p.id=e.product_id
                WHERE e.space_key=:space AND e.model=:model AND e.revision=:revision
                    AND e.preprocessing=:preprocessing AND e.dimensions=:dimensions AND e.state='READY' AND p.is_active
                    AND e.source_kind=ANY(CAST(:kinds AS varchar[]))
                    AND (e.supplier_id IS NULL OR e.supplier_id=CAST(:supplier AS uuid))
                    AND (CAST(:category AS uuid) IS NULL OR p.category_id=CAST(:category AS uuid))
                ORDER BY e.product_id, distance, e.source_key
            ) AS candidates ORDER BY distance,product_id LIMIT :limit
        """), {"vector": vector_literal(space, values), "space": space.key, "model": space.model,
                "revision": space.revision, "preprocessing": space.preprocessing, "dimensions": space.dimensions,
                "kinds": list(kinds), "supplier": supplier_id, "category": category_id, "limit": limit})
        return [{**dict(row), "similarity": 1 - row["distance"]} for row in rows.mappings()]
