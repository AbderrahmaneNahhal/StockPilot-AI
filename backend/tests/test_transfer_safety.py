import json
from sqlalchemy import select
from app.modules.catalog.models import Product, Barcode, Category
from app.modules.transfers.files import COLUMNS, template_rows, write_file
from app.modules.transfers.models import ImportBatch


def stage(client, headers, rows, options):
    result = client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("fictif.csv", write_file(COLUMNS["products"], rows, "csv"))},
        data={"kind": "products", "options": json.dumps(options)},
    )
    assert result.status_code == 201, result.text
    return result.json()


def apply(client, headers, batch):
    return client.post(
        f'/api/v1/imports/{batch["id"]}/confirm',
        headers=headers,
        json={"confirmed": True, "integrity": batch["integrity"]},
    )


def test_unselected_taxonomies_are_never_created_during_update(api_client, auth_headers, db):
    headers = auth_headers()
    rows = template_rows("products")
    batch = stage(api_client, headers, rows, {"create_taxonomies": True})
    assert apply(api_client, headers, batch).status_code == 200
    rows[0][1] = "Nom modifié fictif"
    rows[0][3] = "Catégorie absente non sélectionnée"
    batch = stage(api_client, headers, rows, {"mode": "UPDATE", "fields": ["name"]})
    assert batch["report"]["errors"] == 0 and batch["report"]["pending_taxonomies"] == []
    assert apply(api_client, headers, batch).status_code == 200
    assert (
        db.scalar(select(Category).where(Category.name == "Catégorie absente non sélectionnée"))
        is None
    )


def test_huge_numeric_exponent_is_rejected_before_integer_allocation(api_client, auth_headers):
    headers = auth_headers()
    rows = template_rows("products")
    rows[0][5] = "1e999999999"
    batch = stage(api_client, headers, rows, {"create_taxonomies": True})
    assert batch["report"]["invalid_rows"] == 1 and batch["report"]["errors"] > 0
    assert apply(api_client, headers, batch).status_code == 422


def test_tampered_payload_and_codegen_collision_never_write_partial_data(
    api_client, auth_headers, db, monkeypatch
):
    from app.modules.catalog import service as catalog_service
    from uuid import UUID

    headers = auth_headers()
    rows = template_rows("products")
    batch = stage(api_client, headers, rows, {"create_taxonomies": True})
    record = db.get(ImportBatch, UUID(batch["id"]))
    record.payload = [{"row": 2, "data": {"sku": "TAMPER"}}]
    db.commit()
    assert apply(api_client, headers, batch).status_code == 409
    valid = stage(api_client, headers, rows, {"create_taxonomies": True})
    assert apply(api_client, headers, valid).status_code == 200
    existing = db.scalar(select(Barcode).where(Barcode.kind == "INTERNAL")).value
    rows[0][0] = "NEW-FICTIF"
    next_batch = stage(api_client, headers, rows, {})
    monkeypatch.setattr(catalog_service.secrets, "token_hex", lambda length: existing[3:].lower())
    assert apply(api_client, headers, next_batch).status_code == 409
    assert db.scalar(select(Product).where(Product.sku == "NEW-FICTIF")) is None
    assert "import_barcode_values" not in db.info


def test_history_hides_customer_batches_after_admin_role_change(
    api_client, auth_headers, accounts, db
):
    from app.modules.auth.models import User

    headers = auth_headers()
    raw = write_file(COLUMNS["customers"], template_rows("customers"), "csv")
    batch = api_client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("clients-fictifs.csv", raw)},
        data={"kind": "customers"},
    ).json()
    assert api_client.get("/api/v1/imports", headers=headers).json()["total"] == 1
    db.add(
        User(
            username="other-admin-fictif",
            display_name="Autre admin fictif",
            password_hash=accounts["users"]["ADMIN"].password_hash,
            role="ADMIN",
            is_active=True,
        )
    )
    db.commit()
    assert (
        api_client.patch(
            f'/api/v1/users/{accounts["users"]["ADMIN"].id}',
            headers=headers,
            json={"role": "STOCK_MANAGER"},
        ).status_code
        == 200
    )
    manager = auth_headers("ADMIN")
    assert api_client.get("/api/v1/imports", headers=manager).json()["items"] == []
    assert api_client.get(f'/api/v1/imports/{batch["id"]}', headers=manager).status_code == 403
    assert (
        api_client.get(f'/api/v1/imports/{batch["id"]}/errors', headers=manager).status_code == 403
    )
