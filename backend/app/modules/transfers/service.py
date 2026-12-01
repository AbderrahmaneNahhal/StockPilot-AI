from datetime import timedelta
from decimal import Decimal
from difflib import SequenceMatcher
import hashlib
import hmac
import json
import time
from uuid import UUID, uuid4
from types import SimpleNamespace

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.domain import audit, commit, normalize_name
from app.modules.auth.security import now
from app.modules.catalog.models import Product, ProductPackaging, Category, Brand, Barcode
from app.modules.catalog.schemas import ProductCreate, ProductUpdate
from app.modules.catalog.service import save_product
from app.modules.partners.models import Customer, Supplier, ProductSupplier
from app.modules.partners.schemas import (
    CustomerCreate,
    SupplierCreate,
    CustomerFields,
    SupplierFields,
    AssociationInput,
)
from app.modules.partners.service import save_contact, save_association
from app.modules.transfers.models import ImportBatch
from app.modules.transfers.schemas import ImportOptions, SupplierImportLink

UPDATE_FIELDS = {
    "products": {
        "name",
        "description",
        "pieces_per_box",
        "characteristics",
        "category_id",
        "brand_id",
    },
    "customers": {
        "name",
        "contact_name",
        "phone",
        "whatsapp",
        "email",
        "address",
        "city",
        "classification",
        "customer_type",
        "tax_identifier",
        "ice",
        "internal_notes",
        "payment_methods",
        "credit_limit",
        "payment_days",
        "currency",
        "commercial_notes",
    },
    "suppliers": {
        "name",
        "contact_name",
        "phone",
        "whatsapp",
        "email",
        "address",
        "city",
        "classification",
        "country",
        "tax_identifier",
        "ice",
        "internal_notes",
    },
}
MODELS = {"products": Product, "customers": Customer, "suppliers": Supplier}


def authorized(actor, kind):
    if actor.role not in {"ADMIN", "STOCK_MANAGER"} or (
        kind == "customers" and actor.role != "ADMIN"
    ):
        raise HTTPException(403, "Import/export non autorisé pour ce type de données.")


def database_digest(session):
    digest = hashlib.sha256()
    for table in (
        "products",
        "product_packagings",
        "barcodes",
        "categories",
        "brands",
        "suppliers",
        "customers",
        "product_suppliers",
    ):
        for row in session.execute(
            text("SELECT to_jsonb(t)::text FROM " + table + " t ORDER BY id")
        ):
            digest.update(row[0].encode())
    return digest.hexdigest()


