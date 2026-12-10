"""Toutes les écritures métier passent par les mêmes verrous et le même registre."""

from collections import defaultdict
from decimal import Decimal, localcontext
import hashlib
import json
from functools import wraps
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from app.core.domain import audit, commit, database_conflicts
from app.modules.auth.models import User
from app.modules.auth.security import now
from app.modules.catalog.models import Product, ProductPackaging
from app.modules.partners.models import Customer, Supplier
from .models import (
    StockLocation,
    StockBalance,
    StockOperation,
    StockMovement,
    StockReservation,
    StockReservationEvent,
    StockInventory,
    StockInventoryLine,
    StockThreshold,
)

STATES = ("saleable", "damaged", "quarantine")


def stock_transaction(function):
    @wraps(function)
    def guarded(session, *args, **kwargs):
        try:
            return function(session, *args, **kwargs)
        except HTTPException:
            session.rollback()
            raise

    return guarded


def exact_quantities(function):
    @wraps(function)
    def exact(*args, **kwargs):
        with localcontext() as context:
            context.prec = 60
            return function(*args, **kwargs)

    return exact


def refuse(message, code=409):
    raise HTTPException(code, message)


def digest(data):
    return hashlib.sha256(
        json.dumps(data, default=str, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def key_lock(session, key):
    value = int.from_bytes(hashlib.sha256(str(key).encode()).digest()[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": value})


def location(session, id, actor, *, lock=False, active=False):
    query = select(StockLocation).where(StockLocation.id == id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    item = session.scalar(query)
    if not item:
        refuse("Emplacement introuvable.", 404)
    if actor.role == "CUSTOMER" or (
        actor.role == "SALES_AGENT" and (item.type != "VEHICLE" or item.sales_agent_id != actor.id)
    ):
        refuse("Cet emplacement ne vous est pas accessible.", 403)
    if active and not item.is_active:
        refuse("Cet emplacement est archivé.")
    return item


@database_conflicts
def save_location(session, data, actor, id=None):
    item = location(session, id, actor, lock=True) if id else StockLocation()
    values = data.model_dump()
    if id and (item.code != data.code or item.type != data.type):
        refuse("Le code et le type sont immuables. Créer un autre emplacement.")
    for field in ("responsible_id", "sales_agent_id"):
        if values[field]:
            user = session.scalar(select(User).where(User.id == values[field]).with_for_update())
            if (
                not user
                or not user.is_active
                or (field == "sales_agent_id" and user.role != "SALES_AGENT")
            ):
                refuse("Responsable ou commercial actif invalide.", 422)
    if data.type != "VEHICLE" and (data.sales_agent_id or data.vehicle_plate):
        refuse("Affectation commerciale réservée aux véhicules.", 422)
    if id and not data.is_active:
        occupied = session.scalar(
            select(StockBalance.product_id)
            .where(
                StockBalance.location_id == id,
                (
                    StockBalance.saleable
                    + StockBalance.damaged
                    + StockBalance.quarantine
                    + StockBalance.reserved
                )
                > 0,
            )
            .limit(1)
        )
        pending = session.scalar(
            select(StockInventory.id)
            .where(
                StockInventory.location_id == id,
                StockInventory.status.in_(["IN_PROGRESS", "PENDING_VALIDATION"]),
            )
            .limit(1)
        )
        if occupied or pending:
            refuse("Archivage impossible : stock, réservation ou inventaire en cours.")
    for key, value in values.items():
        setattr(item, key, value)
    session.add(item)
    session.flush()
    audit(
        session,
        actor.id,
        "stock_location",
        item.id,
        "update" if id else "create",
        {"fields": list(values)},
    )
    commit(session)
    return item


def locked_balances(session, pairs, actor, *, allow_archived=False):
    pairs = sorted(set(pairs), key=lambda pair: (str(pair[1]), str(pair[0])))
    for loc in sorted({p[1] for p in pairs}, key=str):
        location(session, loc, actor, lock=True, active=not allow_archived)
    ids = sorted({p[0] for p in pairs}, key=str)
    products = {
        p.id: p
        for p in session.scalars(
            select(Product)
            .where(Product.id.in_(ids))
            .order_by(Product.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    if len(products) != len(ids) or (
        not allow_archived and any(not p.is_active for p in products.values())
    ):
        refuse("Produit absent ou archivé.", 422)
    if pairs:
        session.execute(
            insert(StockBalance)
            .values([{"product_id": p, "location_id": l} for p, l in pairs])
            .on_conflict_do_nothing()
        )
    balances = {
        (b.product_id, b.location_id): b
        for b in session.scalars(
            select(StockBalance)
            .where(
                StockBalance.product_id.in_(ids),
                StockBalance.location_id.in_({p[1] for p in pairs}),
            )
            .order_by(StockBalance.location_id, StockBalance.product_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    return products, {pair: balances[pair] for pair in pairs}


def normalized(product, line):
    pack = next((p for p in product.packagings if p.id == line.packaging_id), None)
    if not pack or not pack.is_active:
        refuse("Conditionnement absent ou inactif.", 422)
    if pack.factor != line.factor or pack.version != line.packaging_version:
        refuse("Le conditionnement a changé. Actualiser la conversion et confirmer à nouveau.")
    return pack, reference_quantity(line.quantity, pack.factor)


@exact_quantities
def reference_quantity(quantity, factor):
    converted = quantity * factor
    if converted != converted.quantize(Decimal("0.000001")) or converted >= Decimal("1e24"):
        refuse("Conversion non représentable à six décimales, aucun arrondi autorisé.", 422)
    return converted


@exact_quantities
def add_delta(session, operation, balance, pack, quantity, normalized_quantity, deltas, reason=""):
    for state, delta in zip(STATES, deltas):
        value = getattr(balance, state) + delta
        if value >= Decimal("1e24"):
            refuse("Capacité numérique du stock dépassée, aucun arrondi appliqué.", 422)
        if value < 0 or (state == "saleable" and value < balance.reserved):
            refuse("Stock disponible insuffisant : les réservations sont protégées.")
        setattr(balance, state, value)
    balance.version += 1
    session.add(
        StockMovement(
            operation_id=operation.id,
            product_id=balance.product_id,
            location_id=balance.location_id,
            packaging_id=pack.id,
            packaging_name=pack.name,
            packaging_unit=pack.unit,
            quantity=quantity,
            factor=pack.factor,
            packaging_version=pack.version,
            normalized_quantity=normalized_quantity,
            reason=reason,
            saleable_delta=deltas[0],
            damaged_delta=deltas[1],
            quarantine_delta=deltas[2],
        )
    )


def operation_view(session, operation, actor, *, summary=False):
    entries = list(
        session.scalars(
            select(StockMovement)
            .where(StockMovement.operation_id == operation.id)
            .order_by(StockMovement.id)
        )
    )
    if actor.role == "SALES_AGENT":
        allowed = set(
            session.scalars(
                select(StockLocation.id).where(
                    StockLocation.type == "VEHICLE", StockLocation.sales_agent_id == actor.id
                )
            )
        )
        entries = [e for e in entries if e.location_id in allowed]
        if not entries:
            refuse("Ce mouvement ne vous est pas accessible.", 403)
    for id in {e.location_id for e in entries}:
        location(session, id, actor)
    entry_count = len(entries)
    if summary:
        entries = entries[:3]
    products = {
        p.id: p
        for p in session.scalars(
            select(Product).where(Product.id.in_({e.product_id for e in entries}))
        )
    }
    places = {
        p.id: p
        for p in session.scalars(
            select(StockLocation).where(StockLocation.id.in_({e.location_id for e in entries}))
        )
    }
    users = session.get(User, operation.actor_id)
    return {
        "id": operation.id,
        "reference": operation.reference,
        "type": operation.type,
        "status": operation.status,
        "reason": operation.reason,
        "document_reference": operation.document_reference,
        "actor": users.display_name,
        "created_at": operation.created_at,
        "reversal_of": operation.reversal_of,
        "entry_count": entry_count,
        "entries": [
            dict(
                id=e.id,
                product_id=e.product_id,
                sku=products[e.product_id].sku,
                product_name=products[e.product_id].name,
                location_id=e.location_id,
                location=places[e.location_id].name,
                packaging_id=e.packaging_id,
                packaging_name=e.packaging_name,
                quantity=str(e.quantity),
                factor=str(e.factor),
                packaging_version=e.packaging_version,
                line_reason=e.reason,
                normalized_quantity=str(e.normalized_quantity),
                saleable_delta=str(e.saleable_delta),
                damaged_delta=str(e.damaged_delta),
                quarantine_delta=str(e.quarantine_delta),
            )
            for e in entries
        ],
    }


def new_operation(session, key, kind, reason, actor, fingerprint, **values):
    identifier = uuid4()
    item = StockOperation(
        id=identifier,
        reference="STK-" + identifier.hex[:16].upper(),
        idempotency_key=key,
        type=kind,
        reason=reason,
        actor_id=actor.id,
        digest=fingerprint,
        **values,
    )
    session.add(item)
    session.flush()
    return item


def existing_operation(session, key, actor, fingerprint):
    key_lock(session, key)
    old = session.scalar(select(StockOperation).where(StockOperation.idempotency_key == key))
    if old and (old.actor_id != actor.id or old.digest != fingerprint):
        refuse("Clé de confirmation déjà utilisée pour une autre demande.")
    return old


@database_conflicts
@stock_transaction
@exact_quantities
def operate(session, data, actor, *, preview=False, do_commit=True):
    if data.type == "DISPOSAL" and actor.role != "ADMIN":
        refuse("La sortie définitive exige un administrateur.", 403)
    fingerprint = digest(data.model_dump(mode="json"))
    old = existing_operation(session, data.idempotency_key, actor, fingerprint)
    if old:
        return operation_view(session, old, actor)
    kind = data.type
    incoming = kind in ("INITIAL_STOCK", "STOCK_IN")
    if incoming and (not data.destination_id or data.source_id):
        refuse("Une entrée exige uniquement une destination.", 422)
    if not incoming and (not data.source_id or (kind != "TRANSFER" and data.destination_id)):
        refuse("Cette opération exige uniquement une source.", 422)
    if kind == "TRANSFER" and (not data.destination_id or data.source_id == data.destination_id):
        refuse("Le transfert exige deux emplacements distincts.", 422)
    if data.supplier_id and (
        not incoming
        or not (supplier := session.get(Supplier, data.supplier_id))
        or not supplier.is_active
    ):
        refuse("Fournisseur actif invalide pour cette entrée.", 422)
    places = {v for v in (data.source_id, data.destination_id) if v}
    products, balances = locked_balances(
        session, [(line.product_id, l) for line in data.lines for l in places], actor
    )
    if kind == "INITIAL_STOCK" and any(
        b.initialized or b.version or b.saleable or b.damaged or b.quarantine
        for b in balances.values()
    ):
        refuse(
            "Ce couple produit/emplacement possède déjà un historique. Utiliser un mouvement ou un inventaire."
        )
    converted = [(line, *normalized(products[line.product_id], line)) for line in data.lines]
    op = new_operation(
        session,
        data.idempotency_key,
        kind,
        data.reason,
        actor,
        fingerprint,
        document_reference=data.document_reference,
        supplier_id=data.supplier_id,
    )
    for line, pack, quantity in converted:
        state = line.state.lower()
        delta = [Decimal(0)] * 3
        delta[STATES.index(state)] = quantity
        if incoming:
            balance = balances[line.product_id, data.destination_id]
            add_delta(session, op, balance, pack, line.quantity, quantity, delta, line.reason)
            if kind == "INITIAL_STOCK":
                balance.initialized = True
        elif kind in ("STOCK_OUT", "DISPOSAL", "TRANSFER"):
            if kind == "STOCK_OUT" and state != "saleable":
                refuse(
                    "Les sorties non commercialisables passent par la destruction justifiée.", 422
                )
            add_delta(
                session,
                op,
                balances[line.product_id, data.source_id],
                pack,
                line.quantity,
                quantity,
                [-d for d in delta],
            )
            if kind == "TRANSFER":
                add_delta(
                    session,
                    op,
                    balances[line.product_id, data.destination_id],
                    pack,
                    line.quantity,
                    quantity,
                    delta,
                )
        else:
            if kind in ("DAMAGE", "QUARANTINE"):
                if state != "saleable":
                    refuse("Sélectionner le stock commercialisable pour le changement d’état.", 422)
                delta = [
                    -quantity,
                    quantity if kind == "DAMAGE" else Decimal(0),
                    quantity if kind == "QUARANTINE" else Decimal(0),
                ]
            else:
                if state == "saleable":
                    refuse("Choisir le stock endommagé ou en quarantaine à récupérer.", 422)
                delta = [-d for d in delta]
                delta[0] = quantity
            add_delta(
                session,
                op,
                balances[line.product_id, data.source_id],
                pack,
                line.quantity,
                quantity,
                delta,
            )
    audit(
        session,
        actor.id,
        "stock_operation",
        op.id,
        kind,
        {"lines": len(data.lines), "preview": preview},
    )
    session.flush()
    result = operation_view(session, op, actor)
    if do_commit and not preview:
        commit(session)
    return result


@database_conflicts
@stock_transaction
@exact_quantities
def reverse(session, id, data, actor):
    fingerprint = digest({"reversal": str(id), **data.model_dump(mode="json")})
    old = existing_operation(session, data.idempotency_key, actor, fingerprint)
    if old:
        return operation_view(session, old, actor)
    original = session.get(StockOperation, id)
    if not original or original.type == "REVERSAL":
        refuse("Opération introuvable ou contrepassation non réversible.", 404)
    if session.scalar(select(StockOperation.id).where(StockOperation.reversal_of == id)):
        refuse("Cette opération a déjà été contrepassée.")
    entries = list(session.scalars(select(StockMovement).where(StockMovement.operation_id == id)))
    _, balances = locked_balances(
        session, [(e.product_id, e.location_id) for e in entries], actor, allow_archived=True
    )
    op = new_operation(
        session, data.idempotency_key, "REVERSAL", data.reason, actor, fingerprint, reversal_of=id
    )
    # Regrouper les deltas avant contrôle évite un résultat dépendant de l’ordre des lignes.
    totals = defaultdict(lambda: [Decimal(0)] * 3)
    for e in entries:
        for i, state in enumerate(STATES):
            totals[e.product_id, e.location_id][i] -= getattr(e, state + "_delta")
    for pair, delta in totals.items():
        balance = balances[pair]
        if any(
            getattr(balance, s) + d < (balance.reserved if s == "saleable" else 0)
            for s, d in zip(STATES, delta)
        ):
            refuse("Contrepassation impossible : quantités consommées ou réservées.")
    for e in entries:
        # Copie des instantanés d’origine, même après modification du facteur actuel.
        balance = balances[e.product_id, e.location_id]
        for state in STATES:
            setattr(balance, state, getattr(balance, state) - getattr(e, state + "_delta"))
        balance.version += 1
        session.add(
            StockMovement(
                operation_id=op.id,
                product_id=e.product_id,
                location_id=e.location_id,
                packaging_id=e.packaging_id,
                packaging_name=e.packaging_name,
                packaging_unit=e.packaging_unit,
                quantity=e.quantity,
                factor=e.factor,
                packaging_version=e.packaging_version,
                normalized_quantity=e.normalized_quantity,
                saleable_delta=-e.saleable_delta,
                damaged_delta=-e.damaged_delta,
                quarantine_delta=-e.quarantine_delta,
            )
        )
    audit(session, actor.id, "stock_operation", op.id, "REVERSAL", {"original_id": str(id)})
    commit(session)
    return operation_view(session, op, actor)


@database_conflicts
@stock_transaction
@exact_quantities
def reserve(session, data, actor):
    key_lock(session, data.idempotency_key)
    fingerprint = digest(data.model_dump(mode="json"))
    old = session.scalar(
        select(StockReservation).where(StockReservation.idempotency_key == data.idempotency_key)
    )
    if old:
        if old.actor_id != actor.id or old.digest != fingerprint:
            refuse("Clé de réservation déjà utilisée.")
        return old
    if data.expires_at and (data.expires_at.tzinfo is None or data.expires_at <= now()):
        refuse("La date d’expiration doit être future et inclure son fuseau.", 422)
    if data.customer_id and (
        not (customer := session.get(Customer, data.customer_id)) or not customer.is_active
    ):
        refuse("Client actif introuvable.", 422)
    products, balances = locked_balances(session, [(data.product_id, data.location_id)], actor)
    pack, quantity = normalized(products[data.product_id], data)
    balance = balances[data.product_id, data.location_id]
    if balance.saleable - balance.reserved < quantity:
        refuse("Stock disponible insuffisant pour cette réservation.")
    balance.reserved += quantity
    balance.version += 1
    item = StockReservation(
        **data.model_dump(exclude={"factor", "packaging_version"}),
        factor=pack.factor,
        packaging_version=pack.version,
        remaining=quantity,
        actor_id=actor.id,
        digest=fingerprint,
    )
    session.add(item)
    session.flush()
    audit(session, actor.id, "stock_reservation", item.id, "create", {})
    commit(session)
    return item


@database_conflicts
@stock_transaction
@exact_quantities
def release(session, id, data, actor, *, expired=False):
    key_lock(session, data.idempotency_key)
    item = session.scalar(
        select(StockReservation)
        .where(StockReservation.id == id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not item:
        refuse("Réservation introuvable.", 404)
    location(session, item.location_id, actor)
    old = session.scalar(
        select(StockReservationEvent).where(
            StockReservationEvent.idempotency_key == data.idempotency_key
        )
    )
    if old:
        if (
            old.reservation_id != id
            or old.actor_id != actor.id
            or old.reason != data.reason
            or (data.quantity is not None and old.quantity != data.quantity)
        ):
            refuse("Clé de libération déjà utilisée pour une autre demande.")
        return item
    if item.status != "ACTIVE" or (expired and (not item.expires_at or item.expires_at > now())):
        refuse("Réservation inactive ou non expirée.")
    _, balances = locked_balances(
        session, [(item.product_id, item.location_id)], actor, allow_archived=True
    )
    quantity = item.remaining if data.quantity is None else data.quantity
    if quantity > item.remaining:
        refuse("Libération supérieure à la quantité réservée.")
    item.remaining -= quantity
    balance = balances[item.product_id, item.location_id]
    balance.reserved -= quantity
    balance.version += 1
    if item.remaining == 0:
        item.status = "EXPIRED" if expired else "RELEASED"
    session.add(
        StockReservationEvent(
            reservation_id=id,
            idempotency_key=data.idempotency_key,
            quantity=quantity,
            actor_id=actor.id,
            reason=data.reason,
        )
    )
    audit(
        session,
        actor.id,
        "stock_reservation",
        id,
        "expire" if expired else "release",
        {"quantity": str(quantity)},
    )
    commit(session)
    return item


def inventory_view(session, item, actor):
    location(session, item.location_id, actor)
    lines = session.execute(
        select(StockInventoryLine, Product.sku, Product.name)
        .join(Product, Product.id == StockInventoryLine.product_id)
        .where(StockInventoryLine.inventory_id == item.id)
        .order_by(Product.sku.collate("C"), Product.id)
    ).all()
    return dict(
        id=item.id,
        reference=item.reference,
        location_id=item.location_id,
        status=item.status,
        reason=item.reason,
        opened_at=item.opened_at,
        closed_at=item.closed_at,
        operation_id=item.operation_id,
        lines=[
            dict(
                product_id=l.product_id,
                sku=sku,
                name=name,
                theoretical=l.theoretical,
                counted=l.counted,
                reason=l.reason,
                differences=(
                    {s: str(Decimal(l.counted[s]) - Decimal(l.theoretical[s])) for s in STATES}
                    if l.counted and l.theoretical
                    else None
                ),
            )
            for l, sku, name in lines
        ],
    )


@database_conflicts
def create_inventory(session, data, actor):
    location(session, data.location_id, actor, active=True)
    query = select(Product.id).where(Product.is_active)
    if data.product_ids:
        query = query.where(Product.id.in_(data.product_ids))
    elif data.category_id:
        query = query.where(Product.category_id == data.category_id)
    else:
        refuse("Choisir des produits ou une catégorie pour cet inventaire partiel.", 422)
    ids = list(session.scalars(query.limit(10001)))
    if not ids or len(ids) > 10000 or (data.product_ids and set(ids) != set(data.product_ids)):
        refuse("Sélection vide, inactive ou trop volumineuse.", 422)
    identifier = uuid4()
    item = StockInventory(
        id=identifier,
        reference="INV-" + identifier.hex[:16].upper(),
        location_id=data.location_id,
        actor_id=actor.id,
        reason=data.reason,
    )
    session.add(item)
    session.flush()
    session.add_all([StockInventoryLine(inventory_id=item.id, product_id=p) for p in ids])
    audit(session, actor.id, "stock_inventory", item.id, "create", {"lines": len(ids)})
    commit(session)
    return inventory_view(session, item, actor)


@database_conflicts
@stock_transaction
@exact_quantities
def inventory_action(session, id, action, actor, *, product_id=None, data=None):
    item = session.scalar(
        select(StockInventory)
        .where(StockInventory.id == id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not item:
        refuse("Inventaire introuvable.", 404)
    location(session, item.location_id, actor)
    if item.status in ("VALIDATED", "CANCELLED"):
        refuse("Inventaire déjà clôturé.")
    lines = list(
        session.scalars(select(StockInventoryLine).where(StockInventoryLine.inventory_id == id))
    )
    if action == "cancel":
        item.status, item.closed_at = "CANCELLED", now()
    elif action == "count":
        if item.status != "IN_PROGRESS":
            refuse("Ouvrir l’inventaire avant de compter.")
        line = next((l for l in lines if l.product_id == product_id), None)
        if not line:
            refuse("Produit hors de cet inventaire.", 404)
        line.counted = {s: str(getattr(data, s)) for s in STATES}
        line.reason = data.reason
    elif action == "submit":
        if item.status != "IN_PROGRESS" or any(l.counted is None for l in lines):
            refuse("Chaque ligne doit être comptée explicitement, y compris les zéros.")
        item.status = "PENDING_VALIDATION"
    elif action in ("open", "validate"):
        expected = "DRAFT" if action == "open" else "PENDING_VALIDATION"
        if item.status != expected:
            refuse("Transition d’inventaire invalide.")
        products, balances = locked_balances(
            session, [(l.product_id, item.location_id) for l in lines], actor
        )
        if action == "open":
            for l in lines:
                b = balances[l.product_id, item.location_id]
                l.balance_version = b.version
                l.theoretical = {s: str(getattr(b, s)) for s in STATES}
            item.status, item.opened_at = "IN_PROGRESS", now()
        else:
            if actor.role != "ADMIN":
                refuse("La validation des écarts exige un administrateur.", 403)
            if any(
                l.counted is None
                or balances[l.product_id, item.location_id].version != l.balance_version
                for l in lines
            ):
                refuse(
                    "Stock modifié depuis l’ouverture ou comptage incomplet. Annuler puis ouvrir un inventaire de rapprochement."
                )
            op = new_operation(
                session,
                uuid4(),
                "INVENTORY_ADJUSTMENT",
                item.reason,
                actor,
                digest({"inventory": str(id)}),
            )
            for l in lines:
                b = balances[l.product_id, item.location_id]
                delta = [Decimal(l.counted[s]) - getattr(b, s) for s in STATES]
                if any(delta):
                    pack = next(p for p in products[l.product_id].packagings if p.is_reference)
                    add_delta(
                        session,
                        op,
                        b,
                        pack,
                        max(abs(d) for d in delta),
                        max(abs(d) for d in delta),
                        delta,
                    )
            item.status, item.closed_at, item.operation_id = "VALIDATED", now(), op.id
    else:
        refuse("Transition inconnue.", 422)
    audit(
        session,
        actor.id,
        "stock_inventory",
        id,
        action,
        {"product_id": str(product_id) if product_id else None},
    )
    commit(session)
    return inventory_view(session, item, actor)


def reconcile(session):
    ledger = {
        (p, l): (s, d, q)
        for p, l, s, d, q in session.execute(
            select(
                StockMovement.product_id,
                StockMovement.location_id,
                func.sum(StockMovement.saleable_delta),
                func.sum(StockMovement.damaged_delta),
                func.sum(StockMovement.quarantine_delta),
            ).group_by(StockMovement.product_id, StockMovement.location_id)
        )
    }
    reservations = {
        (p, l): r
        for p, l, r in session.execute(
            select(
                StockReservation.product_id,
                StockReservation.location_id,
                func.sum(StockReservation.remaining),
            )
            .where(StockReservation.status == "ACTIVE")
            .group_by(StockReservation.product_id, StockReservation.location_id)
        )
    }
    mismatches = []
    balances = {(b.product_id, b.location_id): b for b in session.scalars(select(StockBalance))}
    for pair in set(balances) | set(ledger) | set(reservations):
        b = balances.get(pair)
        if (
            not b
            or tuple(getattr(b, s) for s in STATES) != ledger.get(pair, (0, 0, 0))
            or b.reserved != reservations.get(pair, 0)
        ):
            mismatches.append({"product_id": str(pair[0]), "location_id": str(pair[1])})
    return {
        "consistent": not mismatches,
        "balances_checked": len(balances),
        "mismatches": mismatches,
    }
