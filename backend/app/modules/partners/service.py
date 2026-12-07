from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import func, or_, select

from app.core.domain import NameSort, audit, commit, database_conflicts, name_order, normalize_name
from app.modules.auth.models import User
from app.modules.partners.models import Customer, Supplier, ProductSupplier
from app.modules.catalog.models import Product, ProductPackaging


def contact_page(
    session,
    model,
    *,
    page=1,
    page_size=20,
    q="",
    status="active",
    city="",
    country="",
    customer_type="",
    classification="",
    sort: NameSort = "name",
):
    query = select(model)
    if q:
        query = query.where(
            or_(
                model.name_key.contains(normalize_name(q), autoescape=True),
                model.code.collate("C").icontains(q, autoescape=True),
                model.phone.collate("pg_c_utf8").icontains(q, autoescape=True),
            )
        )
    if status != "all":
        query = query.where(model.is_active == (status == "active"))
    for column, value in [(model.city, city), (model.classification, classification)]:
        if value:
            escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(column.collate("pg_c_utf8").ilike(escaped, escape="\\"))
    if model is Supplier and country:
        query = query.where(model.country == country)
    if model is Customer and customer_type:
        query = query.where(model.customer_type == customer_type)
    count = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    return (
        list(
            session.scalars(
                query.order_by(*name_order(model.name_key, model.id, sort))
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ),
        count,
    )


def get_contact(session, model, item_id, *, lock=False):
    query = select(model).where(model.id == item_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    item = session.scalar(query)
    if not item:
        raise HTTPException(404, "Fiche introuvable.")
    return item


@database_conflicts
def save_contact(session, model, data, actor, existing=None, *, do_commit=True):
    if existing and data.version != existing.version:
        raise HTTPException(409, "La fiche a changé. Rechargez-la avant de modifier.")
    if model is Customer and data.user_id:
        user = session.scalar(select(User).where(User.id == data.user_id).with_for_update())
        if not user or user.role != "CUSTOMER":
            raise HTTPException(422, "Seul un compte CUSTOMER peut être associé à un client.")
    item = existing or model(id=uuid4(), code=data.code)
    values = data.model_dump(exclude={"code", "version"})
    for key, value in values.items():
        setattr(item, key, value)
    item.name_key = normalize_name(item.name)
    item.version = (existing.version + 1) if existing else 1
    session.add(item)
    audit(
        session,
        actor.id if actor else None,
        model.__tablename__,
        item.id,
        "update" if existing else "create",
        {"fields": list(values)},
    )
    if do_commit:
        commit(session)
    return item


def duplicates(session, model, name, phone="", exclude_id=None):
    conditions = [model.name_key == normalize_name(name)]
    if phone.strip():
        conditions.append(model.phone == phone.strip())
    query = select(model.id, model.code, model.name).where(or_(*conditions))
    if exclude_id:
        query = query.where(model.id != exclude_id)
    return [
        {"id": row.id, "code": row.code, "name": row.name}
        for row in session.execute(query.order_by(*name_order(model.name_key, model.id, "name")).limit(20))
    ]


@database_conflicts
def save_association(session, product_id, data, actor, existing=None, *, do_commit=True):
    product = session.scalar(select(Product).where(Product.id == product_id).with_for_update())
    supplier = session.get(Supplier, data.supplier_id)
    if not product or not supplier:
        raise HTTPException(404, "Produit ou fournisseur introuvable.")
    if not supplier.is_active and (not existing or data.supplier_id != existing.supplier_id):
        raise HTTPException(422, "Le fournisseur est archivé.")
    if existing and (existing.product_id != product_id or data.version != existing.version):
        raise HTTPException(409, "Association modifiée ou étrangère au produit.")
    for field in ("packaging_id", "price_packaging_id"):
        item_id = getattr(data, field)
        if item_id:
            package = session.get(ProductPackaging, item_id)
            retaining_for_archive = (
                existing and not data.is_active and item_id == getattr(existing, field)
            )
            if (
                not package
                or package.product_id != product_id
                or (not package.is_active and not retaining_for_archive)
            ):
                raise HTTPException(422, "Conditionnement actif du même produit requis.")
    item = existing or ProductSupplier(id=uuid4(), product_id=product_id)
    for key, value in data.model_dump(exclude={"version"}).items():
        setattr(item, key, value)
    item.reference_key = data.reference.strip().casefold()
    item.version = existing.version + 1 if existing else 1
    session.add(item)
    audit(
        session,
        actor.id if actor else None,
        "product_supplier",
        item.id,
        "update" if existing else "create",
        {"product_id": str(product_id), "supplier_id": str(data.supplier_id)},
    )
    if do_commit:
        commit(session)
    return item
