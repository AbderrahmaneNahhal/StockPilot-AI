"""Stock initial : fichiers, lots privés et HMAC réutilisés de la Phase 1B."""

from collections import defaultdict
from datetime import timedelta
import hashlib
import hmac
from uuid import UUID, uuid4
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from app.core.config import get_settings
from app.core.domain import audit, commit
from app.modules.auth.security import now
from app.modules.catalog.models import Product
from app.modules.transfers.models import ImportBatch
from app.modules.transfers.service import signature
from .models import StockBalance, StockLocation
from .schemas import OperationLine, OperationInput
from . import service


def analyze(session, rows):
    products = {p.sku: p for p in session.scalars(select(Product))}
    locations = {l.code: l for l in session.scalars(select(StockLocation))}
    balances = {(b.product_id, b.location_id): b for b in session.scalars(select(StockBalance))}
    normalized, issues, seen, snapshots = [], [], set(), []
    for row in rows:
        data = row["data"]
        try:
            p = products.get(data.get("sku", "").strip().upper())
            l = locations.get(data.get("location", "").strip().upper())
            if not p or not p.is_active or not l or not l.is_active:
                raise ValueError("Produit ou emplacement absent ou archivé.")
            packs = [
                pack
                for pack in p.packagings
                if pack.name == data.get("packaging", "").strip()
                or str(pack.id) == data.get("packaging", "").strip()
            ]
            if len(packs) != 1:
                raise ValueError("Conditionnement inconnu. Utiliser son nom exact ou son UUID.")
            pack = packs[0]
            line = OperationLine(
                product_id=p.id,
                packaging_id=pack.id,
                quantity=data.get("quantity"),
                state=data.get("state"),
                factor=pack.factor,
                packaging_version=pack.version,
                reason=data.get("reason", ""),
            )
            service.normalized(p, line)
            if len(data.get("reason", "").strip()) < 3 or len(data["reason"]) > 1000:
                raise ValueError("Motif obligatoire, de 3 à 1 000 caractères.")
            key = (p.id, l.id, line.state)
            if key in seen:
                raise ValueError("Doublon produit/emplacement/état dans ce fichier.")
            seen.add(key)
            balance = balances.get((p.id, l.id))
            if balance and (
                balance.initialized
                or balance.version
                or balance.saleable
                or balance.damaged
                or balance.quarantine
            ):
                raise ValueError(
                    "Couple déjà mouvementé : utiliser un inventaire ou un mouvement correctif."
                )
            normalized.append(
                {
                    "row": row["row"],
                    "location_id": str(l.id),
                    "reason": data["reason"],
                    "line": line.model_dump(mode="json"),
                }
            )
            snapshots.append(
                [
                    str(p.id),
                    p.is_active,
                    str(l.id),
                    l.is_active,
                    str(pack.id),
                    str(pack.factor),
                    pack.version,
                    pack.is_active,
                    balance.version if balance else 0,
                ]
            )
        except (ValueError, HTTPException, ArithmeticError) as error:
            message = (
                error.detail
                if isinstance(error, HTTPException)
                else (
                    "Quantité ou conversion invalide."
                    if isinstance(error, ValidationError)
                    else str(error)
                )
            )
            issues.append(
                {
                    "row": row["row"],
                    "column": "Stock initial",
                    "level": "error",
                    "code": "invalid",
                    "message": message,
                }
            )
    return (
        normalized,
        {
            "new_products": len(normalized),
            "existing_products": 0,
            "duplicates": 0,
            "invalid_rows": len(issues),
            "updates": 0,
            "skipped": 0,
            "pending_taxonomies": [],
            "analysis_ms": 0,
            "validation_ms": 0,
            "errors": len(issues),
            "warnings": 0,
            "total_rows": len(rows),
            "valid_products": len(normalized),
            "creations": len(normalized),
            "issues": issues,
            "sample": [
                {
                    "row": r["row"],
                    "identifier": rows[i]["data"].get("sku", ""),
                    "name": r["reason"],
                    "action": "INITIAL_STOCK",
                }
                for i, r in enumerate(normalized[:10])
            ],
        },
        service.digest(snapshots),
    )


def preview(session, filename, raw, rows, actor):
    _, report, fingerprint = analyze(session, rows)
    batch = ImportBatch(
        id=uuid4(),
        user_id=actor.id,
        kind="initial_stock",
        filename=filename.replace("\\", "/").split("/")[-1][:200],
        mode="CREATE",
        status="PREVIEW",
        file_digest=hashlib.sha256(raw).hexdigest(),
        integrity=signature(rows, {}, fingerprint),
        database_digest=fingerprint,
        expires_at=now() + timedelta(minutes=get_settings().import_expiry_minutes),
        payload=rows,
        options={},
        report=report,
        row_count=len(rows),
    )
    session.add(batch)
    audit(
        session,
        actor.id,
        "import_batch",
        batch.id,
        "preview",
        {"kind": "initial_stock", "rows": len(rows), "errors": report["errors"]},
    )
    commit(session)
    return batch


def execute(session, batch, data, actor):
    if not data.confirmed or batch.status != "PREVIEW" or batch.report["errors"]:
        service.refuse("Lot invalide, non confirmé ou déjà exécuté.")
    if batch.expires_at <= now():
        service.refuse("Lot expiré.", 410)
    if not hmac.compare_digest(data.integrity, batch.integrity) or not hmac.compare_digest(
        batch.integrity, signature(batch.payload, batch.options, batch.database_digest)
    ):
        service.refuse("Intégrité du lot invalide.")
    normalized, report, fingerprint = analyze(session, batch.payload)
    if report["errors"] or fingerprint != batch.database_digest:
        service.refuse("Stock ou conditionnement modifié depuis l’aperçu. Relancer l’analyse.")
    # Verrouiller tous les couples dans un ordre commun, avant de créer le premier bon.
    service.locked_balances(
        session,
        [
            (
                UUID(r["line"]["product_id"]),
                UUID(r["location_id"]),
            )
            for r in normalized
        ],
        actor,
    )
    _, report, fingerprint = analyze(session, batch.payload)
    if report["errors"] or fingerprint != batch.database_digest:
        service.refuse("Les données ont changé pendant la confirmation.")
    operations = []
    try:
        groups = defaultdict(list)
        for row in normalized:
            groups[row["location_id"]].append(row)
        for place, lines in sorted(groups.items()):
            # Chaque motif de ligne reste dans le registre ; le bon référence le lot privé.
            payload = OperationInput(
                idempotency_key=uuid4(),
                type="INITIAL_STOCK",
                destination_id=place,
                reason="Comptage initial confirmé, lot " + str(batch.id),
                document_reference=str(batch.id),
                lines=[r["line"] for r in lines],
                confirmed=True,
            )
            result = service.operate(session, payload, actor, do_commit=False)
            operations.append(str(result["id"]))
        batch.status = "COMPLETED"
        batch.result = {
            "created": len(normalized),
            "updated": 0,
            "skipped": 0,
            "errors": 0,
            "operations": operations,
        }
        batch.payload = []
        audit(
            session,
            actor.id,
            "import_batch",
            batch.id,
            "complete",
            {"kind": "initial_stock", "created": len(normalized)},
        )
        commit(session)
    except Exception:
        session.rollback()
        failed = session.get(ImportBatch, batch.id)
        failed.status = "FAILED"
        failed.result = {"created": 0, "errors": 1}
        failed.payload = []
        commit(session)
        raise HTTPException(
            409, "Import annulé intégralement ; aucun stock initial appliqué."
        ) from None
    return batch
