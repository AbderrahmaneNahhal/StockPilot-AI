from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, noload, selectinload

from app.core.domain import normalize_name
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.match_text import designation, reference_key
from app.modules.catalog.matching import Candidate, MatchInput, MatchPackaging
from app.modules.catalog.models import Barcode, Brand, Product, ProductPackaging
from app.modules.partners.models import ProductSupplier, Supplier

MAX_RETRIEVAL = 64


def find_supplier(session: Session, name: str | None) -> Supplier | None:
    if not name:
        return None
    rows = session.scalars(select(Supplier).where(Supplier.is_active, or_(
        Supplier.name_key == normalize_name(name), func.lower(Supplier.code.collate("C")) == reference_key(name),
    )).limit(2)).all()
    return rows[0] if len(rows) == 1 else None


def load_candidates(session: Session, ids: set[UUID]) -> list[Candidate]:
    if not ids:
        return []
    rows = session.scalars(select(Product).where(Product.id.in_(ids), Product.is_active).options(
        noload(Product.category), joinedload(Product.brand), selectinload(Product.packagings).noload(ProductPackaging.barcodes),
    ))
    return [Candidate(row.id, row.sku, row.name, row.brand.name if row.brand else None, row.characteristics or {},
                      tuple(MatchPackaging(pack.id, pack.name, pack.unit) for pack in row.packagings if pack.is_active))
            for row in rows]


class PostgresCandidates:
    def __init__(self, session: Session, methods: set[str] | None = None):
        self.session = session
        self.methods = methods

    def enabled(self, method: str) -> bool:
        return self.methods is None or method in self.methods

    def brands(self, description: str) -> set[str]:
        words = normalize_name(description).split()
        phrases = {" ".join(words[start:end]).strip(".,:;()[]") for start in range(len(words))
                   for end in range(start + 1, min(start + 5, len(words) + 1))}
        if not phrases:
            return set()
        names = list(self.session.scalars(select(Brand.name).where(Brand.is_active, Brand.name_key.in_(phrases))))
        keys = {designation(name).normalized for name in names}
        return {key for key in keys if not any(key != other and f" {key} " in f" {other} " for other in keys)}

    def references(self, line: MatchInput):
        raw = (line.reference or "").strip()
        if not raw:
            return
        ref = reference_key(raw)
        if self.enabled("sku"):
            for product in self.session.scalars(select(Product.id).where(Product.is_active, Product.sku.in_({ref, ref.upper()}))):
                yield product, "sku", None
        if self.enabled("barcode"):
            identifiers = {raw}
            if ref.isdigit() or ref.startswith("sp-"):
                identifiers.add(ref.upper())
            for product, pack in self.session.execute(select(ProductPackaging.product_id, ProductPackaging.id)
                .join(Barcode).where(ProductPackaging.is_active, Barcode.value.in_(identifiers))):
                yield product, "barcode", pack
        if line.supplier_id and self.enabled("supplier_reference"):
            for product, pack in self.session.execute(select(ProductSupplier.product_id, ProductSupplier.packaging_id).where(
                ProductSupplier.supplier_id == line.supplier_id, ProductSupplier.is_active,
                ProductSupplier.reference_key.in_({raw.casefold(), ref}),
            )):
                yield product, "supplier_reference", pack

    def candidates(self, line: MatchInput) -> list[Candidate]:
        methods, hints = defaultdict(dict), defaultdict(lambda: defaultdict(set))
        for product, method, packaging in self.references(line):
            methods[product][method] = 1.0
            if packaging:
                hints[product][method].add(packaging)

        query = designation(line.description)
        if query.normalized:
            self.designations(line, query, methods)
        products = load_candidates(self.session, set(methods))
        for product in products:
            product.sources = methods[product.id]
            product.packaging_hints = dict(hints[product.id])
            if query.normalized and self.enabled("designation") and designation(product.name).normalized == query.normalized:
                product.sources["designation"] = 1.0
        return [product for product in products if product.sources]

    def designations(self, line: MatchInput, query, methods):
        key = normalize_name(line.description)
        terms = {key, query.normalized} - {""}
        if self.enabled("designation"):
            for product in self.session.scalars(select(Product.id).where(Product.is_active,
                Product.name_key.in_(terms)).order_by(Product.id).limit(MAX_RETRIEVAL)):
                methods[product]["designation"] = 1.0
        if self.enabled("supplier_alias") or self.enabled("validated_alias"):
            scope = ProductAlias.supplier_id.is_(None)
            if line.supplier_id and self.enabled("supplier_alias"):
                scope = or_(scope, ProductAlias.supplier_id == line.supplier_id)
            for product, supplier in self.session.execute(select(ProductAlias.product_id, ProductAlias.supplier_id)
                .join(Product, Product.id == ProductAlias.product_id).where(Product.is_active, scope,
                       ProductAlias.status == "VALIDATED", ProductAlias.normalized == query.normalized)
                .order_by(ProductAlias.product_id).limit(MAX_RETRIEVAL)):
                method = "supplier_alias" if supplier else "validated_alias"
                if self.enabled(method):
                    methods[product][method] = 1.0
        if line.supplier_id and self.enabled("supplier_designation"):
            rows = self.session.execute(select(ProductSupplier.product_id, ProductSupplier.designation)
                .join(Product, Product.id == ProductSupplier.product_id).where(
                    Product.is_active, ProductSupplier.supplier_id == line.supplier_id, ProductSupplier.is_active,
                    ProductSupplier.designation != "", or_(*(ProductSupplier.designation.op("%", is_comparison=True)(term)
                         for term in terms))).order_by(ProductSupplier.product_id).limit(MAX_RETRIEVAL))
            for product, name in rows:
                if designation(name).normalized == query.normalized:
                    methods[product]["supplier_designation"] = 1.0
        if self.enabled("trigram"):
            score = func.greatest(*(func.similarity(Product.name_key, term) for term in sorted(terms)))
            query_nearby = select(Product.id, score).where(Product.is_active, or_(*(
                Product.name_key.op("%", is_comparison=True)(term) for term in sorted(terms)
            ))).order_by(score.desc(), Product.id).limit(MAX_RETRIEVAL)
            for product, similarity in self.session.execute(query_nearby):
                methods[product]["trigram"] = float(similarity)
        if self.enabled("terms"):
            self.commercial_terms(query, methods)

    def commercial_terms(self, query, methods):
        families = query.attributes.get("family", ())
        tokens = {term for term in query.terms if term.isalpha() and len(term) >= 4} - {"pages"}
        tokens = sorted(families or tokens, key=lambda term: (-len(term), term))[:4]
        if not tokens:
            return
        rows = self.session.execute(select(Product.id, Product.name).where(Product.is_active, or_(*(
            Product.name_key.contains(token, autoescape=True) for token in tokens
        ))).order_by(Product.id).limit(MAX_RETRIEVAL))
        for product, name in rows:
            terms = designation(name).terms
            common = query.terms & terms
            if common and (not families or terms.intersection(families)):
                methods[product]["terms"] = len(common) / len(query.terms | terms)