def signature(rows, options, database_hash):
    encoded = json.dumps(
        [rows, options, database_hash], sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    return hmac.new(get_settings().signing_key().encode(), encoded, "sha256").hexdigest()


def boolean(value, default=True):
    if value in (None, ""):
        return default
    if str(value).lower() in {"true", "1", "actif", "oui"}:
        return True
    if str(value).lower() in {"false", "0", "archive", "archivé", "non"}:
        return False
    raise ValueError("Statut attendu : true ou false.")


def structured(value, default):
    return (
        json.loads(value)
        if isinstance(value, str) and value.strip()
        else (value if value not in (None, "") else default)
    )


def product_payload(data, category_id, brand_id):
    pieces = data.get("pieces_per_box")
    if pieces not in (None, ""):
        numeric = Decimal(str(pieces))
        if (
            not numeric.is_finite()
            or numeric <= 0
            or numeric > 1000000
            or numeric != numeric.to_integral_value()
        ):
            raise ValueError("Pièces par boîte : entier de 1 à 1 000 000 attendu.")
        pieces = int(numeric)
    return ProductCreate(
        sku=data.get("sku", ""),
        name=data.get("name", ""),
        description=data.get("description", ""),
        category_id=category_id,
        brand_id=brand_id,
        pieces_per_box=pieces if pieces not in (None, "") else None,
        characteristics=structured(data.get("characteristics"), {}),
        packagings=structured(data.get("packagings"), []),
        is_active=boolean(data.get("is_active")),
        supplier_reference=data.get("supplier_reference") or None,
    )


def contact_payload(kind, data):
    values = {key: value for key, value in data.items() if value != ""}
    values["is_active"] = boolean(values.get("is_active"))
    if "code" in values:
        values["code"] = values["code"].strip().upper()
    if kind == "customers":
        values["payment_methods"] = structured(values.get("payment_methods"), [])
    return (CustomerCreate if kind == "customers" else SupplierCreate)(**values)


def taxonomies(session):
    return {
        "category": {item.name_key: item for item in session.scalars(select(Category))},
        "brand": {item.name_key: item for item in session.scalars(select(Brand))},
    }


def resolve_taxonomy(data, field, caches, options, missing):
    value = data.get(field, "").strip()
    if not value and field == "brand":
        return None
    if not value:
        raise ValueError("Catégorie obligatoire.")
    mapping = options.category_mapping if field == "category" else options.brand_mapping
    mapped = mapping.get(value)
    if mapped:
        item = next((item for item in caches[field].values() if str(item.id) == mapped), None)
    else:
        item = caches[field].get(normalize_name(value))
    if item and item.is_active:
        return item.id
    if options.create_taxonomies and not item:
        if len(value) < 2 or len(value) > 120:
            raise ValueError("Nom de catégorie/marque limité à 2–120 caractères.")
        missing.add((field, value))
        return UUID(int=0)
    raise ValueError(
        f"{field} inconnue ou archivée : choisissez un rapprochement ou confirmez sa création."
    )


def association_data(session, link, product_id, packages, suppliers):
    supplier = suppliers.get(link.supplier_code.strip().upper())
    if not supplier or not supplier.is_active:
        raise ValueError("Code fournisseur inconnu ou archivé.")

    def package(name):
        if not name:
            return None
        found = next(
            (item for item in packages if normalize_name(item.name) == normalize_name(name)), None
        )
        if not found:
            raise ValueError("Conditionnement fournisseur absent du produit.")
        return found.id if getattr(found, "id", None) else UUID(int=0)

    values = link.model_dump(exclude={"supplier_code", "packaging_name", "price_packaging_name"})
    return AssociationInput(
        supplier_id=supplier.id,
        packaging_id=package(link.packaging_name),
        price_packaging_id=package(link.price_packaging_name),
        **values,
    )


def analyze(session, kind, rows, options):
    started = time.perf_counter()
    if options.mode == "UPDATE" and (
        not options.fields or set(options.fields) - UPDATE_FIELDS[kind]
    ):
        raise HTTPException(422, "Sélectionnez uniquement des champs de mise à jour autorisés.")
    model = MODELS[kind]
    existing = {
        getattr(item, "sku" if kind == "products" else "code"): item
        for item in session.scalars(select(model))
    }
    caches = taxonomies(session)
    suppliers = {item.code: item for item in session.scalars(select(Supplier))}
    used_codes = {
        value: product_id
        for value, product_id in session.execute(
            select(Barcode.value, ProductPackaging.product_id).join(ProductPackaging)
        )
    }
    supplier_refs = {
        (supplier_id, key)
        for supplier_id, key in session.execute(
            select(ProductSupplier.supplier_id, ProductSupplier.reference_key)
        )
        if key
    }
    seen, seen_barcodes, seen_refs = set(), set(), set()
    similar = {}
    for item in existing.values():
        similar.setdefault(item.name_key[:16], []).append(item)
    issues, sample, missing = [], [], set()
    counts = {
        "total_rows": len(rows),
        "valid_products": 0,
        "new_products": 0,
        "existing_products": 0,
        "duplicates": 0,
        "warnings": 0,
        "invalid_rows": 0,
        "creations": 0,
        "updates": 0,
        "skipped": 0,
    }

    def issue(row, column, message, level="error", code="validation"):
        issues.append(
            {"row": row, "column": column, "message": message, "level": level, "code": code}
        )

    for entry in rows:
        line, data = entry["row"], entry["data"]
        identifier = str(data.get("sku" if kind == "products" else "code", "")).strip().upper()
        old = existing.get(identifier)
        issue_start = len(issues)
        if identifier in seen:
            issue(
                line,
                "SKU" if kind == "products" else "Code",
                "Identifiant en double dans le fichier.",
                code="duplicate",
            )
            counts["duplicates"] += 1
        seen.add(identifier)
        if old:
            counts["existing_products"] += 1
            issue(
                line,
                "SKU" if kind == "products" else "Code",
                "Référence existante : ignorée en création, seuls les champs sélectionnés sont modifiés en mise à jour.",
                "warning",
                "existing",
            )
        else:
            counts["new_products"] += 1
        try:
            if kind == "products":
                category = (
                    old.category_id
                    if old and (options.mode == "CREATE" or "category_id" not in options.fields)
                    else resolve_taxonomy(data, "category", caches, options, missing)
                )
                brand = (
                    old.brand_id
                    if old and (options.mode == "CREATE" or "brand_id" not in options.fields)
                    else resolve_taxonomy(data, "brand", caches, options, missing)
                )
                payload = product_payload(data, category, brand)
                if any(package.id for package in payload.packagings):
                    raise ValueError(
                        "Les identifiants techniques de conditionnements ne doivent pas être fournis."
                    )
                if not old:
                    for package in payload.packagings:
                        for barcode in package.manufacturer_barcodes:
                            if barcode.value in used_codes or barcode.value in seen_barcodes:
                                raise ValueError(
                                    "Code-barres déjà utilisé dans le fichier ou en base."
                                )
                            seen_barcodes.add(barcode.value)
                    links = structured(data.get("suppliers"), [])
                    if not isinstance(links, list) or len(links) > 20:
                        raise ValueError("Maximum 20 associations fournisseurs par produit.")
                    preferred = 0
                    row_links = set()
                    for raw_link in links:
                        link = SupplierImportLink(**raw_link)
                        relation = association_data(
                            session, link, None, payload.packagings, suppliers
                        )
                        key = (relation.supplier_id, relation.reference.strip().casefold())
                        if key in row_links:
                            raise ValueError("Association fournisseur répétée pour ce produit.")
                        row_links.add(key)
                        if key[1] and (key in supplier_refs or key in seen_refs):
                            raise ValueError("Référence déjà utilisée pour ce fournisseur.")
                        seen_refs.add(key)
                        preferred += relation.is_preferred
                    if preferred > 1:
                        raise ValueError("Un seul fournisseur préféré actif par produit.")
                elif options.mode == "UPDATE":
                    issue(
                        line,
                        "Conditionnements JSON",
                        "Conditionnements, codes, images, associations et statut existants sont conservés.",
                        "warning",
                        "preserved",
                    )
            else:
                payload = contact_payload(kind, data)
            name_key = normalize_name(payload.name)
            candidates = similar.get(name_key[:16], [])[:5]
            if any(
                item != old and SequenceMatcher(None, name_key, item.name_key).ratio() >= 0.92
                for item in candidates
            ):
                issue(
                    line,
                    "Nom",
                    "Nom proche d’une fiche existante : vérifier la variante, aucune fusion automatique.",
                    "warning",
                    "similar",
                )
            similar.setdefault(name_key[:16], []).append(SimpleNamespace(name_key=name_key))
            if len(sample) < 10:
                sample.append(
                    {
                        "row": line,
                        "identifier": identifier,
                        "name": payload.name,
                        "action": (
                            "skip"
                            if old and options.mode == "CREATE"
                            else "update" if old else "create"
                        ),
                    }
                )
        except ValidationError as error:
            for detail in error.errors(include_input=False, include_context=False):
                issue(line, ".".join(map(str, detail["loc"])), detail["msg"])
        except (ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
            import sys

            error = sys.exc_info()[1]
            issue(
                line,
                "Données",
                (
                    str(error)
                    if type(error) is ValueError
                    else "Type ou structure de données invalide."
                ),
            )
        if any(item["level"] == "error" for item in issues[issue_start:]):
            counts["invalid_rows"] += 1
        else:
            counts["valid_products"] += 1
            counts[
                "skipped" if old and options.mode == "CREATE" else "updates" if old else "creations"
            ] += 1
    unique_missing = {}
    for field, value in sorted(missing):
        unique_missing.setdefault((field, normalize_name(value)), value)
    missing = {(field, value) for (field, _), value in unique_missing.items()}
    for field, value in sorted(missing):
        issue(
            0,
            field,
            f"Création proposée et soumise à confirmation : {value}",
            "warning",
            "taxonomy_create",
        )
    counts["warnings"] = sum(item["level"] == "warning" for item in issues)
    counts["errors"] = sum(item["level"] == "error" for item in issues)
    return {
        **counts,
        "issues": issues,
        "sample": sample,
        "pending_taxonomies": [{"kind": field, "name": value} for field, value in sorted(missing)],
        "validation_ms": round((time.perf_counter() - started) * 1000, 2),
    }


def preview(session, kind, filename, raw, rows, options, actor, parse_ms=0):
    authorized(actor, kind)
    before_hash = database_digest(session)
    report = analyze(session, kind, rows, options)
    report["analysis_ms"] = parse_ms
    database_hash = database_digest(session)
    if before_hash != database_hash:
        raise HTTPException(409, "Les données ont changé pendant l’analyse. Relancez l’aperçu.")
    option_dict = options.model_dump()
    batch = ImportBatch(
        id=uuid4(),
        user_id=actor.id,
        kind=kind,
        filename=filename.replace("\\", "/").split("/")[-1][:200],
        mode=options.mode,
        status="PREVIEW",
        file_digest=hashlib.sha256(raw).hexdigest(),
        database_digest=database_hash,
        integrity=signature(rows, option_dict, database_hash),
        expires_at=now() + timedelta(minutes=get_settings().import_expiry_minutes),
        payload=rows,
        options=option_dict,
        report=report,
        row_count=len(rows),
    )
    session.add(batch)
    audit(
        session,
        actor.id,
        "import_batch",
        batch.id,
        "preview",
        {"kind": kind, "rows": len(rows), "errors": report["errors"]},
    )
    commit(session)
    return batch


def get_batch(session, batch_id, actor, lock=False):
    query = select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.user_id == actor.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    batch = session.scalar(query)
    if not batch:
        raise HTTPException(404, "Lot introuvable pour cet utilisateur.")
    authorized(actor, batch.kind)
    return batch


def batch_view(batch):
    report = {key: value for key, value in batch.report.items() if key != "issues"}
    return {
        "id": batch.id,
        "user_id": batch.user_id,
        "kind": batch.kind,
        "filename": batch.filename,
        "mode": batch.mode,
        "status": batch.status,
        "expires_at": batch.expires_at,
        "created_at": batch.created_at,
        "row_count": batch.row_count,
        "integrity": batch.integrity,
        "report": report,
        "result": batch.result,
        "options": batch.options,
    }


def execute(session, batch_id, data, actor):
    if not data.confirmed:
        raise HTTPException(422, "Confirmation explicite obligatoire.")
    batch = get_batch(session, batch_id, actor, lock=True)
    if batch.kind == "initial_stock":
        from app.modules.stocks.imports import execute as stock_execute
        return stock_execute(session, batch, data, actor)
    if batch.status != "PREVIEW":
        raise HTTPException(409, "Ce lot a déjà été exécuté ou clôturé.")
    if batch.expires_at <= now():
        raise HTTPException(410, "Lot expiré. Téléversez à nouveau le fichier.")
    if not hmac.compare_digest(data.integrity, batch.integrity) or not hmac.compare_digest(
        batch.integrity, signature(batch.payload, batch.options, batch.database_digest)
    ):
        raise HTTPException(409, "L’intégrité du lot a changé. Recommencez l’analyse.")
    if batch.report["errors"]:
        raise HTTPException(422, "Import refusé : corrigez les erreurs bloquantes.")
    # Une seule transaction ; bloque les écritures concurrentes durant l'application.
    session.execute(
        text(
            "LOCK TABLE products, product_packagings, barcodes, categories, brands, suppliers, customers, product_suppliers IN SHARE ROW EXCLUSIVE MODE"
        )
    )
    if not hmac.compare_digest(database_digest(session), batch.database_digest):
        raise HTTPException(409, "Les données ont changé depuis l’aperçu. Recommencez l’analyse.")
    options = ImportOptions(**batch.options)
    checked = analyze(session, batch.kind, batch.payload, options)
    if checked["errors"]:
        raise HTTPException(409, "Les contraintes ont changé ; relancez la validation.")
    started = time.perf_counter()
    created = updated = skipped = packagings = 0
    try:
        # Sous verrou des tables : registre local, UNIQUE PostgreSQL toujours autoritaire.
        session.info["import_barcode_values"] = set(session.scalars(select(Barcode.value)))
        caches = taxonomies(session)
        for entry in checked["pending_taxonomies"]:
            model = Category if entry["kind"] == "category" else Brand
            item = model(
                id=uuid4(),
                name=entry["name"],
                name_key=normalize_name(entry["name"]),
                is_active=True,
            )
            session.add(item)
            caches[entry["kind"]][item.name_key] = item
            audit(
                session,
                actor.id,
                model.__tablename__,
                item.id,
                "create",
                {"source": "confirmed_import"},
            )
        session.flush()
        model = MODELS[batch.kind]
        existing = {
            getattr(item, "sku" if batch.kind == "products" else "code"): item
            for item in session.scalars(select(model))
        }
        suppliers = {item.code: item for item in session.scalars(select(Supplier))}
        for ordinal, entry in enumerate(batch.payload, 1):
            raw = entry["data"]
            identifier = (
                str(raw.get("sku" if batch.kind == "products" else "code", "")).strip().upper()
            )
            old = existing.get(identifier)
            if old and options.mode == "CREATE":
                skipped += 1
                continue
            if batch.kind == "products":
                payload = product_payload(
                    raw,
                    (
                        old.category_id
                        if old and "category_id" not in options.fields
                        else resolve_taxonomy(raw, "category", caches, options, set())
                    ),
                    (
                        old.brand_id
                        if old and "brand_id" not in options.fields
                        else resolve_taxonomy(raw, "brand", caches, options, set())
                    ),
                )
                if old:
                    existing_fields = {
                        field: getattr(old, field)
                        for field in ProductUpdate.model_fields
                        if field != "packagings"
                    }
                    existing_fields.update(
                        {field: getattr(payload, field) for field in options.fields}
                    )
                    existing_fields["packagings"] = [
                        {
                            field: getattr(package, field)
                            for field in (
                                "id",
                                "name",
                                "unit",
                                "factor",
                                "is_reference",
                                "is_saleable",
                                "is_active",
                            )
                        }
                        for package in old.packagings
                    ]
                    product = save_product(
                        session, ProductUpdate(**existing_fields), actor, old, do_commit=False
                    )
                    audit(
                        session,
                        actor.id,
                        "product",
                        old.id,
                        "import_update",
                        {"fields": options.fields},
                    )
                else:
                    product = save_product(session, payload, actor, do_commit=False)
                    packagings += len(product.packagings)
                    supplier_links = structured(raw.get("suppliers"), [])
                    if supplier_links:
                        session.flush()
                    for raw_link in supplier_links:
                        link = SupplierImportLink(**raw_link)
                        save_association(
                            session,
                            product.id,
                            association_data(
                                session, link, product.id, product.packagings, suppliers
                            ),
                            actor,
                            do_commit=False,
                        )
            else:
                payload = contact_payload(batch.kind, raw)
                if old:
                    fields = {
                        key: getattr(old, key)
                        for key in (
                            CustomerFields if batch.kind == "customers" else SupplierFields
                        ).model_fields
                    }
                    fields.update({key: getattr(payload, key) for key in options.fields})
                    payload = (CustomerFields if batch.kind == "customers" else SupplierFields)(
                        **fields
                    )
                save_contact(session, model, payload, actor, old, do_commit=False)
            updated += bool(old)
            created += not bool(old)
            if ordinal % 200 == 0:
                session.flush()
        session.flush()
        session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        batch.status = "COMPLETED"
        batch.result = {
            "created": created,
            "updated": updated,
            "skipped": skipped,
            "packagings_created": packagings,
            "errors": 0,
            "execution_ms": round((time.perf_counter() - started) * 1000, 2),
        }
        batch.payload = []  # Effacement des données temporaires après succès.
        audit(session, actor.id, "import_batch", batch.id, "completed", batch.result)
        commit(session)
    except Exception:
        session.rollback()
        failed = session.get(ImportBatch, batch_id)
        if failed:
            failed.status = "FAILED"
            failed.payload = []
            failed.result = {
                "created": 0,
                "updated": 0,
                "skipped": 0,
                "errors": 1,
                "message": "Transaction intégralement annulée.",
            }
            audit(
                session,
                actor.id,
                "import_batch",
                failed.id,
                "failed",
                {"errors": 1, "rolled_back": True},
            )
            commit(session)
        raise HTTPException(
            409,
            "Import annulé intégralement : conflit ou contrainte métier. Aucun produit du lot enregistré.",
        ) from None
    finally:
        session.info.pop("import_barcode_values", None)
    return batch
