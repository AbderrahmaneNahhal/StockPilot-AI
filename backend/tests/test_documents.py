import io
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from PIL import Image
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.core.models import AuditEvent
from app.modules.documents import queue, worker
from app.modules.documents.checks import check_document
from app.modules.documents.engines import open_pdf, render_pdf
from app.modules.documents.extract import field_value, merge, number, unit
from app.modules.documents.models import Document
from app.modules.documents.schemas import Evidence, ReviewValues
from app.modules.stocks.models import StockMovement

API = "/api/v1/documents"
CORPUS = Path(__file__).resolve().parents[2] / "ai_lab/datasets/synthetic/documents-v1"


@pytest.fixture
def document_store(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "document_root", tmp_path / "private-documents")
    return settings


def upload(client, headers, name="fictif-dev-fr-native.pdf", content=None, media="application/pdf"):
    return client.post(API, headers=headers, files={"file": (name, content if content is not None else (CORPUS / name).read_bytes(), media)})


def photo(width, height):
    result = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(result, format="PNG")
    return result.getvalue()


def use_test_sessions(monkeypatch, db):
    factory = sessionmaker(bind=db.bind, join_transaction_mode="create_savepoint")
    monkeypatch.setattr(worker, "Session", lambda _engine: factory())
    monkeypatch.setattr(worker, "get_engine", lambda: db.bind)
    monkeypatch.setattr(worker, "HEARTBEAT", None)


def load(client, headers, document_id):
    response = client.get(f"{API}/{document_id}", headers=headers)
    assert response.status_code == 200
    return response.json()


def test_native_pipeline_keeps_evidence_and_versions(api_client, db, auth_headers, document_store, monkeypatch):
    headers = auth_headers()
    before = db.scalar(select(func.count()).select_from(StockMovement))
    reply = upload(api_client, headers)
    assert reply.status_code == 202 and reply.json()["status"] == "QUEUED"
    document_id = reply.json()["id"]
    db.rollback()
    use_test_sessions(monkeypatch, db)
    assert worker.run_once(Event())
    draft = load(api_client, headers, document_id)
    assert draft["status"] == "REVIEW"
    assert draft["review"]["header"]["number"] == "FICT-0001"
    assert len(draft["extraction"]["lines"]) == 3
    assert draft["extraction"]["pages"][0]["engine"] == "pdfium"
    evidence = draft["extraction"]["lines"][0]["quantity"]["evidence"][0]
    assert evidence["page"] == 1 and evidence["box"] and evidence["confidence"] is None
    preview = api_client.get(f"{API}/{document_id}/pages/1", headers=headers)
    assert preview.content.startswith(b"\x89PNG") and preview.headers["cache-control"] == "private, no-store"
    original = api_client.get(f"{API}/{document_id}/original", headers=headers)
    assert original.content == (CORPUS / "fictif-dev-fr-native.pdf").read_bytes()
    assert "attachment" in original.headers["content-disposition"]
    assert original.headers["content-type"] == "application/octet-stream"
    edited = {"version": draft["version"], **draft["review"]}
    edited["header"]["number"] = "FICT-REVU"
    updated = api_client.put(f"{API}/{document_id}/review", json=edited, headers=headers)
    assert updated.status_code == 200
    corrected = updated.json()
    assert corrected["version"] == draft["version"] + 1
    assert corrected["review"]["header"]["number"] == "FICT-REVU"
    assert corrected["extraction"]["header"]["number"]["value"] == "FICT-0001"
    changes = corrected["corrections"][0]["changes"]
    assert changes == {"version": corrected["version"], "fields": ["header"]}
    assert api_client.put(f"{API}/{document_id}/review", json=edited, headers=headers).status_code == 409
    assert api_client.post(f"{API}/{document_id}/validate", json={"version": draft["version"], "acknowledge_issues": True}, headers=headers).status_code == 409
    assert api_client.post(f"{API}/{document_id}/validate", json={"version": corrected["version"]}, headers=headers).status_code == 422
    final = api_client.post(f"{API}/{document_id}/validate", json={"version": corrected["version"], "acknowledge_issues": True}, headers=headers)
    assert final.status_code == 200 and final.json()["validated_version"] == corrected["version"]
    assert db.scalar(select(func.count()).select_from(StockMovement)) == before
    assert db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action == "document.validate")) == 1


