from copy import deepcopy
from decimal import Decimal
from io import BytesIO
import base64
import json
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image
import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
import zxingcpp

from app.core.config import get_settings
from app.core.models import AuditEvent
from app.modules.catalog.labels import barcode_png, paginate_a4
from app.modules.catalog.models import Barcode, Product, ProductPackaging

SKU_CASES = json.loads(
    (
        Path(__file__).resolve().parents[2] / "frontend/src/features/catalog/sku-cases.json"
    ).read_text(encoding="utf-8")
)


@pytest.mark.parametrize("case", SKU_CASES, ids=[case["input"] for case in SKU_CASES])
def test_sku_contract_over_http(api_client, auth_headers, product_payload, case):
    response = api_client.post(
        "/api/v1/products", headers=auth_headers(), json={**product_payload, "sku": case["input"]}
    )
    assert response.status_code == (201 if case["valid"] else 422)
    if case["valid"]:
        assert response.json()["sku"] == case["canonical"]


def test_sku_length_and_normalized_uniqueness(api_client, auth_headers, product_payload):
    headers = auth_headers()
    payload = {**product_payload, "sku": "sty-bic-001"}
    assert api_client.post("/api/v1/products", headers=headers, json=payload).status_code == 201
    payload["sku"] = "STY-BIC-001"
    assert api_client.post("/api/v1/products", headers=headers, json=payload).status_code == 409
    payload["sku"] = "A" * 64
    assert api_client.post("/api/v1/products", headers=headers, json=payload).status_code == 201
    payload["sku"] += "A"
    assert api_client.post("/api/v1/products", headers=headers, json=payload).status_code == 422


