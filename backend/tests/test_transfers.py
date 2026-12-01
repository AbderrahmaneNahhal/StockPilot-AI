import base64
from copy import deepcopy
from datetime import timedelta
from io import BytesIO
import json
from pathlib import Path
import time

import pytest
from openpyxl import load_workbook, Workbook
from sqlalchemy import func, select

from app.modules.auth.security import now
from app.modules.catalog.models import Product, ProductPackaging, Barcode, Category
from app.modules.transfers.models import ImportBatch
from app.modules.transfers.files import COLUMNS, template_rows, write_file
from app.modules.transfers.schemas import ImportOptions
from app.modules.transfers import service


def uploaded(client, headers, *, kind="products", format="csv", count=1, options=None, rows=None):
    raw = write_file(COLUMNS[kind], rows or template_rows(kind, count), format)
    response = client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("fictif." + format, raw, "application/octet-stream")},
        data={
            "kind": kind,
            "options": json.dumps(options if options is not None else {"create_taxonomies": True}),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def confirm(client, headers, batch, **values):
    return client.post(
        f'/api/v1/imports/{batch["id"]}/confirm',
        headers=headers,
        json={"confirmed": True, "integrity": batch["integrity"], **values},
    )


@pytest.mark.parametrize("format", ["csv", "xlsx"])
def test_import_valid_preview_without_business_writes_and_exact_once(
    api_client, auth_headers, db, format
):
    headers = auth_headers()
    before = db.scalar(select(func.count()).select_from(Category))
    batch = uploaded(api_client, headers, format=format, count=3)
    assert batch["report"]["errors"] == 0
    assert db.scalar(select(func.count()).select_from(Product)) == 0
    assert db.scalar(select(func.count()).select_from(Category)) == before
    assert confirm(api_client, headers, batch, confirmed=False).status_code == 422
    result = confirm(api_client, headers, batch)
    assert result.status_code == 200, result.text
    assert result.json()["result"]["created"] == 3
    assert db.scalar(select(func.count()).select_from(ProductPackaging)) == 6
    assert db.scalar(select(func.count()).select_from(Barcode)) == 6
    assert confirm(api_client, headers, batch).status_code == 409
    assert db.scalar(select(ImportBatch)).payload == []


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_partner_imports_and_exports(api_client, auth_headers, db, kind):
    headers = auth_headers()
    batch = uploaded(api_client, headers, kind=kind, count=3)
    assert confirm(api_client, headers, batch).json()["result"]["created"] == 3
    for format in ("csv", "xlsx"):
        result = api_client.get(
            f"/api/v1/exports/{kind}?format={format}&city=Rabat", headers=headers
        )
        assert (
            result.status_code == 200 and "password" not in result.text[:100]
            if format == "csv"
            else result.status_code == 200
        )
        if format == "csv":
            assert "Rabat" in result.content.decode(
                "utf-8-sig"
            ) and "Casablanca" not in result.content.decode("utf-8-sig")


def test_mapping_and_explicit_taxonomy_creation(api_client, auth_headers, db):
    headers = auth_headers()
    batch = uploaded(api_client, headers, options={})
    assert batch["report"]["errors"] > 0
    assert confirm(api_client, headers, batch).status_code == 422
    category = api_client.post(
        "/api/v1/categories", headers=headers, json={"name": "Rapprochement fictif"}
    ).json()
    batch = uploaded(
        api_client, headers, options={"category_mapping": {"Démo · Écriture": category["id"]}}
    )
    assert batch["report"]["errors"] == 0
    assert confirm(api_client, headers, batch).status_code == 200
    assert db.scalar(select(Product)).category_id == __import__("uuid").UUID(category["id"])


def test_duplicate_skus_barcodes_invalid_packaging_and_report(api_client, auth_headers):
    headers = auth_headers()
    row = template_rows("products")[0]
    batch = uploaded(api_client, headers, rows=[row, row])
    assert batch["report"]["duplicates"] == 1 and batch["report"]["invalid_rows"] == 1
    assert confirm(api_client, headers, batch).status_code == 422
    report = api_client.get(f'/api/v1/imports/{batch["id"]}/errors', headers=headers)
    assert report.status_code == 200 and "double" in report.content.decode("utf-8-sig")
    row = deepcopy(row)
    row[list(COLUMNS["products"].values()).index("packagings")] = (
        '[{"name":"Boîte","unit":"BOX","factor":"0","is_reference":true}]'
    )
    batch = uploaded(api_client, headers, rows=[row])
    assert batch["report"]["errors"] > 0


def test_update_preserves_ids_images_status_packages_and_codes(api_client, auth_headers, db):
    headers = auth_headers()
    batch = uploaded(api_client, headers)
    assert confirm(api_client, headers, batch).status_code == 200
    product = db.scalar(select(Product))
    product.image_key = "0" * 32 + ".jpg"
    product.is_active = False
    db.commit()
    initial = (
        product.id,
        product.sku,
        product.image_key,
        product.is_active,
        [(p.id, p.factor, [(c.id, c.value) for c in p.barcodes]) for p in product.packagings],
    )
    row = template_rows("products")[0]
    row[1] = "[FICTIF] Nom corrigé"
    batch = uploaded(
        api_client, headers, rows=[row], options={"mode": "UPDATE", "fields": ["name"]}
    )
    result = confirm(api_client, headers, batch)
    assert result.status_code == 200, result.text
    db.refresh(product)
    assert product.name == "[FICTIF] Nom corrigé"
    assert initial == (
        product.id,
        product.sku,
        product.image_key,
        product.is_active,
        [(p.id, p.factor, [(c.id, c.value) for c in p.barcodes]) for p in product.packagings],
    )
    again = uploaded(api_client, headers)
    assert confirm(api_client, headers, again).json()["result"]["skipped"] == 1


def test_expiration_owner_integrity_and_concurrent_changes(api_client, auth_headers, db, accounts):
    admin = auth_headers()
    manager = auth_headers("STOCK_MANAGER")
    batch = uploaded(api_client, admin)
    assert api_client.get(f'/api/v1/imports/{batch["id"]}', headers=manager).status_code == 404
    assert confirm(api_client, manager, batch).status_code == 404
    assert confirm(api_client, admin, batch, integrity="0" * 64).status_code == 409
    record = db.get(ImportBatch, __import__("uuid").UUID(batch["id"]))
    record.expires_at = now() - timedelta(seconds=1)
    db.commit()
    assert confirm(api_client, admin, batch).status_code == 410
    fresh = uploaded(api_client, admin)
    api_client.post("/api/v1/categories", headers=admin, json={"name": "Concurrent fictif"})
    assert confirm(api_client, admin, fresh).status_code == 409
    assert db.scalar(select(func.count()).select_from(Product)) == 0


def test_transaction_rollback_on_mid_import_failure(api_client, auth_headers, db, monkeypatch):
    headers = auth_headers()
    batch = uploaded(api_client, headers, count=2)
    original = service.save_product
    calls = 0

    def failing(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("Failure injected into isolated test")
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "save_product", failing)
    assert confirm(api_client, headers, batch).status_code == 409
    assert db.scalar(select(func.count()).select_from(Product)) == 0
    assert db.scalar(select(func.count()).select_from(Category)) == 0
    record = db.get(ImportBatch, __import__("uuid").UUID(batch["id"]))
    assert (
        record.status == "FAILED" and record.result["created"] == 0 and record.result["errors"] == 1
    )
    assert record.payload == []


@pytest.mark.parametrize("role", ["SALES_AGENT", "CUSTOMER"])
def test_import_export_permissions(api_client, auth_headers, role):
    headers = auth_headers(role)
    for path in (
        "/imports",
        "/imports/templates/products",
        "/exports/products",
        "/exports/customers",
        "/exports/suppliers",
        "/exports-codes",
    ):
        assert api_client.get("/api/v1" + path, headers=headers).status_code == 403


def test_stock_manager_has_no_client_import_export(api_client, auth_headers):
    headers = auth_headers("STOCK_MANAGER")
    assert api_client.get("/api/v1/imports/templates/customers", headers=headers).status_code == 403
    assert api_client.get("/api/v1/exports/customers", headers=headers).status_code == 403


def test_bad_files_formulas_and_compression_limits(api_client, auth_headers, monkeypatch):
    headers = auth_headers()
    for name, raw in [
        ("bad.xls", b"invalid"),
        ("bad.csv", b"\x00"),
        ("bad.xlsx", b"not-a-zip"),
        ("missing.csv", b"Nom\nFictif"),
    ]:
        result = api_client.post(
            "/api/v1/imports/preview",
            headers=headers,
            files={"file": (name, raw)},
            data={"kind": "products"},
        )
        assert result.status_code == 422
    wb = Workbook()
    sheet = wb.active
    sheet.title = "Données"
    sheet.append(["Code", "Nom"])
    sheet.append(["0001", "=1+1"])
    buffer = BytesIO()
    wb.save(buffer)
    result = api_client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("formula.xlsx", buffer.getvalue())},
        data={"kind": "suppliers"},
    )
    assert result.status_code == 422
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "import_max_bytes", 1024)
    result = api_client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("large.csv", b"x" * 1025)},
        data={"kind": "products"},
    )
    assert result.status_code == 413


