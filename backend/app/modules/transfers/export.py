import json
from sqlalchemy import select
from app.core.domain import audit, commit
from app.modules.catalog.repository import product_page
from app.modules.partners.models import Customer, Supplier, ProductSupplier
from app.modules.partners.service import contact_page
from app.modules.transfers.files import COLUMNS, write_file
from app.modules.transfers.service import authorized


def export_data(session, kind, file_format, actor, filters):
    authorized(actor, kind)
    rows = []
    columns = COLUMNS[kind]
    if kind == "products":
        items, _ = product_page(
            session,
            page=1,
            page_size=10001,
            q=filters.get("q", ""),
            category_id=filters.get("category_id"),
            brand_id=filters.get("brand_id"),
            status=filters.get("status", "active"),
            sort=filters.get("sort", "sku"),
        )
        suppliers = {item.id: item.code for item in session.scalars(select(Supplier))}
        links = {}
        for link in session.scalars(select(ProductSupplier).order_by(ProductSupplier.created_at, ProductSupplier.id)):
            links.setdefault(link.product_id, []).append(link)
        for item in items:
            packages = {package.id: package for package in item.packagings}
            package_rows = [
                {
                    key: getattr(package, key) if key != "factor" else str(package.factor)
                    for key in (
                        "name",
                        "unit",
                        "factor",
                        "is_reference",
                        "is_saleable",
                        "is_active",
                    )
                }
                | {
                    "manufacturer_barcodes": [
                        {"value": code.value, "format": code.format}
                        for code in package.barcodes
                        if code.kind == "MANUFACTURER"
                    ]
                }
                for package in item.packagings
            ]
            relations = []
            for link in links.get(item.id, []):
                if not link.is_active:
                    continue
                relations.append(
                    {
                        "supplier_code": suppliers[link.supplier_id],
                        "reference": link.reference,
                        "designation": link.designation,
                        "packaging_name": (
                            packages[link.packaging_id].name if link.packaging_id else None
                        ),
                        "price_packaging_name": (
                            packages[link.price_packaging_id].name
                            if link.price_packaging_id
                            else None
                        ),
                        "last_purchase_price": (
                            str(link.last_purchase_price)
                            if link.last_purchase_price is not None
                            else None
                        ),
                        "currency": link.currency,
                        "minimum_order_quantity": (
                            str(link.minimum_order_quantity)
                            if link.minimum_order_quantity is not None
                            else None
                        ),
                        "lead_time_days": link.lead_time_days,
                        "is_preferred": link.is_preferred,
                    }
                )
            data = {
                **{key: getattr(item, key) for key in columns.values() if hasattr(item, key)},
                "category": item.category.name,
                "brand": item.brand.name if item.brand else "",
                "packagings": json.dumps(package_rows, ensure_ascii=False),
                "suppliers": json.dumps(relations, ensure_ascii=False),
                "characteristics": json.dumps(item.characteristics, ensure_ascii=False),
                "is_active": str(item.is_active).lower(),
            }
            rows.append([data.get(key, "") for key in columns.values()])
        # Feuille/CSV associé : inclut les codes internes pour consultation uniquement.
        # Les JSON de création excluent volontairement les codes internes immuables.
    else:
        model = Customer if kind == "customers" else Supplier
        items, _ = contact_page(
            session,
            model,
            page=1,
            page_size=10001,
            **{
                key: value
                for key, value in filters.items()
                if key in {"q", "status", "city", "country", "customer_type", "classification", "sort"}
            }
        )
        for item in items:
            data = {key: getattr(item, key) for key in columns.values()}
            data["is_active"] = str(item.is_active).lower()
            if "payment_methods" in data:
                data["payment_methods"] = json.dumps(data["payment_methods"], ensure_ascii=False)
            rows.append([data.get(key, "") for key in columns.values()])
    if len(rows) > 10000:
        from fastapi import HTTPException

        raise HTTPException(413, "Export limité à 10 000 fiches. Affinez les filtres.")
    audit(
        session,
        actor.id,
        "export",
        actor.id,
        "download",
        {"kind": kind, "count": len(rows), "format": file_format},
    )
    commit(session)
    return write_file(columns, rows, file_format)


def export_codes(session, actor, file_format, filters):
    authorized(actor, "products")
    items, total = product_page(
        session,
        page=1,
        page_size=10001,
        q=filters.get("q", ""),
        category_id=filters.get("category_id"),
        brand_id=filters.get("brand_id"),
        status=filters.get("status", "active"),
        sort=filters.get("sort", "sku"),
    )
    if total > 10000:
        from fastapi import HTTPException

        raise HTTPException(413, "Affinez les filtres (10 000 produits maximum).")
    rows = [
        [
            p.sku,
            pack.name,
            pack.unit,
            str(pack.factor),
            str(pack.is_reference).lower(),
            code.value,
            code.kind,
            code.format,
        ]
        for p in items
        for pack in p.packagings
        for code in pack.barcodes
    ]
    if len(rows) > 200000:
        from fastapi import HTTPException

        raise HTTPException(413, "Export des codes limité à 200 000 lignes. Affinez les filtres.")
    return write_file(
        [
            "SKU",
            "Conditionnement",
            "Unité",
            "Facteur",
            "Référence",
            "Code-barres",
            "Origine",
            "Format",
        ],
        rows,
        file_format,
    )
