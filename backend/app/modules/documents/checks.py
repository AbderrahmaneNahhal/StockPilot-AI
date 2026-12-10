from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.domain import normalize_name
from app.modules.catalog.models import Barcode, Product, ProductPackaging
from app.modules.documents.extract import unit
from app.modules.documents.schemas import ReviewValues
from app.modules.partners.models import ProductSupplier, Supplier
from app.modules.stocks.service import exact_quantities, reference_quantity

CENT = Decimal("0.01")


class DocumentChecks:
    def __init__(self):
        self.issues = []
        self.matches = []
        self.calculated = {}

    def issue(self, code: str, message: str, line: int | None = None, field: str | None = None):
        self.issues.append({"code": code, "message": message, "line": line, "field": field})

    def dump(self):
        return {"issues": self.issues, "matches": self.matches, "calculated": self.calculated}


def reference_candidates(session: Session, values: ReviewValues, checks: DocumentChecks):
    refs = {line.reference for line in values.lines if line.reference}
    candidates = defaultdict(set)
    packaging = defaultdict(set)
    if not refs:
        return candidates, packaging
    for sku, product_id in session.execute(select(Product.sku, Product.id).where(Product.sku.in_(refs), Product.is_active)):
        candidates[sku].add(product_id)
    for code, product_id, packaging_id in session.execute(
        select(Barcode.value, ProductPackaging.product_id, ProductPackaging.id)
        .join(ProductPackaging, ProductPackaging.id == Barcode.packaging_id)
        .join(Product, Product.id == ProductPackaging.product_id)
        .where(Barcode.value.in_(refs), Product.is_active, ProductPackaging.is_active)
    ):
        candidates[code].add(product_id)
        packaging[code, product_id].add(packaging_id)
    if values.header.supplier:
        supplier_ids = session.scalars(select(Supplier.id).where(
            Supplier.is_active, Supplier.name_key == normalize_name(values.header.supplier),
        ).limit(2)).all()
        if len(supplier_ids) > 1:
            checks.issue("AMBIGUOUS_SUPPLIER", "Plusieurs fournisseurs portent exactement ce nom.", field="supplier")
        elif supplier_ids:
            references = defaultdict(list)
            for ref in refs:
                references[ref.casefold()].append(ref)
            for ref_key, product_id, pack_id in session.execute(
                select(ProductSupplier.reference_key, ProductSupplier.product_id, ProductSupplier.packaging_id)
                .join(Product, Product.id == ProductSupplier.product_id)
                .where(ProductSupplier.supplier_id == supplier_ids[0], ProductSupplier.reference_key.in_(references),
                       ProductSupplier.is_active, Product.is_active)
            ):
                for ref in references[ref_key]:
                    candidates[ref].add(product_id)
                    if pack_id:
                        packaging[ref, product_id].add(pack_id)
    return candidates, packaging