def test_export_formula_injection_text_ids_and_internal_codes(api_client, auth_headers, db):
    headers = auth_headers()
    batch = uploaded(api_client, headers)
    assert confirm(api_client, headers, batch).status_code == 200
    product = db.scalar(select(Product))
    product.name = "=1+1"
    db.commit()
    csv = api_client.get("/api/v1/exports/products?format=csv", headers=headers)
    assert '"\'=1+1"' in csv.content.decode("utf-8-sig")
    xlsx = api_client.get("/api/v1/exports/products?format=xlsx", headers=headers)
    wb = load_workbook(BytesIO(xlsx.content), data_only=False)
    assert wb["Données"]["B2"].value == "=1+1" and wb["Données"]["B2"].data_type == "s"
    assert wb["Données"]["A2"].number_format == "@"
    assert "SP-" in api_client.get(
        "/api/v1/exports-codes?format=csv", headers=headers
    ).content.decode("utf-8-sig")


def test_import_zeroes_accents_and_semicolon_csv(api_client, auth_headers):
    headers = auth_headers()
    row = template_rows("products")[0]
    row[1] = "[FICTIF] Équerre à zéro"
    row[7] = json.dumps(
        [
            {
                "name": "Boîte",
                "unit": "BOX",
                "factor": "1",
                "is_reference": True,
                "manufacturer_barcodes": [{"value": "000000012345", "format": "CODE128"}],
            }
        ]
    )
    batch = uploaded(api_client, headers, rows=[row], format="xlsx")
    assert confirm(api_client, headers, batch).status_code == 200
    result = api_client.get("/api/v1/barcodes/lookup?value=000000012345", headers=headers)
    assert (
        result.status_code == 200 and result.json()["product"]["name"] == "[FICTIF] Équerre à zéro"
    )


