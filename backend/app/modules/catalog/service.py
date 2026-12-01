from decimal import Decimal
import secrets
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import audit, commit, database_conflicts, normalize_name
from app.modules.auth.models import User
from app.modules.catalog.models import Barcode, Brand, Category, Product, ProductPackaging
from app.modules.catalog.schemas import (
    BarcodeInput,
    ConversionInput,
    ProductCreate,
    ProductUpdate,
    TaxonomyInput,
)


def get_product(session: Session, product_id: UUID, actor: User, *, lock: bool = False) -> Product:
    query = select(Product).where(Product.id == product_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    product = session.scalar(query)
    if product is None or (actor.role == "SALES_AGENT" and not product.is_active):
        raise HTTPException(404, "Produit introuvable.")
    return product


def get_packaging(product: Product, packaging_id: UUID) -> ProductPackaging:
    packaging = next((item for item in product.packagings if item.id == packaging_id), None)
    if not packaging:
        raise HTTPException(404, "Conditionnement introuvable pour ce produit.")
    return packaging


def check_taxonomies(
    session: Session, data: ProductCreate | ProductUpdate, existing: Product | None = None
) -> None:
    for model, item_id, previous in [
        (Category, data.category_id, existing.category_id if existing else None),
        (Brand, data.brand_id, existing.brand_id if existing else None),
    ]:
        if item_id:
            item = session.get(model, item_id)
            if not item or (not item.is_active and item_id != previous):
                raise HTTPException(422, "Catégorie ou marque inexistante ou archivée.")


def new_internal_barcode(session: Session, packaging: ProductPackaging) -> Barcode:
    # Espace SP- distinct ; contrainte UNIQUE en base, aucune revendication GS1.
    for _ in range(5):
        value = "SP-" + secrets.token_hex(6).upper()
        registry = session.info.get("import_barcode_values")
        available = (
            value not in registry
            if registry is not None
            else not session.scalar(select(Barcode.id).where(Barcode.value == value))
        )
        if available:
            if registry is not None:
                registry.add(value)
            item = Barcode(
                id=uuid4(), packaging=packaging, value=value, kind="INTERNAL", format="CODE128"
            )
            session.add(item)
            return item
    raise HTTPException(409, "Impossible d’allouer un code interne. Réessayez.")


def add_manufacturer_barcode(
    session: Session, packaging: ProductPackaging, data: BarcodeInput
) -> Barcode:
    code = Barcode(
        id=uuid4(), packaging=packaging, value=data.value, kind="MANUFACTURER", format=data.format
    )
    session.add(code)
    return code


def packaging_snapshot(item: ProductPackaging) -> dict:
    return {
        "id": str(item.id),
        "name": item.name,
        "unit": item.unit,
        "factor": str(item.factor),
        "is_reference": item.is_reference,
        "is_saleable": item.is_saleable,
        "is_active": item.is_active,
        "version": item.version,
    }


def apply_packagings(
    session: Session,
    product: Product,
    data: ProductCreate | ProductUpdate,
    actor_id: UUID | None,
    *,
    creating: bool
) -> None:
    existing = {item.id: item for item in product.packagings}
    submitted = {item.id for item in data.packagings if item.id}
    if creating and submitted:
        raise HTTPException(422, "Un nouveau conditionnement ne peut pas imposer son identifiant.")
    if not creating and submitted != set(existing):
        raise HTTPException(
            422, "Conservez les conditionnements existants ; archivez-les au lieu de les supprimer."
        )
    for payload in data.packagings:
        if payload.id:
            item = existing[payload.id]
            if item.is_reference != payload.is_reference or item.unit != payload.unit:
                raise HTTPException(
                    422,
                    "L’unité et la référence sont stables ; créez un autre conditionnement si nécessaire.",
                )
            before = packaging_snapshot(item)
            values = payload.model_dump(exclude={"id", "manufacturer_barcodes"})
            changed = any(getattr(item, field) != value for field, value in values.items())
            for field, value in values.items():
                setattr(item, field, value)
            item.name_key = normalize_name(item.name)
            if changed:
                item.version += 1
                audit(
                    session,
                    actor_id,
                    "packaging",
                    item.id,
                    "update",
                    {"before": before, "after": packaging_snapshot(item)},
                )
        else:
            item = ProductPackaging(
                id=uuid4(),
                product=product,
                name_key=normalize_name(payload.name),
                version=1,
                **payload.model_dump(exclude={"id", "manufacturer_barcodes"})
            )
            session.add(item)
            audit(
                session,
                actor_id,
                "packaging",
                item.id,
                "create",
                {"after": packaging_snapshot(item)},
            )
        for barcode in payload.manufacturer_barcodes:
            # Lors d'une modification, les codes existants restent immuables.
            if any(
                code.value == barcode.value and code.format == barcode.format
                for code in item.barcodes
            ):
                continue
            add_manufacturer_barcode(session, item, barcode)
        if not item.barcodes:
            new_internal_barcode(session, item)


@database_conflicts
def save_product(
    session: Session,
    data: ProductCreate | ProductUpdate,
    actor: User | None,
    product: Product | None = None,
    *,
    is_demo: bool = False,
    do_commit: bool = True
) -> Product:
    check_taxonomies(session, data, product)
    creating = product is None
    actor_id = actor.id if actor else None
    if product is None:
        product = Product(id=uuid4(), sku=data.sku, is_demo=is_demo)
        session.add(product)
    before = {"name": product.name, "is_active": product.is_active} if not creating else None
    for field, value in data.model_dump(exclude={"packagings", "sku"}).items():
        setattr(product, field, value)
    product.name_key = normalize_name(product.name)
    apply_packagings(session, product, data, actor_id, creating=creating)
    audit(
        session,
        actor_id,
        "product",
        product.id,
        "create" if creating else "update",
        {"before": before, "after": {"name": product.name, "is_active": product.is_active}},
    )
    if do_commit:
        commit(session)
    return product


def save_taxonomy(
    session: Session,
    model: type[Category] | type[Brand],
    data: TaxonomyInput,
    actor: User,
    item_id: UUID | None = None,
):
    item = session.get(model, item_id) if item_id else model(id=uuid4())
    if item is None:
        raise HTTPException(404, "Référence introuvable.")
    before = {"name": item.name, "is_active": item.is_active} if item_id else None
    item.name, item.name_key, item.is_active = data.name, normalize_name(data.name), data.is_active
    session.add(item)
    audit(
        session,
        actor.id,
        model.__tablename__,
        item.id,
        "update" if item_id else "create",
        {"before": before, "after": {"name": item.name, "is_active": item.is_active}},
    )
    commit(session)
    return item


def convert_quantities(product: Product, data: ConversionInput) -> dict:
    total = Decimal("0")
    lines = []
    for line in data.lines:
        packaging = get_packaging(product, line.packaging_id)
        if not packaging.is_active or not packaging.is_saleable:
            raise HTTPException(422, "Ce conditionnement n’est pas autorisé à la vente.")
        total += packaging.factor * line.quantity
        # Snapshot explicite destiné aux futures transactions, sans vente en Phase 1A.
        lines.append(
            {
                "packaging_id": str(packaging.id),
                "quantity": line.quantity,
                "factor": str(packaging.factor),
                "version": packaging.version,
            }
        )
    reference = next(item for item in product.packagings if item.is_reference)
    return {"quantity": str(total), "reference_packaging": reference.name, "lines": lines}
