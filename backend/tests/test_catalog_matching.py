from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.domain import normalize_name
from app.core.models import AuditEvent
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.match_repository import PostgresCandidates
from app.modules.catalog.match_text import designation
from app.modules.catalog.matching import MatchInput, match
from app.modules.catalog.models import Barcode, Product, ProductPackaging
from app.modules.documents.models import Document
from app.modules.documents.schemas import Evidence, ExtractedField, Extraction
from app.modules.partners.models import ProductSupplier, Supplier
from app.modules.stocks.models import StockMovement


@pytest.fixture
def inventory(db, taxonomies):
    category, brand = taxonomies
    items = []
    for suffix, pages, unit in [("48", "48", "CARTON"), ("96", "96", "BOX")]:
        name = f"Cahier grands carreaux {pages} pages A4"
        product = Product(sku=f"TEST-C-{suffix}", name=name, name_key=normalize_name(name), category_id=category.id,
                          brand_id=brand.id, characteristics={"pages": pages})
        db.add(product)
        db.flush()
        pack = ProductPackaging(product_id=product.id, name=unit, name_key=unit.lower(), unit=unit, factor=1, is_reference=True)
        db.add(pack)
        db.flush()
        items.append((product, pack))
    suppliers = [Supplier(name=f"Papeterie fictive {key}", name_key=f"papeterie fictive {key}", code=f"QA-F-{key}") for key in ("a", "b")]
    db.add_all(suppliers)
    db.flush()
    db.add_all([Barcode(packaging_id=items[1][1].id, value="X-CODE-96", format="CODE128", kind="MANUFACTURER"),
                Barcode(packaging_id=items[0][1].id, value="X-CoDe-96", format="CODE128", kind="MANUFACTURER")])
    db.add(ProductSupplier(supplier_id=suppliers[0].id, product_id=items[0][0].id, packaging_id=items[0][1].id,
                           reference="PS-R-945", reference_key="ps-r-945"))
    db.commit()
    return items, suppliers


def test_postgres_matching_uses_sources_and_checks_business_attributes(db, inventory):
    items, suppliers = inventory
    source = PostgresCandidates(db)
    named = match(MatchInput("Daftar moraba3at kbir ٩٦ saf7a A4", packaging="boitat"), source)
    assert named["state"] == "PROPOSED" and named["proposed_product_id"] == items[1][0].id
    named_ar = match(MatchInput("دفتر مربعات كبيرة ٩٦ صفحة A4", packaging="علبة"), source)
    assert named_ar["proposed_product_id"] == items[1][0].id
    assert match(MatchInput("دفتر مربعات"), source)["state"] == "AMBIGUOUS"
    exact = match(MatchInput("Cahier 96 pages", "X-CODE-96"), source)
    assert exact["state"] == "EXACT" and exact["candidates"][0]["packaging"]["id"] == items[1][1].id
    assert match(MatchInput(reference="X-CoDe-96"), source)["proposed_product_id"] == items[0][0].id
    conflict = match(MatchInput("Cahier 48 pages", "X-CODE-96", "carton"), source)
    assert conflict["state"] == "CONTRADICTORY"
    assert set(conflict["candidates"][0]["conflicts"]) >= {"pages", "packaging"}
    supplier = match(MatchInput("", "PS-R-945", supplier_id=suppliers[0].id), source)
    assert supplier["proposed_product_id"] == items[0][0].id
    assert match(MatchInput("", "PS-R-945", supplier_id=suppliers[1].id), source)["state"] == "UNKNOWN"
    assert match(MatchInput("Cahier 96 pages", "X-UNKNOWN-96"), source)["state"] == "CONTRADICTORY"
    typo = match(MatchInput("Cahler grands carreaux 96 pages A4"), PostgresCandidates(db, {"trigram"}))
    assert typo["candidates"][0]["sources"]["trigram"] > .5


def test_approved_aliases_are_scoped_and_can_remain_ambiguous(db, accounts, inventory):
    items, suppliers = inventory
    designation_text = "الاسم التجاري الاختباري"
    reviewer = accounts["users"]["ADMIN"].id
    for item, supplier in zip(items, suppliers, strict=True):
        db.add(ProductAlias(product_id=item[0].id, supplier_id=supplier.id, original=designation_text,
                            normalized=designation(designation_text).normalized, language="ar", source="test",
                            status="VALIDATED", validated_by=reviewer))
    db.add(ProductAlias(product_id=items[0][0].id, original="test provisoire", normalized="test provisoire",
                        language="fr", source="test", status="PENDING"))
    db.commit()
    source = PostgresCandidates(db)
    for item, supplier in zip(items, suppliers, strict=True):
        scoped = match(MatchInput(designation_text, supplier_id=supplier.id), source)
        assert scoped["proposed_product_id"] == item[0].id
        assert "supplier_alias" in scoped["candidates"][0]["sources"]
    assert match(MatchInput(designation_text), source)["state"] == "UNKNOWN"
    assert match(MatchInput("test provisoire"), source)["state"] == "UNKNOWN"
    for item in items:
        db.add(ProductAlias(product_id=item[0].id, original=designation_text, normalized=designation(designation_text).normalized,
                            language="ar", source="test", status="VALIDATED", validated_by=reviewer))
    db.commit()
    assert match(MatchInput(designation_text), source)["state"] == "AMBIGUOUS"