def test_csv_comma_and_supplier_links(api_client, auth_headers, db):
    import csv
    from io import StringIO

    headers = auth_headers()
    supplier = api_client.post(
        "/api/v1/suppliers",
        headers=headers,
        json={"code": "SUP-FICTIF", "name": "Fournisseur fictif"},
    ).json()
    rows = template_rows("products")
    rows[0][8] = json.dumps(
        [
            {
                "supplier_code": "SUP-FICTIF",
                "reference": "0000123",
                "packaging_name": "Boîte",
                "price_packaging_name": "Boîte",
                "last_purchase_price": "10.25",
            }
        ]
    )
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(COLUMNS["products"])
    writer.writerows(rows)
    response = api_client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("comma.csv", output.getvalue().encode("utf-8"))},
        data={"kind": "products", "options": json.dumps({"create_taxonomies": True})},
    )
    assert response.status_code == 201, response.text
    result = confirm(api_client, headers, response.json())
    assert result.status_code == 200, result.text
    product = db.scalar(select(Product))
    links = api_client.get(f"/api/v1/products/{product.id}/suppliers", headers=headers).json()[
        "items"
    ]
    assert links[0]["reference"] == "0000123" and links[0]["last_purchase_price"] == "10.25"
    assert links[0]["supplier_id"] == supplier["id"]