@pytest.mark.parametrize("fixture,media,pages", [
    ("fictif-dev-fr-scan.pdf", "application/pdf", 1), ("fictif-dev-fr-hybride.pdf", "application/pdf", 2),
    ("fictif-dev-mix-photo.jpg", "image/jpeg", 1), ("fictif-test-fr-bl.png", "image/png", 1),
])
def test_probe_accepts_real_file_formats(api_client, auth_headers, document_store, fixture, media, pages):
    response = upload(api_client, auth_headers(), fixture, media=media)
    assert response.status_code == 202, response.text
    assert response.json()["page_count"] == pages


def test_content_and_limits_are_checked(api_client, auth_headers, document_store, monkeypatch):
    headers = auth_headers()
    assert upload(api_client, headers, content=b"not a PDF").status_code == 415
    assert upload(api_client, headers, content=b"%PDF-1.7\nbad\n%%EOF").status_code == 422
    assert upload(api_client, headers, "impostor.pdf", photo(20, 20)).status_code == 415
    monkeypatch.setattr(document_store, "document_max_bytes", 2000)
    assert upload(api_client, headers, content=b"%PDF-" + b"a" * 2000).status_code == 413
    monkeypatch.setattr(document_store, "document_max_bytes", 5 * 1024 * 1024)
    monkeypatch.setattr(document_store, "document_max_pixels", 100_000)
    assert upload(api_client, headers, "oversize.png", photo(500, 500), "image/png").status_code == 422
    monkeypatch.setattr(document_store, "document_max_pixels", 18_000_000)
    monkeypatch.setattr(document_store, "document_max_pages", 1)
    assert upload(api_client, headers, "fictif-dev-fr-hybride.pdf").status_code == 422


def test_authorization_duplicates_and_no_public_files(api_client, db, auth_headers, document_store):
    admin, manager, sales, customer = (auth_headers(role) for role in ("ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"))
    body = (CORPUS / "fictif-dev-fr-native.pdf").read_bytes()
    assert upload(api_client, {}, content=body).status_code == 401
    assert upload(api_client, sales, content=body).status_code == 403
    assert upload(api_client, customer, content=body).status_code == 403
    doc = upload(api_client, admin, "../../faux.pdf", body).json()
    assert doc["filename"] == "faux.pdf"
    doc_id = doc["id"]
    duplicate = upload(api_client, admin, "autre.pdf", body)
    assert duplicate.status_code == 200 and duplicate.json()["duplicate"] and duplicate.json()["id"] == doc_id
    assert upload(api_client, manager, "autre.pdf", body).json()["id"] != doc_id
    assert api_client.get(API, headers=manager).json()["total"] == 1
    assert api_client.get(API, headers=admin).json()["total"] == 2
    for suffix in ("", "/original", "/pages/1"):
        assert api_client.get(f"{API}/{doc_id}{suffix}", headers=manager).status_code == 404
        assert api_client.get(f"{API}/{doc_id}{suffix}").status_code == 401
    assert api_client.post(f"{API}/{doc_id}/retry", headers=manager).status_code == 404
    assert api_client.put(f"{API}/{doc_id}/review", headers=manager, json={"version": 1, "header": {}, "lines": [], "source_lines": []}).status_code == 404
    assert api_client.post(f"{API}/{doc_id}/validate", headers=manager, json={"version": 1}).status_code == 404
    assert api_client.get(f"/storage/documents/{doc_id}/original").status_code == 404
    assert db.scalar(select(func.count()).select_from(Document)) == 2


def test_claim_recovers_after_interruption_and_fences_stale_worker(api_client, db, auth_headers, document_store):
    headers = auth_headers()
    document_id = upload(api_client, headers).json()["id"]
    db.rollback()
    old = queue.claim(db)
    assert str(old.document_id) == document_id and queue.claim(db) is None
    assert queue.progress(db, old, 1)
    with db.begin():
        db.execute(update(Document).where(Document.id == old.document_id).values(lease_until=func.clock_timestamp() - text("interval '1 second'")))
    new = queue.claim(db)
    assert new.attempt_id != old.attempt_id and new.document_id == old.document_id
    assert not queue.progress(db, old, 1) and not queue.finish(db, old, error="TIMEOUT")
    assert queue.finish(db, new, error="INTERRUPTED")
    last = queue.claim(db)
    assert queue.finish(db, last, error="PROCESS_FAILED")
    state = load(api_client, headers, document_id)
    assert [item["status"] for item in state["attempts"]] == ["FAILED", "INTERRUPTED", "INTERRUPTED"]
    assert api_client.post(f"{API}/{document_id}/retry", headers=headers).status_code == 409


