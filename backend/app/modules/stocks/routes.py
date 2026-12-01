from typing import Annotated, Literal
from uuid import UUID, uuid4
from html import escape
from fastapi import APIRouter, Depends, Query, UploadFile, HTTPException
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select, or_, text
from app.core.domain import audit, commit
from app.modules.auth.permissions import Database, Admin, require
from app.modules.auth.models import User
from app.modules.catalog.models import Product
from app.modules.transfers.files import write_file
from . import service, queries, schemas as S
from .models import (
    StockLocation as L,
    StockOperation as O,
    StockReservation as R,
    StockInventory as I,
    StockThreshold as T,
)

Reader = Annotated[User, Depends(require("stocks.read"))]
Writer = Annotated[User, Depends(require("stocks.write"))]
router = APIRouter(prefix="/stock", tags=["Stocks et logistique"])


@router.get("/locations")
def places(
    actor: Reader,
    session: Database,
    q: str = Query("", max_length=150),
    status: Literal["active", "archived", "all"] = "active",
    type: Literal["WAREHOUSE", "VEHICLE"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(L).where(queries.scope(actor)).order_by(L.code)
    if status != "all":
        query = query.where(L.is_active == (status == "active"))
    if type:
        query = query.where(L.type == type)
    if q:
        query = query.where(
            or_(L.name.icontains(q, autoescape=True), L.code.icontains(q, autoescape=True))
        )
    return queries.page_query(session, query, page, page_size)


@router.get("/locations/{id}")
def place(id: UUID, actor: Reader, session: Database):
    return queries.public(service.location(session, id, actor))


@router.post("/locations", status_code=201)
def create_place(data: S.LocationInput, actor: Admin, session: Database):
    return queries.public(service.save_location(session, data, actor))


@router.put("/locations/{id}")
def update_place(id: UUID, data: S.LocationInput, actor: Admin, session: Database):
    return queries.public(service.save_location(session, data, actor, id))


@router.get("/balances")
def balances(
    actor: Reader,
    session: Database,
    q: str = Query("", max_length=200),
    location_id: UUID | None = None,
    category_id: UUID | None = None,
    state: Literal["all", "out", "low", "reserved", "damaged"] = "all",
    global_stock: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return queries.stock_page(
        session,
        actor,
        q=q,
        location_id=location_id,
        category_id=category_id,
        state=state,
        global_stock=global_stock,
        page=page,
        page_size=page_size,
    )


@router.get("/dashboard")
def dashboard(actor: Reader, session: Database):
    return queries.dashboard(session, actor)


@router.post("/operations/preview")
def preview(data: S.OperationInput, actor: Writer, session: Database):
    # SAVEPOINT : même validation que l’exécution, aucune écriture conservée.
    with session.begin_nested() as transaction:
        result = service.operate(session, data, actor, preview=True)
        transaction.rollback()
    return result


@router.post("/operations", status_code=201)
def operate(data: S.OperationInput, actor: Writer, session: Database):
    return service.operate(session, data, actor)


@router.get("/operations")
def operations(
    actor: Reader,
    session: Database,
    location_id: UUID | None = None,
    product_id: UUID | None = None,
    type: str | None = Query(None, max_length=30),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    if location_id:
        service.location(session, location_id, actor)
    return queries.page_query(
        session,
        queries.operations_query(actor, location_id=location_id, product_id=product_id, type=type),
        page,
        page_size,
        lambda o: service.operation_view(session, o, actor, summary=True),
    )


def get_operation(session, id):
    item = session.get(O, id)
    if not item:
        service.refuse("Mouvement introuvable.", 404)
    return item


@router.get("/operations/{id}")
def operation(id: UUID, actor: Reader, session: Database):
    return service.operation_view(session, get_operation(session, id), actor)


@router.post("/operations/{id}/reverse")
def reverse(id: UUID, data: S.ReverseInput, actor: Admin, session: Database):
    return service.reverse(session, id, data, actor)


@router.get("/operations/{id}/print", response_class=HTMLResponse)
def print_transfer(id: UUID, actor: Writer, session: Database):
    op = service.operation_view(session, get_operation(session, id), actor)
    if op["type"] != "TRANSFER":
        service.refuse("Ce document est réservé aux transferts.", 422)
    rows = "".join(
        "<tr>"
        + "".join(
            "<td>" + escape(str(e[k])) + "</td>"
            for k in (
                "sku",
                "product_name",
                "location",
                "packaging_name",
                "quantity",
                "saleable_delta",
                "damaged_delta",
                "quarantine_delta",
            )
        )
        + "</tr>"
        for e in op["entries"]
    )
    title = escape(op["reference"])
    return HTMLResponse(
        '<!doctype html><html lang="fr"><meta charset="utf-8"><title>Bon de transfert '
        + title
        + "</title><style>@page{size:A4;margin:15mm}body{font:12px Arial;color:#172f29}table{border-collapse:collapse;width:100%}td,th{padding:6px;border:1px solid #999}thead{display:table-header-group}tr{break-inside:avoid}@media print{button,.guide{display:none}}</style><h1>Bon de transfert "
        + title
        + "</h1><p>Document logistique interne</p><p>Date : "
        + escape(str(op["created_at"]))
        + " · Responsable : "
        + escape(op["actor"])
        + "</p><p>Motif : "
        + escape(op["reason"])
        + "</p><table><thead><tr><th>SKU</th><th>Produit</th><th>Emplacement</th><th>Conditionnement</th><th>Quantité saisie</th><th>Δ commercialisable</th><th>Δ endommagé</th><th>Δ quarantaine</th></tr></thead><tbody>"
        + rows
        + '</tbody></table><p class="guide">Imprimer en A4 ou enregistrer en PDF. Désactiver les en-têtes et pieds de page du navigateur. Les deltas négatifs désignent la source, les positifs la destination.</p><button onclick="window.print()">Imprimer / PDF</button></html>',
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/reservations", status_code=201)
def reserve(data: S.ReservationInput, actor: Writer, session: Database):
    return queries.public(service.reserve(session, data, actor))


@router.get("/reservations")
def reservations(
    actor: Reader,
    session: Database,
    location_id: UUID | None = None,
    status: Literal["ACTIVE", "RELEASED", "EXPIRED"] | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = (
        select(R)
        .join(L, L.id == R.location_id)
        .where(queries.scope(actor))
        .order_by(R.created_at.desc())
    )
    if location_id:
        service.location(session, location_id, actor)
        query = query.where(R.location_id == location_id)
    if status:
        query = query.where(R.status == status)

    def view(item):
        values = queries.public(item)
        values["sku"] = session.get(Product, item.product_id).sku
        if actor.role == "SALES_AGENT":
            for k in ("customer_id", "digest", "idempotency_key"):
                values.pop(k, None)
        return values

    return queries.page_query(session, query, page, page_size, view)


@router.get("/reservations/{id}")
def reservation(id: UUID, actor: Reader, session: Database):
    item = session.get(R, id)
    if not item:
        service.refuse("Réservation introuvable.", 404)
    service.location(session, item.location_id, actor)
    result = queries.public(item)
    if actor.role == "SALES_AGENT":
        result.pop("customer_id", None)
    return result


@router.post("/reservations/{id}/release")
def release(id: UUID, data: S.ReleaseInput, actor: Writer, session: Database):
    return queries.public(service.release(session, id, data, actor))


@router.post("/reservations/{id}/expire")
def expire(id: UUID, data: S.ReleaseInput, actor: Writer, session: Database):
    if data.quantity is not None:
        service.refuse("L’expiration libère la totalité du reliquat.", 422)
    return queries.public(service.release(session, id, data, actor, expired=True))


@router.post("/inventories", status_code=201)
def create_inventory(data: S.InventoryInput, actor: Writer, session: Database):
    return service.create_inventory(session, data, actor)


@router.get("/inventories")
def inventories(
    actor: Writer,
    session: Database,
    location_id: UUID | None = None,
    status: str | None = Query(None, max_length=25),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(I).order_by(I.created_at.desc())
    if location_id:
        query = query.where(I.location_id == location_id)
    if status:
        query = query.where(I.status == status)
    return queries.page_query(session, query, page, page_size)


@router.get("/inventories/{id}")
def inventory(id: UUID, actor: Writer, session: Database):
    item = session.get(I, id)
    if not item:
        service.refuse("Inventaire introuvable.", 404)
    return service.inventory_view(session, item, actor)


@router.put("/inventories/{id}/lines/{product_id}")
def count(id: UUID, product_id: UUID, data: S.CountInput, actor: Writer, session: Database):
    return service.inventory_action(session, id, "count", actor, product_id=product_id, data=data)


@router.post("/inventories/{id}/{action}")
def inventory_action(
    id: UUID,
    action: Literal["open", "submit", "validate", "cancel"],
    actor: Writer,
    session: Database,
):
    return service.inventory_action(session, id, action, actor)


@router.put("/thresholds")
def threshold(data: S.ThresholdInput, actor: Writer, session: Database):
    from .models import StockThreshold
    from app.modules.catalog.models import Product

    product = session.scalar(select(Product).where(Product.id == data.product_id).with_for_update())
    if not product:
        service.refuse("Produit introuvable.", 404)
    if data.location_id:
        service.location(session, data.location_id, actor)
    item = (
        session.scalar(
            select(T).where(T.product_id == data.product_id, T.location_id == data.location_id)
        )
        or StockThreshold()
    )
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    session.add(item)
    session.flush()
    audit(session, actor.id, "stock_threshold", item.id, "update", {})
    commit(session)
    return queries.public(item)


@router.get("/reconcile")
def reconcile(actor: Admin, session: Database):
    # Bloquer brièvement les écritures, sans modifier les soldes.
    session.execute(
        text("LOCK TABLE stock_balances, stock_movements, stock_reservations IN SHARE MODE")
    )
    return service.reconcile(session)


@router.get("/exports/{kind}")
def export(
    kind: Literal["locations", "global", "movements", "inventories"],
    actor: Writer,
    session: Database,
    format: Literal["csv", "xlsx"] = "xlsx",
    q: str = Query("", max_length=200),
    location_id: UUID | None = None,
    category_id: UUID | None = None,
    state: Literal["all", "out", "low", "reserved", "damaged"] = "all",
    type: str | None = Query(None, max_length=30),
    product_id: UUID | None = None,
    status: str | None = Query(None, max_length=25),
):
    if location_id:
        service.location(session, location_id, actor)
    if kind in ("locations", "global"):
        page = queries.stock_page(
            session,
            actor,
            q=q,
            location_id=location_id,
            category_id=category_id,
            state=state,
            global_stock=kind == "global",
            page_size=10001,
        )
        if page["total"] > 10000:
            service.refuse("Exporter au maximum 10 000 lignes ; filtrer par emplacement.", 422)
        columns = {
            "SKU": "sku",
            "Produit": "name",
            "Emplacement": "location",
            "Unité de référence": "reference_unit",
            "Physique": "physical",
            "Commercialisable": "saleable",
            "Réservé": "reserved",
            "Disponible": "available",
            "Endommagé": "damaged",
            "Quarantaine": "quarantine",
            "Minimum": "minimum",
            "État": "state",
        }
        rows = [[i.get(k, "") for k in columns.values()] for i in page["items"]]
    elif kind == "movements":
        items = list(
            session.scalars(
                queries.operations_query(
                    actor, location_id=location_id, product_id=product_id, type=type
                ).limit(10001)
            )
        )
        if len(items) > 10000:
            service.refuse("Filtrer davantage les mouvements.", 422)
        columns = {
            "Référence": "reference",
            "Date": "created_at",
            "Type": "type",
            "Motif": "reason",
            "Motif de ligne": "line_reason",
            "Responsable": "actor",
            "SKU": "sku",
            "Emplacement": "location",
            "Conditionnement": "packaging_name",
            "Quantité": "quantity",
            "Facteur": "factor",
            "Version": "packaging_version",
            "Normalisé": "normalized_quantity",
            "Δ commercialisable": "saleable_delta",
            "Δ endommagé": "damaged_delta",
            "Δ quarantaine": "quarantine_delta",
        }
        rows = []
        for op in items:
            view = service.operation_view(session, op, actor)
            for e in view["entries"]:
                if location_id and e["location_id"] != location_id:
                    continue
                if product_id and e["product_id"] != product_id:
                    continue
                values = view | e
                rows.append([str(values.get(k, "")) for k in columns.values()])
                if len(rows) > 50000:
                    service.refuse("Filtrer davantage les mouvements.", 422)
    else:
        query = select(I).order_by(I.created_at.desc())
        if location_id:
            query = query.where(I.location_id == location_id)
        if status:
            query = query.where(I.status == status)
        columns = {
            "Inventaire": "reference",
            "Statut": "status",
            "SKU": "sku",
            "Théorique": "theoretical",
            "Compté": "counted",
            "Écarts": "differences",
            "Motif": "reason",
        }
        rows = []
        for inv in session.scalars(query.limit(10001)):
            view = service.inventory_view(session, inv, actor)
            for line in view["lines"]:
                rows.append([str((view | line).get(k, "")) for k in columns.values()])
                if len(rows) > 10000:
                    service.refuse("Filtrer davantage les inventaires.", 422)
    audit(
        session,
        actor.id,
        "stock_export",
        uuid4(),
        kind,
        {"rows": len(rows), "format": format},
    )
    commit(session)
    return Response(
        write_file(columns, rows, format),
        media_type=(
            "text/csv; charset=utf-8"
            if format == "csv"
            else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition": f'attachment; filename="stock-{kind}.{format}"',
            "Cache-Control": "private, no-store",
        },
    )
