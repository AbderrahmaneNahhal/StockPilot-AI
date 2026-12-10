from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.domain import InputSchema, audit
from app.modules.auth.permissions import PERMISSIONS
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.intelligent_search import intelligent_match
from app.modules.catalog.match_repository import PostgresCandidates, find_supplier, load_candidates
from app.modules.catalog.match_text import designation
from app.modules.catalog.matching import MatchInput, rank_candidate
from app.modules.documents.schemas import ReviewValues


class MatchConfirmation(InputSchema):
    version: int = Field(ge=1)
    product_id: UUID
    acknowledge_conflict: bool = False
    alias_scope: Literal["supplier", "global"] | None = None


def inputs(session, doc, index):
    if not get_settings().document_matching_enabled:
        raise HTTPException(404, "Le rapprochement catalogue est indisponible.")
    if not doc.review or doc.status not in {"REVIEW", "VALIDATED"}:
        raise HTTPException(409, "Ce document est indisponible pour la revue catalogue.")
    review = ReviewValues.model_validate(doc.review)
    if not 0 <= index < len(review.lines):
        raise HTTPException(404, "Ligne du document introuvable.")
    line = review.lines[index]
    supplier = find_supplier(session, review.header.supplier)
    return MatchInput(line.description or "", line.reference, line.packaging, supplier.id if supplier else None), supplier


def lookup(session, doc, index, search):
    line, supplier = inputs(session, doc, index)
    store = PostgresCandidates(session)
    answer = intelligent_match(session, line, store)
    source_line = doc.review["source_lines"][index]
    extracted = doc.extraction["lines"][source_line].get("description", {}) if source_line is not None else {}
    manual = []
    if search:
        products = store.candidates(MatchInput(search, search, supplier_id=line.supplier_id))
        products.extend(store.candidates(MatchInput(search, supplier_id=line.supplier_id)))
        seen: set[UUID] = set()
        for product in sorted(products, key=lambda item: (-max(item.sources.values(), default=0), item.sku)):
            if product.id not in seen:
                manual.append({"product_id": product.id, "sku": product.sku, "name": product.name})
                seen.add(product.id)
            if len(manual) >= 12:
                break
    return {**answer, "original_extracted": extracted.get("raw") or extracted.get("value"),
            "supplier": {"id": supplier.id, "name": supplier.name} if supplier else None,
            "confirmed": (doc.checks or {}).get("catalog_confirmations", {}).get(str(index)), "manual_candidates": manual}


def record(session, user, doc, index, data: MatchConfirmation):
    line, supplier = inputs(session, doc, index)
    found = load_candidates(session, {data.product_id})
    if not found:
        raise HTTPException(422, "Sélectionnez un produit actif du catalogue.")
    product = found[0]
    store = PostgresCandidates(session)
    result = intelligent_match(session, line, store)
    candidate = next((item for item in result["candidates"] if item["product_id"] == product.id), None)
    if candidate is None:
        product.sources["manual"] = 1.0
        candidate = rank_candidate(product, line, designation(line.description), store.brands(line.description))
    proposed = result["proposed_product_id"]
    conflict = bool(candidate["conflicts"] or result["state"] == "CONTRADICTORY" or
                    (result["state"] == "EXACT" and product.id != proposed))
    if conflict and not data.acknowledge_conflict:
        raise HTTPException(422, "Confirmez avoir vérifié les informations contradictoires.")

    alias_id = None
    if data.alias_scope:
        if "catalog.write" not in PERMISSIONS[user.role]:
            raise HTTPException(403, "Votre rôle ne permet pas de valider un alias.")
        if conflict or not result["normalized"] or len(result["normalized"]) > 350:
            raise HTTPException(422, "Corrigez la désignation et les contradictions avant de valider un alias.")
        if data.alias_scope == "supplier" and not supplier:
            raise HTTPException(422, "Identifiez le fournisseur avant de valider un alias fournisseur.")
        alias_supplier = supplier.id if data.alias_scope == "supplier" else None
        alias_id = session.scalar(insert(ProductAlias).values(
            product_id=product.id, supplier_id=alias_supplier, original=line.description,
            normalized=result["normalized"], language=result["language"], source="document_review",
            source_document_id=doc.id, source_line=index, status="VALIDATED", validated_by=user.id,
        ).on_conflict_do_nothing().returning(ProductAlias.id))
        if alias_id:
            audit(session, user.id, "product_alias", alias_id, "catalog.alias.validate", {
                "product_id": str(product.id), "document_id": str(doc.id), "line": index,
                "supplier_id": str(alias_supplier) if alias_supplier else None,
            })
        else:
            alias_id = session.scalar(select(ProductAlias.id).where(
                ProductAlias.product_id == product.id, ProductAlias.supplier_id == alias_supplier,
                ProductAlias.normalized == result["normalized"], ProductAlias.language == result["language"],
                ProductAlias.status == "VALIDATED",
            ))

    confirmations = dict(doc.checks.get("catalog_confirmations", {}))
    before = confirmations.get(str(index))
    doc.version += 1
    chosen_pack = candidate["packaging"] if not candidate["conflicts"] else None
    confirmations[str(index)] = {
        "product_id": str(product.id), "sku": product.sku, "name": product.name,
        "packaging_id": str(chosen_pack["id"]) if chosen_pack else None,
        "designation": result["original"], "normalized": result["normalized"], "language": result["language"],
        "supplier_id": str(line.supplier_id) if line.supplier_id else None, "proposal_state": result["state"],
        "candidate_sources": candidate["sources"], "acknowledged_conflict": conflict,
        "candidates": jsonable_encoder(result["candidates"]), "alerts": result["alerts"],
        "alias_id": str(alias_id) if alias_id else None,
        "confirmed_by": str(user.id), "confirmed_at": datetime.now(timezone.utc).isoformat(), "version": doc.version,
    }
    doc.checks = {**doc.checks, "catalog_confirmations": confirmations}
    audit(session, user.id, "document", doc.id, "document.match.confirm", {
        "line": index, "before": before, "after": confirmations[str(index)], "version": doc.version,
    })
    session.commit()


def retain_confirmations(old_review, new_review, checks):
    if old_review["header"].get("supplier") != new_review["header"].get("supplier"):
        return {}
    fields = ("reference", "description", "packaging")
    return {position: item for position, item in checks.get("catalog_confirmations", {}).items()
            if (index := int(position)) < len(new_review["lines"])
            and new_review["source_lines"][index] == old_review["source_lines"][index]
            and all(new_review["lines"][index].get(key) == old_review["lines"][index].get(key) for key in fields)}
