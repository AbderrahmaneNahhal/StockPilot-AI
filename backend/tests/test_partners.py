from uuid import uuid4
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.modules.partners.models import Customer, Supplier
from app.modules.auth.models import User


def create_contact(client, headers, kind, code="TEST-001", **values):
    response = client.post(
        "/api/v1/" + kind,
        headers=headers,
        json={"code": code, "name": "[FICTIF] Contact de test", **values},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_contact_lifecycle_duplicates_filters_and_stable_codes(api_client, auth_headers, kind):
    headers = auth_headers()
    item = create_contact(
        api_client,
        headers,
        kind,
        city="Fès",
        phone="0000000000",
        classification="Exemple configurable",
    )
    assert (
        api_client.post(
            "/api/v1/" + kind, headers=headers, json={"code": item["code"], "name": "Autre"}
        ).status_code
        == 409
    )
    assert (
        api_client.get(
            f"/api/v1/{kind}/duplicates?name=Contact&phone=0000000000", headers=headers
        ).json()[0]["id"]
        == item["id"]
    )
    assert (
        api_client.get(f"/api/v1/{kind}?city=Fès&page_size=1", headers=headers).json()["total"] == 1
    )
    fields = {
        key: value
        for key, value in item.items()
        if key not in {"id", "code", "created_at", "updated_at"}
    }
    changed = api_client.put(
        f'/api/v1/{kind}/{item["id"]}',
        headers=headers,
        json={**fields, "name": "[FICTIF] Modifié", "is_active": False},
    )
    assert changed.status_code == 200
    assert api_client.get("/api/v1/" + kind, headers=headers).json()["total"] == 0
    assert api_client.get(f"/api/v1/{kind}?status=archived", headers=headers).json()["total"] == 1
    assert (
        api_client.put(f'/api/v1/{kind}/{item["id"]}', headers=headers, json=fields).status_code
        == 409
    )
    fields["version"] = changed.json()["version"]
    assert api_client.put(f'/api/v1/{kind}/{item["id"]}', headers=headers, json=fields).json()[
        "is_active"
    ]
    assert (
        api_client.put(
            f'/api/v1/{kind}/{item["id"]}', headers=headers, json={**fields, "code": "OTHER"}
        ).status_code
        == 422
    )


def test_customer_account_cardinality_role_and_no_automatic_account(
    api_client, auth_headers, accounts, db
):
    headers = auth_headers()
    customer = accounts["users"]["CUSTOMER"]
    item = create_contact(
        api_client,
        headers,
        "customers",
        user_id=str(customer.id),
        credit_limit="1500.25",
        payment_days=30,
    )
    assert db.scalar(select(User).where(User.username == "customer")).id == customer.id
    assert (
        create_contact(api_client, headers, "customers", "SECOND", phone="0000000000")["user_id"]
        is None
    )
    assert (
        api_client.post(
            "/api/v1/customers",
            headers=headers,
            json={"code": "THIRD", "name": "Fictif", "user_id": str(customer.id)},
        ).status_code
        == 409
    )
    assert (
        api_client.post(
            "/api/v1/customers",
            headers=headers,
            json={
                "code": "FOURTH",
                "name": "Fictif",
                "user_id": str(accounts["users"]["ADMIN"].id),
            },
        ).status_code
        == 422
    )
    assert (
        api_client.patch(
            f"/api/v1/users/{customer.id}", headers=headers, json={"role": "SALES_AGENT"}
        ).status_code
        == 409
    )
    assert (
        api_client.get(
            f'/api/v1/customers/{item["id"]}', headers=auth_headers("CUSTOMER")
        ).status_code
        == 403
    )


@pytest.mark.parametrize("role", ["STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"])
def test_contact_permissions_and_sales_projection(api_client, auth_headers, role):
    admin = auth_headers()
    item = create_contact(
        api_client,
        admin,
        "customers",
        internal_notes="Interne fictif confidentiel",
        tax_identifier="FISCAL-FICTIF",
        credit_limit="100",
        commercial_notes="Accord fictif",
    )
    headers = auth_headers(role)
    response = api_client.get("/api/v1/customers", headers=headers)
    assert response.status_code == (200 if role == "SALES_AGENT" else 403)
    if role == "SALES_AGENT":
        assert (
            not {
                "internal_notes",
                "commercial_notes",
                "credit_limit",
                "tax_identifier",
                "ice",
                "user_id",
            }
            & response.json()["items"][0].keys()
        )
        detail = api_client.get(f'/api/v1/customers/{item["id"]}', headers=headers)
        assert "Interne fictif" not in detail.text
        assert api_client.get("/api/v1/customers?status=all", headers=headers).status_code == 403
    assert (
        api_client.post(
            "/api/v1/customers", headers=headers, json={"code": "BLOCKED", "name": "Fictif"}
        ).status_code
        == 403
    )
    assert api_client.get("/api/v1/suppliers", headers=headers).status_code == (
        200 if role == "STOCK_MANAGER" else 403
    )


def test_product_supplier_integrity_multi_supplier_and_reference_preserved(
    api_client, auth_headers, product_payload
):
    headers = auth_headers()
    product = api_client.post(
        "/api/v1/products",
        headers=headers,
        json={**product_payload, "supplier_reference": "ANCIENNE-0001"},
    ).json()
    first = create_contact(api_client, headers, "suppliers", "SUP-01")
    second = create_contact(api_client, headers, "suppliers", "SUP-02")
    package = product["packagings"][0]["id"]
    url = f'/api/v1/products/{product["id"]}/suppliers'
    values = {
        "supplier_id": first["id"],
        "reference": "000123",
        "packaging_id": package,
        "last_purchase_price": "12.25",
        "price_packaging_id": package,
        "minimum_order_quantity": "2",
        "is_preferred": True,
    }
    association = api_client.post(url, headers=headers, json=values)
    assert association.status_code == 201, association.text
    assert association.json()["last_purchase_price"] == "12.25"
    assert api_client.post(url, headers=headers, json=values).status_code == 409
    assert (
        api_client.post(
            url,
            headers=headers,
            json={
                **values,
                "supplier_id": second["id"],
                "reference": "OTHER",
                "is_preferred": False,
            },
        ).status_code
        == 201
    )
    assert api_client.get(url, headers=headers).json()["total"] == 2
    assert (
        api_client.get(f'/api/v1/suppliers/{first["id"]}/products', headers=headers).json()[
            "items"
        ][0]["id"]
        == product["id"]
    )
    assert (
        api_client.post(
            url, headers=headers, json={**values, "reference": "BAD", "packaging_id": str(uuid4())}
        ).status_code
        == 422
    )
    assert (
        api_client.post(
            url, headers=headers, json={**values, "reference": "BAD", "price_packaging_id": None}
        ).status_code
        == 422
    )
    data = association.json()
    update = {key: data[key] for key in values} | {"is_active": False, "version": data["version"]}
    assert api_client.put(url + "/" + data["id"], headers=headers, json=update).status_code == 200
    assert (
        api_client.get(f'/api/v1/products/{product["id"]}', headers=headers).json()[
            "supplier_reference"
        ]
        == "ANCIENNE-0001"
    )
    assert api_client.get(url, headers=auth_headers("SALES_AGENT")).status_code == 403


def test_reference_price_requires_packaging_from_same_product(
    api_client, auth_headers, product_payload
):
    headers = auth_headers()
    one = api_client.post("/api/v1/products", headers=headers, json=product_payload).json()
    two = api_client.post(
        "/api/v1/products", headers=headers, json={**product_payload, "sku": "SECOND"}
    ).json()
    supplier = create_contact(api_client, headers, "suppliers")
    result = api_client.post(
        f'/api/v1/products/{one["id"]}/suppliers',
        headers=headers,
        json={
            "supplier_id": supplier["id"],
            "last_purchase_price": "1.00",
            "price_packaging_id": two["packagings"][0]["id"],
        },
    )
    assert result.status_code == 422


def test_partner_demo_is_fictitious_idempotent_and_preserves_existing(db, monkeypatch):
    from app.core.config import get_settings
    from app.modules.partners.demo import seed_partners
    from app.modules.partners.models import Customer, Supplier
    from sqlalchemy import func

    monkeypatch.setattr(get_settings(), "app_env", "test")
    seed_partners(db)
    seed_partners(db)
    assert db.scalar(select(func.count()).select_from(Customer)) == 15
    assert db.scalar(select(func.count()).select_from(Supplier)) == 8
    assert all(
        item.name.startswith("[FICTIF]") and item.phone == ""
        for item in db.scalars(select(Customer))
    )
