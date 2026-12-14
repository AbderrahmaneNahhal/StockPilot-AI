from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials

from app.core.domain import NameSort, Page, ProductSort, audit, commit
from app.modules.auth.permissions import CatalogReader, CatalogWriter, Database, bearer, current_user, require
from app.modules.catalog import repository, service
from app.modules.catalog.images import image_path, remove_file, replace_image
from app.modules.catalog.intelligent_search import LocalEncoder, catalog_query
from app.modules.catalog.labels import render_labels
from app.modules.catalog.models import Brand, Category
from app.modules.catalog.schemas import (
    BarcodeInput,
    BarcodeRead,
    ConversionInput,
    LabelInput,
    ProductCreate,
    ProductRead,
    ProductUpdate,
    TaxonomyInput,
    TaxonomyRead,
)

router = APIRouter(tags=["Catalogue"])
require_catalog_read = require("catalog.read")


@router.get("/products", response_model=Page[ProductRead])
def list_products(
    actor: CatalogReader,
    session: Database,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: str = Query("", max_length=200),
    category_id: UUID | None = None,
    brand_id: UUID | None = None,
    status: Literal["active", "archived", "all"] = "active",
    sort: ProductSort = "name",
):
    if actor.role == "SALES_AGENT" and status != "active":
        raise HTTPException(403, "Les archives sont réservées aux gestionnaires.")
    items, total = repository.product_page(
        session,
        page=page,
        page_size=page_size,
        q=q,
        category_id=category_id,
        brand_id=brand_id,
        status=status,
        sort=sort,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.post("/products", response_model=ProductRead, status_code=201)
def create_product(data: ProductCreate, actor: CatalogWriter, session: Database):
    return service.save_product(session, data, actor)


@router.get("/products/intelligent-search")
def search_products(
    session: Database, response: Response,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    q: str = Query(min_length=1, max_length=200),
):
    require_catalog_read(current_user(session, credentials))
    if not q.strip():
        raise HTTPException(422, "Indiquez une désignation ou une référence.")
    response.headers["Cache-Control"] = "private, no-store"

    def encode(origin: str, description: str) -> list[float]:
        # This GET owns the request's read transaction. Release it before HTTP.
        session.rollback()
        try:
            return LocalEncoder(origin).text([description], query=True)[0]
        finally:
            require_catalog_read(current_user(session, credentials))

    return catalog_query(session, q.strip(), encode=encode)


@router.get("/products/{product_id}", response_model=ProductRead)
def read_product(product_id: UUID, actor: CatalogReader, session: Database):
    return service.get_product(session, product_id, actor)


@router.put("/products/{product_id}", response_model=ProductRead)
def update_product(product_id: UUID, data: ProductUpdate, actor: CatalogWriter, session: Database):
    return service.save_product(
        session, data, actor, service.get_product(session, product_id, actor, lock=True)
    )


@router.post("/products/{product_id}/archive", response_model=ProductRead)
def archive_product(product_id: UUID, actor: CatalogWriter, session: Database):
    product = service.get_product(session, product_id, actor, lock=True)
    product.is_active = False
    audit(session, actor.id, "product", product.id, "archive", {})
    commit(session)
    return product


@router.post("/products/{product_id}/convert")
def convert(product_id: UUID, data: ConversionInput, actor: CatalogReader, session: Database):
    return service.convert_quantities(service.get_product(session, product_id, actor), data)


@router.post(
    "/products/{product_id}/packagings/{packaging_id}/barcodes",
    response_model=BarcodeRead,
    status_code=201,
)
def add_barcode(
    product_id: UUID,
    packaging_id: UUID,
    data: BarcodeInput,
    actor: CatalogWriter,
    session: Database,
):
    product = service.get_product(session, product_id, actor, lock=True)
    code = service.add_manufacturer_barcode(
        session, service.get_packaging(product, packaging_id), data
    )
    audit(
        session, actor.id, "product", product.id, "barcode_add", {"packaging_id": str(packaging_id)}
    )
    commit(session)
    return code


@router.post(
    "/products/{product_id}/packagings/{packaging_id}/barcodes/internal",
    response_model=BarcodeRead,
    status_code=201,
)
def generate_internal(
    product_id: UUID, packaging_id: UUID, actor: CatalogWriter, session: Database
):
    product = service.get_product(session, product_id, actor, lock=True)
    packaging = service.get_packaging(product, packaging_id)
    existing = next((item for item in packaging.barcodes if item.kind == "INTERNAL"), None)
    code = existing or service.new_internal_barcode(session, packaging)
    if not existing:
        audit(
            session,
            actor.id,
            "product",
            product.id,
            "barcode_generate",
            {"packaging_id": str(packaging_id)},
        )
    commit(session)
    return code


@router.get("/barcodes/lookup")
def lookup_barcode(value: str, actor: CatalogReader, session: Database):
    if not value or len(value) > 48:
        raise HTTPException(422, "Code-barres invalide.")
    code = repository.exact_barcode(session, value)
    if not code:
        raise HTTPException(404, "Aucun produit ne correspond à ce code-barres.")
    product = service.get_product(session, code.packaging.product_id, actor)
    if not code.packaging.is_active:
        raise HTTPException(404, "Ce conditionnement est archivé.")
    return {
        "product": ProductRead.model_validate(product),
        "packaging_id": code.packaging_id,
        "barcode": BarcodeRead.model_validate(code),
    }


@router.post("/labels", response_class=HTMLResponse)
def labels(data: LabelInput, actor: CatalogReader, session: Database):
    return HTMLResponse(
        render_labels(session, data, actor),
        headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'self'",
        },
    )