def create_product(client, headers, payload):
    response = client.post("/api/v1/products", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def to_update(product):
    return {
        key: product[key]
        for key in (
            "name",
            "description",
            "category_id",
            "brand_id",
            "supplier_reference",
            "characteristics",
            "pieces_per_box",
            "is_active",
            "packagings",
        )
    } | {
        "packagings": [
            {key: value for key, value in packaging.items() if key not in {"version", "barcodes"}}
            for packaging in product["packagings"]
        ]
    }


def test_sales_agent_cannot_mutate_products_or_manage_users(
    api_client, auth_headers, product_payload, accounts
):
    admin = auth_headers()
    product = create_product(api_client, admin, product_payload)
    sales = auth_headers("SALES_AGENT")
    user_id = str(accounts["users"]["ADMIN"].id)
    sales_id = str(accounts["users"]["SALES_AGENT"].id)
    requests = [
        ("POST", "/api/v1/products", {**product_payload, "sku": "FORBIDDEN-001"}),
        ("PUT", f'/api/v1/products/{product["id"]}', {**to_update(product), "name": "Interdit"}),
        ("POST", f'/api/v1/products/{product["id"]}/archive', None),
        ("GET", "/api/v1/users", None),
        (
            "POST",
            "/api/v1/users",
            {
                "username": "forbidden",
                "display_name": "Fictif",
                "password": "Fictif-inutilisable-uniquement-test",
                "role": "ADMIN",
            },
        ),
        ("GET", f"/api/v1/users/{user_id}", None),
        ("PATCH", f"/api/v1/users/{user_id}", {"is_active": False}),
        ("PATCH", f"/api/v1/users/{sales_id}", {"role": "ADMIN"}),
    ]
    for method, path, body in requests:
        assert api_client.request(method, path, headers=sales, json=body).status_code == 403
    unchanged = api_client.get(f'/api/v1/products/{product["id"]}', headers=admin).json()
    assert unchanged["name"] == product["name"] and unchanged["is_active"]
    assert api_client.get("/api/v1/products", headers=admin).json()["total"] == 1
    assert api_client.get("/api/v1/users", headers=admin).json()["total"] == 4


def test_create_modify_archive_and_sku_uniqueness(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product = create_product(api_client, headers, product_payload)
    assert product["sku"] == product_payload["sku"]
    assert len(product["packagings"]) == 2
    assert all(item["barcodes"][0]["value"].startswith("SP-") for item in product["packagings"])
    assert (
        api_client.post("/api/v1/products", json=product_payload, headers=headers).status_code
        == 409
    )
    payload = to_update(product)
    payload["name"] = "Stylo modifié fictif"
    payload["packagings"][1]["factor"] = "25"
    response = api_client.put(f'/api/v1/products/{product["id"]}', json=payload, headers=headers)
    assert response.status_code == 200
    assert response.json()["packagings"][1]["version"] == 2
    assert (
        api_client.post(f'/api/v1/products/{product["id"]}/archive', headers=headers).json()[
            "is_active"
        ]
        is False
    )
    assert api_client.get("/api/v1/products", headers=headers).json()["total"] == 0
    assert api_client.get("/api/v1/products?status=archived", headers=headers).json()["total"] == 1


def test_conversion_snapshots_and_mixed_packaging(api_client, auth_headers, product_payload, db):
    headers = auth_headers()
    product = create_product(api_client, headers, product_payload)
    box, carton = product["packagings"]
    url = f'/api/v1/products/{product["id"]}/convert'
    result = api_client.post(
        url, headers=headers, json={"lines": [{"packaging_id": carton["id"], "quantity": 3}]}
    ).json()
    assert Decimal(result["quantity"]) == 60
    mixed = api_client.post(
        url,
        headers=headers,
        json={
            "lines": [
                {"packaging_id": carton["id"], "quantity": 2},
                {"packaging_id": box["id"], "quantity": 5},
            ]
        },
    ).json()
    assert Decimal(mixed["quantity"]) == 45
    assert mixed["lines"][0]["version"] == 1
    payload = to_update(product)
    payload["packagings"][1]["factor"] = "30"
    assert (
        api_client.put(
            f'/api/v1/products/{product["id"]}', headers=headers, json=payload
        ).status_code
        == 200
    )
    assert Decimal(mixed["lines"][0]["factor"]) == 20
    event = db.scalar(
        select(AuditEvent).where(
            AuditEvent.entity_type == "packaging", AuditEvent.action == "update"
        )
    )
    assert Decimal(event.changes["before"]["factor"]) == 20
    assert Decimal(event.changes["after"]["factor"]) == 30


@pytest.mark.parametrize(
    "mutate", ["zero", "negative", "double_reference", "no_reference", "piece", "duplicate_name"]
)
def test_invalid_packaging_is_rejected(api_client, auth_headers, product_payload, mutate):
    payload = deepcopy(product_payload)
    if mutate == "zero":
        payload["packagings"][1]["factor"] = "0"
    elif mutate == "negative":
        payload["packagings"][1]["factor"] = "-2"
    elif mutate == "double_reference":
        payload["packagings"][1].update(is_reference=True, factor="1")
    elif mutate == "no_reference":
        payload["packagings"][0]["is_reference"] = False
    elif mutate == "piece":
        payload["packagings"][0]["unit"] = "PIECE"
    else:
        payload["packagings"][1]["name"] = "boîte"
    assert (
        api_client.post("/api/v1/products", headers=auth_headers(), json=payload).status_code == 422
    )


def test_non_saleable_foreign_and_fractional_quantity(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product_payload["packagings"][1]["is_saleable"] = False
    product = create_product(api_client, headers, product_payload)
    for package_id, quantity in [
        (product["packagings"][1]["id"], 2),
        (str(uuid4()), 1),
        (product["packagings"][0]["id"], 0),
        (product["packagings"][0]["id"], 1.5),
    ]:
        response = api_client.post(
            f'/api/v1/products/{product["id"]}/convert',
            headers=headers,
            json={"lines": [{"packaging_id": package_id, "quantity": quantity}]},
        )
        assert response.status_code in {404, 422}


def test_reference_required_by_postgresql(db, taxonomies):
    product = Product(
        id=uuid4(),
        sku="NO-REF",
        name="Test sans référence",
        name_key="test sans reference",
        category_id=taxonomies[0].id,
    )
    db.add(product)
    db.flush()
    with pytest.raises(IntegrityError):
        db.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    db.rollback()


def test_barcode_leading_zeros_duplicates_and_exact_lookup(
    api_client, auth_headers, product_payload
):
    headers = auth_headers()
    product_payload["packagings"][0]["manufacturer_barcodes"] = [
        {"value": "000012345678", "format": "CODE128"}
    ]
    product = create_product(api_client, headers, product_payload)
    packaging = product["packagings"][0]
    assert packaging["barcodes"][0]["value"] == "000012345678"
    url = f'/api/v1/products/{product["id"]}/packagings/{packaging["id"]}/barcodes'
    assert api_client.post(url, headers=headers, json={"value": "000012345678"}).status_code == 409
    internal = api_client.post(url + "/internal", headers=headers)
    assert internal.status_code == 201
    assert api_client.post(url + "/internal", headers=headers).json()["id"] == internal.json()["id"]
    lookup = api_client.get("/api/v1/barcodes/lookup?value=000012345678", headers=headers)
    assert lookup.status_code == 200
    assert lookup.json()["packaging_id"] == packaging["id"]
    assert lookup.json()["product"]["id"] == product["id"]
    assert (
        api_client.get("/api/v1/barcodes/lookup?value=ABSENT", headers=headers).status_code == 404
    )
    assert api_client.post(url, headers=headers, json={"value": "SP-FAKE"}).status_code == 422


def test_ean_checksum_validation(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product_payload["packagings"][0]["manufacturer_barcodes"] = [
        {"value": "4006381333932", "format": "EAN13"}
    ]
    assert (
        api_client.post("/api/v1/products", headers=headers, json=product_payload).status_code
        == 422
    )
    product_payload["packagings"][0]["manufacturer_barcodes"][0]["value"] = "4006381333931"
    assert (
        api_client.post("/api/v1/products", headers=headers, json=product_payload).status_code
        == 201
    )


def test_no_global_stock_price_or_mutable_sku(api_client, auth_headers, product_payload):
    headers = auth_headers()
    for field in ("quantity", "price"):
        assert (
            api_client.post(
                "/api/v1/products", headers=headers, json={**product_payload, field: 10}
            ).status_code
            == 422
        )
    product = create_product(api_client, headers, product_payload)
    assert (
        api_client.put(
            f'/api/v1/products/{product["id"]}',
            headers=headers,
            json={**to_update(product), "sku": "CHANGED"},
        ).status_code
        == 422
    )


def test_actual_label_and_machine_decode(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product = create_product(api_client, headers, product_payload)
    code = product["packagings"][0]["barcodes"][0]
    html = api_client.post("/api/v1/labels", headers=headers, json={"barcode_ids": [code["id"]]})
    assert html.status_code == 200 and "image/png;base64," in html.text
    assert product["sku"] in html.text and code["value"] in html.text and "non GS1" in html.text
    decoded = zxingcpp.read_barcode(Image.open(BytesIO(barcode_png(code["value"]))))
    assert decoded is not None and decoded.text == code["value"]
    assert (
        api_client.post(
            "/api/v1/labels", headers=headers, json={"barcode_ids": [code["id"]] * 10, "copies": 20}
        ).status_code
        == 422
    )


@pytest.mark.parametrize(
    "layout,page_count", [("A4", 2), ("THERMAL_80X45", 12), ("THERMAL_100X50", 12)]
)
def test_print_layouts_keep_barcode_scale_and_quiet_zones(
    api_client, auth_headers, product_payload, layout, page_count
):
    headers = auth_headers()
    product = create_product(api_client, headers, product_payload)
    code = product["packagings"][0]["barcodes"][0]
    response = api_client.post(
        "/api/v1/labels",
        headers=headers,
        json={
            "barcode_ids": [code["id"]],
            "copies": 12,
            "layout": layout,
        },
    )
    assert response.status_code == 200
    assert response.text.count('<section class="sheet">') == page_count
    assert response.text.count('<article class="label ') == 12
    assert (
        "size:A4 portrait;margin:10mm" in response.text
        if layout == "A4"
        else (
            f'size:{"80mm 45mm" if layout == "THERMAL_80X45" else "100mm 50mm"};margin:0'
            in response.text
        )
    )
    width, encoded = re.search(
        r'<img style="width:([0-9.]+)mm" src="data:image/png;base64,([^"]+)"', response.text
    ).groups()
    image = Image.open(BytesIO(base64.b64decode(encoded)))
    assert abs(float(width) - image.width / 300 * 25.4) < 0.001
    decoded = zxingcpp.read_barcode(image)
    assert decoded is not None and decoded.text == code["value"]
    row = [image.convert("RGB").getpixel((x, image.height // 2)) for x in range(image.width)]
    assert all(min(pixel) > 240 for pixel in row[:30] + row[-30:])


def test_long_barcodes_require_a_wider_print_support(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product_payload["packagings"][0]["manufacturer_barcodes"] = [{"value": "W" * 48}]
    product = create_product(api_client, headers, product_payload)
    code = product["packagings"][0]["barcodes"][0]
    for layout in ("THERMAL_80X45", "THERMAL_100X50"):
        result = api_client.post(
            "/api/v1/labels", headers=headers, json={"barcode_ids": [code["id"]], "layout": layout}
        )
        assert result.status_code == 422 and "trop large" in result.json()["detail"]
    result = api_client.post("/api/v1/labels", headers=headers, json={"barcode_ids": [code["id"]]})
    assert result.status_code == 200 and 'class="label wide"' in result.text


def test_a4_mixed_widths_and_full_pages_do_not_overflow():
    assert [len(page) for page in paginate_a4([("small", False)] * 11)] == [10, 1]
    assert [len(page) for page in paginate_a4([("wide", True)] * 6)] == [5, 1]
    pages = paginate_a4([("small", False), ("wide", True)] + [("small", False)] * 7)
    assert [len(page) for page in pages] == [8, 1]


@pytest.mark.parametrize("kind", ["categories", "brands"])
def test_taxonomy_management_normalized_uniqueness_and_archive(api_client, auth_headers, kind):
    headers = auth_headers()
    response = api_client.post(f"/api/v1/{kind}", headers=headers, json={"name": "Écriture test"})
    assert response.status_code == 201
    assert (
        api_client.post(
            f"/api/v1/{kind}", headers=headers, json={"name": " ECRITURE  TEST "}
        ).status_code
        == 409
    )
    item_id = response.json()["id"]
    assert (
        api_client.put(
            f"/api/v1/{kind}/{item_id}",
            headers=headers,
            json={"name": "Écriture test", "is_active": False},
        ).status_code
        == 200
    )
    assert (
        api_client.get(f"/api/v1/{kind}?q=ecriture&status=archived", headers=headers).json()[
            "total"
        ]
        == 1
    )


def test_image_upload_replacement_type_limit_and_access(api_client, auth_headers, product_payload):
    headers = auth_headers()
    product = create_product(api_client, headers, product_payload)
    url = f'/api/v1/products/{product["id"]}/image'
    buffer = BytesIO()
    Image.new("RGB", (30, 30), "blue").save(buffer, format="PNG")
    image = buffer.getvalue()
    assert (
        api_client.post(
            url, headers=headers, files={"file": ("../../unsafe.png", image, "text/plain")}
        ).status_code
        == 200
    )
    root = get_settings().media_root
    old_file = next(root.glob("*.jpg"))
    assert api_client.get(url, headers=headers).headers["content-type"] == "image/jpeg"
    assert api_client.get(url).status_code == 401
    assert api_client.get(url, headers=auth_headers("CUSTOMER")).status_code == 403
    assert (
        api_client.post(
            url, headers=headers, files={"file": ("new.png", image, "image/png")}
        ).status_code
        == 200
    )
    assert not old_file.exists() and len(list(root.glob("*.jpg"))) == 1
    assert (
        api_client.post(
            url,
            headers=headers,
            files={"file": ("fake.png", b"<script>invalid</script>", "image/png")},
        ).status_code
        == 415
    )
    assert (
        api_client.post(
            url,
            headers=headers,
            files={"file": ("big.png", b"x" * (5 * 1024 * 1024 + 1), "image/png")},
        ).status_code
        == 413
    )
    assert (
        api_client.post(
            url,
            headers=headers,
            files={"file": ("too-big.png", b"x" * (6 * 1024 * 1024 + 1), "image/png")},
        ).status_code
        == 413
    )


def test_archive_visibility_for_sales(api_client, auth_headers, product_payload):
    admin = auth_headers()
    product = create_product(api_client, admin, product_payload)
    assert (
        api_client.post(f'/api/v1/products/{product["id"]}/archive', headers=admin).status_code
        == 200
    )
    sales = auth_headers("SALES_AGENT")
    assert api_client.get(f'/api/v1/products/{product["id"]}', headers=sales).status_code == 404
    assert api_client.get("/api/v1/products?status=all", headers=sales).status_code == 403


def test_large_catalog_search_pagination_filter_sort(api_client, auth_headers, taxonomies, db):
    category, brand = taxonomies
    products = [
        {
            "id": uuid4(),
            "sku": f"PERF-{index:05d}",
            "name": f"Référence synthétique {index:05d}",
            "name_key": f"reference synthetique {index:05d}",
            "category_id": category.id,
            "brand_id": brand.id,
            "is_demo": True,
        }
        for index in range(4000)
    ]
    db.execute(insert(Product), products)
    db.execute(
        insert(ProductPackaging),
        [
            {
                "id": uuid4(),
                "product_id": product["id"],
                "name": "Boîte",
                "name_key": "boite",
                "unit": "BOX",
                "factor": Decimal(1),
                "is_reference": True,
            }
            for product in products
        ],
    )
    db.commit()
    headers = auth_headers()
    first = api_client.get("/api/v1/products?page=1&page_size=25&sort=sku", headers=headers)
    assert first.status_code == 200
    assert first.json()["total"] == 4000 and len(first.json()["items"]) == 25
    second = api_client.get("/api/v1/products?page=2&page_size=25&sort=sku", headers=headers).json()
    assert set(item["id"] for item in first.json()["items"]).isdisjoint(
        item["id"] for item in second["items"]
    )
    search = api_client.get(
        f"/api/v1/products?q=synthetique%2000123&category_id={category.id}&brand_id={brand.id}",
        headers=headers,
    ).json()
    assert search["total"] == 1 and search["items"][0]["sku"] == "PERF-00123"
    assert api_client.get("/api/v1/products?page_size=4000", headers=headers).status_code == 422
    assert api_client.get("/api/v1/products?q=%25", headers=headers).json()["total"] == 0
    assert db.scalar(select(func.count()).select_from(Product)) == 4000
