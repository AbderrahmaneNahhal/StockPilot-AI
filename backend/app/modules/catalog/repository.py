from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.domain import normalize_name
from app.modules.catalog.models import Barcode, Brand, Category, Product, ProductPackaging


def product_page(
    session: Session,
    *,
    page: int,
    page_size: int,
    q: str,
    category_id: UUID | None,
    brand_id: UUID | None,
    status: str,
    sort: str
) -> tuple[list[Product], int]:
    query = select(Product)
    if q:
        codes = select(ProductPackaging.product_id).join(Barcode).where(Barcode.value == q)
        query = query.where(
            Product.name_key.contains(normalize_name(q), autoescape=True)
            | Product.sku.icontains(q, autoescape=True)
            | Product.id.in_(codes)
        )
    if category_id:
        query = query.where(Product.category_id == category_id)
    if brand_id:
        query = query.where(Product.brand_id == brand_id)
    if status != "all":
        query = query.where(Product.is_active == (status == "active"))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    ordering = {"name": Product.name_key, "sku": Product.sku, "newest": Product.created_at.desc()}
    items = session.scalars(
        query.order_by(ordering[sort], Product.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def taxonomy_page(
    session: Session,
    model: type[Category] | type[Brand],
    *,
    page: int,
    page_size: int,
    q: str,
    status: str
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
                query.order_by(model.name_key, model.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        ),
        total,
    )


def exact_barcode(session: Session, value: str) -> Barcode | None:
    return session.scalar(select(Barcode).where(Barcode.value == value))
