from decimal import Decimal
from sqlalchemy import select, func, and_, or_, true, text
from app.core.domain import normalize_name
from app.modules.catalog.models import Product, ProductPackaging, Barcode
from .service import exact_quantities
from .models import (
    StockBalance as B,
    StockLocation as L,
    StockThreshold as T,
    StockOperation as O,
    StockMovement as M,
    StockInventory,
)


def public(item):
    return {
        c.name: (
            str(getattr(item, c.name))
            if isinstance(getattr(item, c.name), Decimal)
            else getattr(item, c.name)
        )
        for c in item.__table__.columns
        if c.name not in {"digest", "idempotency_key"}
    }


def scope(actor):
    return (
        and_(L.sales_agent_id == actor.id, L.type == "VEHICLE")
        if actor.role == "SALES_AGENT"
        else true()
    )


def search(query, q):
    if q:
        query = query.where(
            or_(
                Product.name_key.contains(normalize_name(q), autoescape=True),
                Product.sku.ilike("%" + q.replace("%", r"\%").replace("_", r"\_") + "%"),
                Product.id.in_(
                    select(ProductPackaging.product_id).join(Barcode).where(Barcode.value == q)
                ),
            )
        )
    return query


@exact_quantities
def stock_page(
    session,
    actor,
    *,
    page=1,
    page_size=20,
    q="",
    location_id=None,
    category_id=None,
    state="all",
    global_stock=False
):
    # Ces lectures paginées courtes ne justifient pas une compilation LLVM.
    # Réglage limité à la transaction courante ; éviter les plans JIT coûteux
    # lorsque les statistiques changent après un chargement de catalogue.
    session.execute(text("SET LOCAL jit = off"))
    s, d, k, r = [
        func.coalesce(getattr(B, field), 0)
        for field in ("saleable", "damaged", "quarantine", "reserved")
    ]
    base = select(
        Product.id.label("product_id"),
        Product.sku,
        Product.name,
        Product.category_id,
        ProductPackaging.name.label("reference_unit"),
        Product.is_active,
    )
    base = (
        base.join(
            ProductPackaging,
            and_(ProductPackaging.product_id == Product.id, ProductPackaging.is_reference),
        )
        .join(L, true())
        .outerjoin(B, and_(B.product_id == Product.id, B.location_id == L.id))
        .where(scope(actor), L.is_active)
    )
    if location_id:
        from .service import location

        location(session, location_id, actor)
        base = base.where(L.id == location_id)
    if category_id:
        base = base.where(Product.category_id == category_id)
    base = search(base, q)
    if global_stock:
        base = (
            base.add_columns(
                func.sum(s).label("saleable"),
                func.sum(d).label("damaged"),
                func.sum(k).label("quarantine"),
                func.sum(r).label("reserved"),
                func.coalesce(T.minimum, 0).label("minimum"),
                T.target,
            )
            .outerjoin(T, and_(T.product_id == Product.id, T.location_id.is_(None)))
            .group_by(Product.id, ProductPackaging.name, T.minimum, T.target)
        )
    else:
        base = base.add_columns(
            L.id.label("location_id"),
            L.name.label("location"),
            L.type.label("location_type"),
            s.label("saleable"),
            d.label("damaged"),
            k.label("quarantine"),
            r.label("reserved"),
            func.coalesce(T.minimum, 0).label("minimum"),
            T.target,
        ).outerjoin(T, and_(T.product_id == Product.id, T.location_id == L.id))
    rows = base.subquery()
    available = rows.c.saleable - rows.c.reserved
    query = select(rows)
    if state == "out":
        query = query.where(available == 0)
    if state == "low":
        query = query.where(available < rows.c.minimum, available > 0)
    if state == "damaged":
        query = query.where(rows.c.damaged + rows.c.quarantine > 0)
    if state == "reserved":
        query = query.where(rows.c.reserved > 0)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    items = []
    for row in session.execute(
        query.order_by(rows.c.sku).offset((page - 1) * page_size).limit(page_size)
    ).mappings():
        item = dict(row)
        item["physical"] = row["saleable"] + row["damaged"] + row["quarantine"]
        item["available"] = row["saleable"] - row["reserved"]
        item["state"] = (
            "RUPTURE"
            if not item["available"]
            else "FAIBLE" if item["available"] < row["minimum"] else "NORMAL"
        )
        items.append(
            {
                key: str(value) if isinstance(value, Decimal) else value
                for key, value in item.items()
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def page_query(session, query, page, page_size, mapper=public):
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    return {
        "items": [
            mapper(item)
            for item in session.scalars(query.offset((page - 1) * page_size).limit(page_size))
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def operations_query(actor, *, location_id=None, product_id=None, type=None):
    visible = select(M.operation_id).join(L, L.id == M.location_id).where(scope(actor))
    if location_id:
        visible = visible.where(M.location_id == location_id)
    if product_id:
        visible = visible.where(M.product_id == product_id)
    query = select(O).where(O.id.in_(visible))
    if type:
        query = query.where(O.type == type)
    return query.order_by(O.created_at.desc(), O.id)


def dashboard(session, actor):
    rows = session.execute(
        select(
            B.product_id,
            B.location_id,
            B.saleable,
            B.reserved,
            B.damaged,
            B.quarantine,
            func.coalesce(T.minimum, 0),
        )
        .join(L, L.id == B.location_id)
        .outerjoin(T, and_(T.product_id == B.product_id, T.location_id == B.location_id))
        .where(scope(actor))
    ).all()
    in_stock, out, low, reserved, damaged = set(), set(), set(), set(), set()
    locations = {}
    for p, l, s, r, d, k, minimum in rows:
        if s + d + k > 0:
            in_stock.add(p)
            locations.setdefault(str(l), set()).add(p)
        if s - r == 0:
            out.add(p)
        if 0 < s - r < minimum:
            low.add(p)
        if r > 0:
            reserved.add(p)
        if d + k > 0:
            damaged.add(p)
    return {
        "in_stock": len(in_stock),
        "out_of_stock": stock_page(session, actor, state="out", global_stock=True, page_size=1)[
            "total"
        ],
        "low_stock": len(low),
        "reserved": len(reserved),
        "damaged": len(damaged),
        "locations": [
            {"id": l.id, "name": l.name, "references": len(locations.get(str(l.id), set()))}
            for l in session.scalars(select(L).where(scope(actor), L.is_active))
        ],
        "pending_inventories": session.scalar(
            select(func.count())
            .select_from(StockInventory)
            .join(L, L.id == StockInventory.location_id)
            .where(scope(actor), StockInventory.status == "PENDING_VALIDATION")
        ),
        "recent_movements": [public(o) for o in session.scalars(operations_query(actor).limit(5))],
        "recent_transfers": [
            public(o) for o in session.scalars(operations_query(actor, type="TRANSFER").limit(5))
        ],
    }
