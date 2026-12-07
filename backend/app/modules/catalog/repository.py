from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.domain import NameSort, ProductSort, name_order, normalize_name
from app.modules.catalog.models import Barcode, Brand, Category, Product, ProductPackaging


def product_search(q: str):
    codes = select(ProductPackaging.product_id).join(Barcode).where(Barcode.value == q)
    return (
        Product.name_key.contains(normalize_name(q), autoescape=True)
        | Product.sku.collate("C").icontains(q, autoescape=True)
        | Product.id.in_(codes)
    )


def product_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    q: str,
    category_id: UUID | None,
    brand_id: UUID | None,
    status: str,
    sort: ProductSort,
) -> tuple[list[Product], int]:
    query = select(Product)
    if q:
        query = query.where(product_search(q))
    if category_id:
        query = query.where(Product.category_id == category_id)
    if brand_id:
        query = query.where(Product.brand_id == brand_id)
    if status != "all":
        query = query.where(Product.is_active == (status == "active"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    sku = Product.sku.collate("C")
    ordering = {
        "name": name_order(Product.name_key, Product.id, "name"),
        "name_desc": name_order(Product.name_key, Product.id, "name_desc"),
        "sku": (sku, Product.id),
        "sku_desc": (sku.desc(), Product.id.desc()),
        "newest": (Product.created_at.desc(), Product.id),
    }
    items = session.scalars(
        query.order_by(*ordering[sort]).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def taxonomy_page(
    session: Session,
    model: type[Category] | type[Brand],
    *,
    page: int,
    page_size: int,
    q: str,
    status: str,
    sort: NameSort = "name",
):
    query = select(model)
    if q:
        query = query.where(model.name_key.contains(normalize_name(q), autoescape=True))
    if status != "all":
        query = query.where(model.is_active == (status == "active"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    return (
        list(
            session.scalars(
                query.order_by(*name_order(model.name_key, model.id, sort))
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        ),
        total,
    )


def exact_barcode(session: Session, value: str) -> Barcode | None:
    return session.scalar(select(Barcode).where(Barcode.value == value))