@router.post("/products/{product_id}/image", response_model=ProductRead)
def upload_image(product_id: UUID, file: UploadFile, actor: CatalogWriter, session: Database):
    return replace_image(session, product_id, file, actor)


@router.get("/products/{product_id}/image", response_class=FileResponse)
def read_image(product_id: UUID, actor: CatalogReader, session: Database):
    product = service.get_product(session, product_id, actor)
    if not product.image_key or not image_path(product.image_key).is_file():
        raise HTTPException(404, "Image introuvable.")
    return FileResponse(
        image_path(product.image_key),
        media_type="image/jpeg",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.delete("/products/{product_id}/image", status_code=204)
def delete_image(product_id: UUID, actor: CatalogWriter, session: Database):
    product = service.get_product(session, product_id, actor, lock=True)
    old = product.image_key
    product.image_key = None
    audit(session, actor.id, "product", product.id, "image_remove", {})
    commit(session)
    remove_file(old)


def taxonomy_router(prefix: str, model: type[Category] | type[Brand]) -> APIRouter:
    routes = APIRouter(prefix=prefix, tags=["Catégories" if model is Category else "Marques"])

    @routes.get("", response_model=Page[TaxonomyRead])
    def list_items(
        actor: CatalogReader,
        session: Database,
        page: int = Query(1, ge=1),
        page_size: int = Query(30, ge=1, le=100),
        q: str = Query("", max_length=120),
        status: Literal["active", "archived", "all"] = "active",
        sort: NameSort = "name",
    ):
        if actor.role == "SALES_AGENT" and status != "active":
            raise HTTPException(403, "Archives réservées aux gestionnaires.")
        items, total = repository.taxonomy_page(
            session, model, page=page, page_size=page_size, q=q, status=status, sort=sort
        )
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    @routes.post("", response_model=TaxonomyRead, status_code=201)
    def create_item(data: TaxonomyInput, actor: CatalogWriter, session: Database):
        return service.save_taxonomy(session, model, data, actor)

    @routes.get("/{item_id}", response_model=TaxonomyRead)
    def read_item(item_id: UUID, actor: CatalogReader, session: Database):
        item = session.get(model, item_id)
        if not item or (actor.role == "SALES_AGENT" and not item.is_active):
            raise HTTPException(404, "Référence introuvable.")
        return item

    @routes.put("/{item_id}", response_model=TaxonomyRead)
    def update_item(item_id: UUID, data: TaxonomyInput, actor: CatalogWriter, session: Database):
        return service.save_taxonomy(session, model, data, actor, item_id)

    return routes


router.include_router(taxonomy_router("/categories", Category))
router.include_router(taxonomy_router("/brands", Brand))