@exact_quantities
def check_document(session: Session, values: ReviewValues) -> dict:
    checks = DocumentChecks()
    header = values.header
    invoice = header.document_type == "INVOICE"
    required = ["document_type", "number", "date", "supplier"]
    if invoice:
        required.extend(["currency", "total_excl_tax", "tax", "total_incl_tax"])
    for field in required:
        if getattr(header, field) is None:
            checks.issue("MISSING_HEADER", "Champ documentaire à compléter.", field=field)
    if not values.lines:
        checks.issue("MISSING_LINES", "Aucune ligne de produit n’a été confirmée.")

    candidates, hints = reference_candidates(session, values, checks)
    ids = {item for options in candidates.values() for item in options}
    products = {product.id: product for product in session.scalars(select(Product).where(Product.id.in_(ids)))} if ids else {}
    for index, line in enumerate(values.lines):
        quantity = line.quantity
        valid_quantity = quantity is not None and quantity > 0
        if not valid_quantity:
            checks.issue("INVALID_QUANTITY", "Quantité absente, illisible ou non positive.", index, "quantity")
        options = candidates[line.reference]
        if len(options) != 1:
            code = "UNIDENTIFIED_PRODUCT" if not options else "AMBIGUOUS_PRODUCT"
            message = "Aucune correspondance exacte dans le catalogue." if not options else "Plusieurs produits correspondent à cette référence."
            checks.issue(code, message, index, "reference")
            if not line.packaging or unit(line.packaging) not in {"BOX", "CARTON", "PIECE", "PACK", "REAM"}:
                checks.issue("UNKNOWN_PACKAGING", "Conditionnement à préciser.", index, "packaging")
        else:
            product = products[next(iter(options))]
            source_packaging = hints[line.reference, product.id]
            eligible = [pack for pack in product.packagings if pack.is_active]
            label = normalize_name(line.packaging or "")
            if line.packaging:
                eligible = [pack for pack in eligible if pack.unit == unit(line.packaging) or pack.name_key == label]
            if source_packaging:
                eligible = [pack for pack in eligible if pack.id in source_packaging]
            elif not line.packaging:
                eligible = []  # Absence de conditionnement explicite ou lié au code.
            match = {"line": index, "product_id": str(product.id), "sku": product.sku, "packaging": None}
            checks.matches.append(match)
            if len(eligible) != 1:
                checks.issue("UNKNOWN_PACKAGING", "Conditionnement inconnu, contradictoire ou non unique pour ce produit.", index, "packaging")
                checks.issue("CONVERSION_IMPOSSIBLE", "La quantité en conditionnement de référence reste indéterminée.", index, "quantity")
            else:
                pack = eligible[0]
                match["packaging"] = {"id": str(pack.id), "label": pack.name, "factor": str(pack.factor), "version": pack.version, "quantity": None}
                if valid_quantity:
                    try:
                        converted = reference_quantity(quantity, pack.factor)
                    except HTTPException:
                        checks.issue("CONVERSION_IMPOSSIBLE", "La conversion exacte excède les limites du stock.", index, "quantity")
                    else:
                        match["packaging"]["quantity"] = str(converted)

        if invoice and line.unit_price is None:
            checks.issue("MISSING_PRICE", "Prix unitaire absent ou illisible.", index, "unit_price")
        if line.unit_price is not None and line.unit_price < 0:
            checks.issue("INVALID_PRICE", "Le prix unitaire est négatif.", index, "unit_price")
        valid_discount = line.discount is None or 0 <= line.discount <= 100
        if not valid_discount:
            checks.issue("INVALID_DISCOUNT", "La remise doit être comprise entre 0 et 100 %.", index, "discount")
        if valid_quantity and line.unit_price is not None and line.unit_price >= 0 and valid_discount:
            expected = (quantity * line.unit_price * (1 - (line.discount or 0) / Decimal(100))).quantize(CENT, rounding=ROUND_HALF_UP)
            checks.calculated[f"line_{index + 1}"] = str(expected)
            if line.amount is not None and abs(line.amount - expected) > CENT:
                checks.issue("LINE_TOTAL_MISMATCH", "Quantité, prix et remise ne correspondent pas au montant de la ligne.", index, "amount")
        if invoice and line.amount is None:
            checks.issue("MISSING_AMOUNT", "Montant de ligne absent ou illisible.", index, "amount")

    if values.lines and all(line.amount is not None for line in values.lines):
        total = sum(line.amount for line in values.lines)
        checks.calculated["total_excl_tax"] = str(total)
        if header.total_excl_tax is not None and abs(total - header.total_excl_tax) > CENT:
            checks.issue("SUBTOTAL_MISMATCH", "La somme des montants de ligne diffère du total HT.", field="total_excl_tax")
    if header.total_excl_tax is not None and header.tax is not None:
        total = header.total_excl_tax + header.tax
        checks.calculated["total_incl_tax"] = str(total)
        if header.total_incl_tax is not None and abs(total - header.total_incl_tax) > CENT:
            checks.issue("TOTAL_MISMATCH", "Le total HT et la TVA ne correspondent pas au total TTC.", field="total_incl_tax")
    return checks.dump()