def test_review_preserves_original_checks_roles_versions_and_inventory(api_client, db, accounts, auth_headers, inventory, monkeypatch):
    monkeypatch.setattr(get_settings(), "document_matching_enabled", True)
    items, suppliers = inventory
    owner = accounts["users"]["ADMIN"]
    original = "دفتر مربعات كبيرة ٩٦ صفحة A4"
    extracted = Extraction(header={"supplier": ExtractedField(value=suppliers[0].name),
                                   "document_type": ExtractedField(value="DELIVERY_NOTE")},
                           lines=[{"description": ExtractedField(state="FOUND", value=original, raw=original,
                                   evidence=[Evidence(page=1, engine="tesseract", text=original, box=(.1,.1,.5,.2))]),
                                   "quantity": ExtractedField(value="3"), "packaging": ExtractedField(value="علبة")}], pages=[])
    review = extracted.values().model_dump(mode="json")
    doc = Document(owner_id=owner.id, filename="fixture.pdf", media_type="application/pdf", sha256=uuid4().hex * 2,
                   size=10, page_count=1, document_type="DELIVERY_NOTE", status="REVIEW", max_attempts=3,
                   extraction=extracted.model_dump(mode="json"), review=review, checks={"matches": [], "issues": [], "calculated": {}})
    db.add(doc)
    db.commit()
    headers = auth_headers()
    path = f"/api/v1/documents/{doc.id}/lines/0/catalog"
    result = api_client.get(path, headers=headers)
    assert result.status_code == 200, result.text
    assert result.json()["original_extracted"] == original
    assert result.json()["state"] == "PROPOSED"
    assert api_client.get(path, headers=auth_headers("STOCK_MANAGER")).status_code == 404
    assert api_client.get(path, headers=auth_headers("SALES_AGENT")).status_code == 403
    before = [db.scalar(select(func.count()).select_from(model)) for model in (Product, ProductPackaging, StockMovement)]
    body = {"version": 1, "product_id": str(items[1][0].id), "alias_scope": "supplier"}
    assert api_client.put(path, headers=auth_headers("CUSTOMER"), json=body).status_code == 403
    response = api_client.put(path, headers=headers, json=body)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["checks"]["catalog_confirmations"]["0"]["product_id"] == body["product_id"]
    assert data["checks"]["catalog_confirmations"]["0"]["candidates"][0]["product_id"] == body["product_id"]
    assert data["review"] == review
    assert data["extraction"] == extracted.model_dump(mode="json")
    assert api_client.put(path, headers=headers, json=body).status_code == 409
    replay = api_client.put(path, headers=headers, json={**body, "version": 2})
    assert replay.status_code == 200
    assert replay.json()["checks"]["catalog_confirmations"]["0"]["alias_id"] == data["checks"]["catalog_confirmations"]["0"]["alias_id"]
    assert db.scalar(select(func.count()).select_from(ProductAlias)) == 1
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "document.match.confirm")) == 2
    manual = api_client.get(path + "?q=TEST-C-48", headers=headers).json()
    assert manual["manual_candidates"][0]["sku"] == "TEST-C-48"
    conflict = api_client.put(path, headers=headers, json={"version": 3, "product_id": str(items[0][0].id)})
    assert conflict.status_code == 422
    review["lines"][0]["quantity"] = "4"
    updated = api_client.put(f"/api/v1/documents/{doc.id}/review", headers=headers, json={"version": 3, **review})
    assert updated.status_code == 200 and updated.json()["checks"]["catalog_confirmations"]
    review["lines"][0]["description"] = "Cahier 48 pages"
    updated = api_client.put(f"/api/v1/documents/{doc.id}/review", headers=headers, json={"version": 4, **review})
    assert updated.status_code == 200 and not updated.json()["checks"].get("catalog_confirmations")
    assert [db.scalar(select(func.count()).select_from(model)) for model in (Product, ProductPackaging, StockMovement)] == before
