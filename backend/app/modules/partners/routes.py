from typing import Literal
from uuid import UUID
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, func
from app.core.domain import NameSort, Page, audit, commit
from app.modules.auth.permissions import CustomerReader, CustomerWriter, SupplierManager, Database
from app.modules.partners import service
from app.modules.partners.models import Customer, Supplier, ProductSupplier
from app.modules.partners.schemas import (
    CustomerCreate,
    CustomerFields,
    CustomerRead,
    CustomerSalesRead,
    SupplierCreate,
    SupplierFields,
    SupplierRead,
    AssociationInput,
    AssociationRead,
)
from app.modules.catalog.models import Product
from app.modules.catalog.schemas import ProductRead

router = APIRouter(tags=["Partenaires"])


def customer_view(item, actor):
    return (CustomerSalesRead if actor.role == "SALES_AGENT" else CustomerRead).model_validate(item)


@router.get("/customers")
def customers(
    actor: CustomerReader,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = Query("", max_length=200),
    status: Literal["active", "archived", "all"] = "active",
    city: str = Query("", max_length=120),
    customer_type: Literal["", "INDIVIDUAL", "PROFESSIONAL"] = "",
    classification: str = Query("", max_length=80),
    sort: NameSort = "name",
):
    if actor.role == "SALES_AGENT" and status != "active":
        raise HTTPException(403, "Archives clients réservées à l’administration.")
    items, total = service.contact_page(
        session,
        Customer,
        page=page,
        page_size=page_size,
        q=q,
        status=status,
        city=city,
        customer_type=customer_type,
        classification=classification,
        sort=sort,
    )
    return {
        "items": [customer_view(item, actor) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/customers/duplicates")
def customer_duplicates(
    actor: CustomerWriter,
    session: Database,
    name: str = Query(min_length=2, max_length=200),
    phone: str = Query("", max_length=40),
    exclude_id: UUID | None = None,
):
    return service.duplicates(session, Customer, name, phone, exclude_id)


@router.post("/customers", response_model=CustomerRead, status_code=201)
def create_customer(data: CustomerCreate, actor: CustomerWriter, session: Database):
    return service.save_contact(session, Customer, data, actor)


@router.get("/customers/{item_id}")
def read_customer(item_id: UUID, actor: CustomerReader, session: Database):
    item = service.get_contact(session, Customer, item_id)
    if actor.role == "SALES_AGENT" and not item.is_active:
        raise HTTPException(404, "Client introuvable.")
    return customer_view(item, actor)


@router.put("/customers/{item_id}", response_model=CustomerRead)
def update_customer(item_id: UUID, data: CustomerFields, actor: CustomerWriter, session: Database):
    return service.save_contact(
        session, Customer, data, actor, service.get_contact(session, Customer, item_id, lock=True)
    )


@router.get("/suppliers", response_model=Page[SupplierRead])
def suppliers(
    actor: SupplierManager,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = Query("", max_length=200),
    status: Literal["active", "archived", "all"] = "active",
    city: str = Query("", max_length=120),
    country: str = Query("", max_length=120),
    sort: NameSort = "name",
):
    items, total = service.contact_page(
        session,
        Supplier,
        page=page,
        page_size=page_size,
        q=q,
        status=status,
        city=city,
        country=country,
        sort=sort,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/suppliers/duplicates")
def supplier_duplicates(
    actor: SupplierManager,
    session: Database,
    name: str = Query(min_length=2, max_length=200),
    phone: str = Query("", max_length=40),
    exclude_id: UUID | None = None,
):
    return service.duplicates(session, Supplier, name, phone, exclude_id)


@router.post("/suppliers", response_model=SupplierRead, status_code=201)
def create_supplier(data: SupplierCreate, actor: SupplierManager, session: Database):
    return service.save_contact(session, Supplier, data, actor)


@router.get("/suppliers/{item_id}", response_model=SupplierRead)
def read_supplier(item_id: UUID, actor: SupplierManager, session: Database):
    return service.get_contact(session, Supplier, item_id)


@router.put("/suppliers/{item_id}", response_model=SupplierRead)
def update_supplier(item_id: UUID, data: SupplierFields, actor: SupplierManager, session: Database):
    return service.save_contact(
        session, Supplier, data, actor, service.get_contact(session, Supplier, item_id, lock=True)
    )


@router.get("/suppliers/{item_id}/products", response_model=Page[ProductRead])
def supplier_products(
    item_id: UUID,
    actor: SupplierManager,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    service.get_contact(session, Supplier, item_id)
    query = select(Product).where(
        Product.id.in_(
            select(ProductSupplier.product_id).where(
                ProductSupplier.supplier_id == item_id, ProductSupplier.is_active
            )
        )
    )
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(
        session.scalars(
            query.order_by(Product.sku.collate("C"), Product.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/products/{product_id}/suppliers", response_model=Page[AssociationRead])
def product_suppliers(
    product_id: UUID,
    actor: SupplierManager,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    query = select(ProductSupplier).where(ProductSupplier.product_id == product_id)
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    return {
        "items": list(
            session.scalars(
                query.order_by(ProductSupplier.created_at, ProductSupplier.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/products/{product_id}/suppliers", response_model=AssociationRead, status_code=201)
def associate(product_id: UUID, data: AssociationInput, actor: SupplierManager, session: Database):
    return service.save_association(session, product_id, data, actor)


@router.put("/products/{product_id}/suppliers/{item_id}", response_model=AssociationRead)
def update_association(
    product_id: UUID,
    item_id: UUID,
    data: AssociationInput,
    actor: SupplierManager,
    session: Database,
):
    existing = session.scalar(
        select(ProductSupplier).where(ProductSupplier.id == item_id).with_for_update()
    )
    if not existing:
        raise HTTPException(404, "Association introuvable.")
    return service.save_association(session, product_id, data, actor, existing)
