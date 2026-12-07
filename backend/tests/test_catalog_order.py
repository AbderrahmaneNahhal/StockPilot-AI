import csv
import io
import json
from pathlib import Path
from uuid import UUID

from openpyxl import load_workbook
import pytest
from sqlalchemy import text


FIXTURE = json.loads((Path(__file__).parent / "fixtures/catalog_phase22.json").read_text(encoding="utf-8"))
NAME_GROUPS = (
    ("REC-02", "REC_02", "REC-02A"),
    ("REC-02B",), ("REC-02C",), ("REC-A4",), ("REC_A5",),
    ("REC-10",), ("REC-01",), ("REC-DL2",), ("REC-DL",), ("REC-MIX",), ("REC-AR",),
)


def csv_column(response, column):
    assert response.status_code == 200
    rows = csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";")
    return [row[column] for row in rows]


def pages(client, path, headers, key, size, length, **filters):
    rows = []
    for page in range(1, (length + size - 1) // size + 2):
        response = client.get(path, headers=headers, params={"page": page, "page_size": size, **filters})
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["total"] == length
        rows.extend(row[key] for row in body["items"])
    assert len(rows) == len(set(rows)) == length
    return rows


def test_product_order_filtered_search_and_exports(api_client, auth_headers, product_payload, taxonomies, db):
    client = api_client
    auth = auth_headers()
    path = "/api/v1/products"
    ids = {}
    for sample in FIXTURE:
        response = client.post(path, headers=auth, json=product_payload | sample)
        assert response.status_code == 201, response.text
        ids[sample["sku"]] = UUID(response.json()["id"])
        if sample["sku"] == "REC-AR":
            barcode = response.json()["packagings"][0]["barcodes"][0]["value"]

    archived = client.post(
        path, headers=auth,
        json=product_payload | {"sku": "REC-ARCHIVE", "name": "Cahier archivé", "is_active": False},
    )
    assert archived.status_code == 201
    category, brand = taxonomies
    filters = {"category_id": str(category.id), "brand_id": str(brand.id), "status": "active"}
    by_name = [sku for group in NAME_GROUPS for sku in sorted(group, key=ids.__getitem__)]
    by_sku = sorted(ids)
    for sort, expected in (
        ("name", by_name), ("name_desc", by_name[::-1]),
        ("sku", by_sku), ("sku_desc", by_sku[::-1]),
    ):
        assert pages(client, path, auth, "sku", 3, len(ids), sort=sort, **filters) == expected
        assert pages(client, path, auth, "sku", 4, len(ids), sort=sort, **filters) == expected
        exported = client.get(
            "/api/v1/exports/products", headers=auth, params={"format": "csv", "sort": sort, **filters},
        )
        assert csv_column(exported, "SKU") == expected

    xlsx = client.get("/api/v1/exports/products", headers=auth, params={"sort": "name_desc", **filters})
    assert xlsx.status_code == 200
    with io.BytesIO(xlsx.content) as data:
        workbook = load_workbook(data, read_only=True)
        try:
            assert [row[0] for row in list(workbook["Données"].values)[1:]] == by_name[::-1]
        finally:
            workbook.close()
    codes = client.get(
        "/api/v1/exports-codes", headers=auth, params={"format": "csv", "sort": "name", **filters},
    )
    assert list(dict.fromkeys(csv_column(codes, "SKU"))) == by_name
    for term, expected in (
        ("ÉQUERRE", {"REC-10", "REC-01"}), ("quadrille", {"REC-02B", "REC-02C"}),
        ("دفتر", {"REC-AR", "REC-MIX"}), ("stilo", {"REC-DL", "REC-DL2"}),
        ("rec_02", {"REC_02"}), ("50%", {"REC-A4"}), (barcode, {"REC-AR"}),
    ):
        assert set(pages(client, path, auth, "sku", 2, len(expected), q=term, **filters)) == expected
    scan = client.get("/api/v1/barcodes/lookup", headers=auth, params={"value": barcode})
    assert scan.status_code == 200 and scan.json()["product"]["sku"] == "REC-AR"
    assert client.post(path, headers=auth, json=product_payload | FIXTURE[0]).status_code == 409
    assert client.get(path, headers=auth, params=filters | {"brand_id": str(UUID(int=0))}).json()["total"] == 0
    assert db.scalar(text("SELECT similarity('cahier', 'caiher') > similarity('dossier', 'caiher')"))


@pytest.mark.parametrize("kind", ["categories", "brands"])
def test_taxonomy_tri_and_normalized_uniqueness(api_client, auth_headers, kind):
    auth = auth_headers()
    path = f"/api/v1/{kind}"
    expected = ["Cahier", "Équerre", "stilo zreq", "دفتر"]
    for name in reversed(expected):
        assert api_client.post(path, headers=auth, json={"name": name}).status_code == 201
    assert api_client.post(path, headers=auth, json={"name": "equerre"}).status_code == 409
    assert pages(api_client, path, auth, "name", 2, len(expected)) == expected
    assert pages(api_client, path, auth, "name", 3, len(expected), sort="name_desc") == expected[::-1]


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_contacts_name_order_and_filtered_exports(api_client, auth_headers, kind):
    auth = auth_headers()
    path = f"/api/v1/{kind}"
    for index, name in enumerate(("دفتر", "Équerre", "Cahier", "stilo zreq"), 1):
        payload = {"name": name, "code": f"R_{index}", "city": "CITÉ" if index < 4 else "Cite"}
        assert api_client.post(path, headers=auth, json=payload).status_code == 201
    assert api_client.post(path, headers=auth, json=payload | {"name": "Autre"}).status_code == 409
    expected = ["R_3", "R_2", "R_4", "R_1"]
    assert pages(api_client, path, auth, "code", 2, 4) == expected
    assert pages(api_client, path, auth, "code", 2, 3, sort="name_desc", city="cité") == ["R_1", "R_2", "R_3"]
    exported = api_client.get(
        f"/api/v1/exports/{kind}", headers=auth, params={"format": "csv", "sort": "name_desc", "city": "cité"},
    )
    assert csv_column(exported, "Code") == ["R_1", "R_2", "R_3"]