def test_worker_process_timeout_and_controlled_retry(api_client, db, auth_headers, document_store, monkeypatch):
    headers = auth_headers()
    doc_id = upload(api_client, headers).json()["id"]
    db.rollback()
    use_test_sessions(monkeypatch, db)
    monkeypatch.setattr(document_store, "document_timeout_seconds", 1)
    monkeypatch.setattr(worker, "start", lambda *_: subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"], start_new_session=os.name == "posix"))
    assert worker.run_once(Event())
    assert load(api_client, headers, doc_id)["attempts"][0]["error_code"] == "TIMEOUT"
    assert api_client.post(f"{API}/{doc_id}/retry", headers=headers).status_code == 202
    assert api_client.post(f"{API}/{doc_id}/retry", headers=headers).status_code == 409


def test_real_decoder_handles_ocr_engine_failure(api_client, db, auth_headers, document_store, monkeypatch):
    headers = auth_headers()
    doc_id = upload(api_client, headers, "fictif-dev-fr-scan.pdf").json()["id"]
    db.rollback()
    use_test_sessions(monkeypatch, db)
    monkeypatch.setattr(document_store, "document_tesseract", "stockpilot-test-tesseract-inexistant")
    assert worker.run_once(Event())
    state = load(api_client, headers, doc_id)
    assert state["status"] == "FAILED" and state["attempts"][0]["error_code"] == "OCR_FAILED"
    assert api_client.get(f"{API}/{doc_id}/pages/1", headers=headers).status_code == 404


def test_catalog_conversion_and_arithmetic(api_client, db, auth_headers, product_payload):
    assert api_client.post("/api/v1/products", json=product_payload, headers=auth_headers()).status_code == 201
    values = ReviewValues.model_validate({
        "header": {"document_type": "INVOICE", "total_excl_tax": "21", "tax": "2", "total_incl_tax": "90"},
        "lines": [
            {"reference": "TEST-BLUE-001", "quantity": "2", "packaging": "Carton", "unit_price": "10", "amount": "5"},
            {"reference": "TEST-BLUE-001", "quantity": "-1", "packaging": "ramette"},
        ], "source_lines": [None, None],
    })
    result = check_document(db, values)
    assert result["matches"][0]["packaging"]["quantity"] == "40.000000"
    assert result["calculated"]["line_1"] == "20.00"
    assert {issue["code"] for issue in result["issues"]} >= {
        "TOTAL_MISMATCH", "LINE_TOTAL_MISMATCH", "INVALID_QUANTITY", "MISSING_PRICE", "UNKNOWN_PACKAGING", "CONVERSION_IMPOSSIBLE",
    }


def test_french_arabic_decimal_and_conflicting_occurrences():
    from decimal import Decimal

    assert number("١ ٢٣٤,٥٠") == Decimal("1234.5")
    assert number("1.234,50") == Decimal("1234.5")
    assert unit("علبة") == "BOX"
    source = Evidence(page=2, text="25", engine="tesseract", confidence=67)
    assert field_value("packaging", "Boîte / Carton", source).state == "AMBIGUOUS"
    value = merge(field_value("quantity", "25", source), field_value("quantity", "٢٦", source))
    assert value.state == "AMBIGUOUS" and value.value is None and len(value.evidence) == 2


def test_pdf_raster_obeys_configured_pixel_ceiling():
    max_pixels = 2_100_000
    source = CORPUS / "fictif-dev-fr-native.pdf"
    with open_pdf(source, 1, max_pixels) as pdf, closing(pdf[0]) as page:
        with closing(render_pdf(page, max_pixels)) as bitmap:
            assert bitmap.width * bitmap.height <= max_pixels