def test_zip_bombs_macros_and_forbidden_update_fields(api_client, auth_headers):
    from zipfile import ZipFile, ZIP_DEFLATED

    headers = auth_headers()
    for filename, content in [
        ("xl/large.xml", b"x" * (33 * 1024 * 1024)),
        ("xl/vbaProject.bin", b"fictitious"),
        ("xl/externalLinks/externalLink1.xml", b"fictitious"),
    ]:
        buffer = BytesIO()
        with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "x")
            archive.writestr("xl/workbook.xml", "x")
            archive.writestr(filename, content)
        result = api_client.post(
            "/api/v1/imports/preview",
            headers=headers,
            files={"file": ("malicious-test.xlsx", buffer.getvalue())},
            data={"kind": "products"},
        )
        assert result.status_code == 422
    raw = write_file(COLUMNS["products"], template_rows("products"), "csv")
    result = api_client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("fictif.csv", raw)},
        data={
            "kind": "products",
            "options": json.dumps({"mode": "UPDATE", "fields": ["is_active"]}),
        },
    )
    assert result.status_code == 422


def test_expired_payload_cleanup_preserves_history(api_client, auth_headers, db):
    from app.modules.partners.demo import cleanup_batches

    headers = auth_headers()
    batch = uploaded(api_client, headers)
    record = db.get(ImportBatch, __import__("uuid").UUID(batch["id"]))
    record.expires_at = now() - timedelta(seconds=1)
    db.commit()
    cleanup_batches(db)
    assert record.payload
    cleanup_batches(db, True)
    assert record.payload == [] and record.status == "EXPIRED" and record.row_count == 1


def process_peak_mib():
    import sys

    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in [
                    "PeakWorkingSetSize",
                    "WorkingSetSize",
                    "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage",
                    "PagefileUsage",
                    "PeakPagefileUsage",
                ]
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.windll.kernel32.GetCurrentProcess
        handle.restype = wintypes.HANDLE
        call = ctypes.windll.psapi.GetProcessMemoryInfo
        call.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if call(handle(), ctypes.byref(counters), ctypes.sizeof(counters)):
            return round(counters.PeakWorkingSetSize / 1024 / 1024, 2)
        return None
    import resource

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)


@pytest.mark.integration
def test_volume_4001_products_isolated(api_client, auth_headers, db):
    headers = auth_headers()
    cpu_started = time.process_time()
    wall = time.perf_counter()
    batch = uploaded(api_client, headers, count=4001)
    result = confirm(api_client, headers, batch)
    assert result.status_code == 200, result.text
    assert result.json()["result"]["created"] == 4001
    assert db.scalar(select(func.count()).select_from(Product)) == 4001
    assert db.scalar(select(func.count()).select_from(ProductPackaging)) == 8002
    pagination = api_client.get(
        "/api/v1/products?page=2&page_size=20&sort=sku", headers=headers
    ).json()
    assert len(pagination["items"]) == 20 and pagination["total"] == 4001
    peak = process_peak_mib()
    metrics = {
        "products": 4001,
        "packagings": 8002,
        "errors": batch["report"]["errors"],
        "analysis_ms": batch["report"]["analysis_ms"],
        "validation_ms": batch["report"]["validation_ms"],
        **result.json()["result"],
        "wall_seconds": round(time.perf_counter() - wall, 3),
        "process_peak_mib": peak,
        "cpu_seconds": round(time.process_time() - cpu_started, 3),
        "conditions": "Windows Python 3.11, TestClient, PostgreSQL Docker localhost, OS peak RSS; transaction rolled back",
    }
    target = Path(__file__).resolve().parents[2] / ".cache/phase1b-volume.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
