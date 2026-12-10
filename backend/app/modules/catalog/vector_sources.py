from collections import Counter
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, noload, selectinload

from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.images import image_path
from app.modules.catalog.models import Product, ProductPackaging
from app.modules.catalog.vector_search import Source


def text_sources(session: Session, product_id: UUID) -> list[Source]:
    product = session.scalar(select(Product).where(Product.id == product_id, Product.is_active).options(
        joinedload(Product.category), joinedload(Product.brand), selectinload(Product.packagings).noload(ProductPackaging.barcodes),
    ).execution_options(populate_existing=True))
    if not product:
        return []
    parts = [product.name, f"SKU {product.sku}", f"Catégorie {product.category.name}"]
    if product.brand:
        parts.append(f"Marque {product.brand.name}")
    if product.description.strip():
        parts.append(product.description)
    parts.extend(f"{key} {value}" for key, value in sorted((product.characteristics or {}).items()) if value.strip())
    packs = [f"{pack.name} ({pack.unit})" for pack in product.packagings if pack.is_active]
    if packs:
        parts.append("Conditionnements " + ", ".join(sorted(packs)))
    enriched = ". ".join(parts)
    aliases = session.scalars(select(ProductAlias).where(
        ProductAlias.product_id == product_id, ProductAlias.status == "VALIDATED",
    ).order_by(ProductAlias.normalized, ProductAlias.id)).all()
    global_keys = {row.normalized for row in aliases if row.supplier_id is None}
    global_owners = Counter()
    if global_keys:
        distinct = select(ProductAlias.normalized, ProductAlias.product_id).join(Product, Product.id == ProductAlias.product_id).where(
            ProductAlias.normalized.in_(global_keys), ProductAlias.status == "VALIDATED", ProductAlias.supplier_id.is_(None),
        ).distinct()
        global_owners.update(key for key, _ in session.execute(distinct))
    combined_aliases = sorted({row.original for row in aliases if row.supplier_id is None and global_owners[row.normalized] == 1})
    combined = enriched + (". Désignations validées : " + ", ".join(combined_aliases) if combined_aliases else "")
    return [Source("name", "name", "text", product.name), Source("enriched", "enriched", "text", enriched),
            Source("combined", "combined", "text", combined),
            *(Source(f"alias:{row.id}", "alias", "text", row.original, row.supplier_id) for row in aliases)]


def image_sources(session: Session, product_id: UUID, reader: Callable[[UUID], bytes | None] | None = None) -> list[Source]:
    if reader is None:
        key = session.scalar(select(Product.image_key).where(Product.id == product_id, Product.is_active))
        if not key:
            return []
        path = image_path(key)
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return []
        key = f"image:{key}"
    else:
        data, key = reader(product_id), "image:fixture"
    return [Source(key, "image", "image", data)] if data else []
