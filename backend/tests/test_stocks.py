from decimal import Decimal
from uuid import uuid4
from datetime import timedelta
import pytest
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from app.modules.stocks.models import StockBalance, StockMovement, StockOperation, StockReservation
from app.modules.stocks.service import reconcile
from app.modules.auth.security import now
from app.modules.transfers.files import write_file, COLUMNS


@pytest.fixture
def stock(api_client, auth_headers, product_payload):
    headers = auth_headers()
    p = api_client.post("/api/v1/products", headers=headers, json=product_payload).json()
    places = []
    for code, kind in [("DEP-1", "WAREHOUSE"), ("DEP-2", "WAREHOUSE"), ("CAM-1", "VEHICLE")]:
        response = api_client.post(
            "/api/v1/stock/locations",
            headers=headers,
            json={"code": code, "name": "[FICTIF] " + code, "type": kind},
        )
        assert response.status_code == 201, response.text
        places.append(response.json())

    def payload(
        type="INITIAL_STOCK",
        quantity="100",
        source=None,
        destination=None,
        state="SALEABLE",
        pack=0,
    ):
        package = p["packagings"][pack]
        return {
            "idempotency_key": str(uuid4()),
            "type": type,
            "source_id": source,
            "destination_id": destination,
            "reason": "Vérification fictive",
            "confirmed": True,
            "lines": [
                {
                    "product_id": p["id"],
                    "packaging_id": package["id"],
                    "quantity": quantity,
                    "factor": package["factor"],
                    "packaging_version": package["version"],
                    "state": state,
                }
            ],
        }

    def call(data, code=201, path="/api/v1/stock/operations"):
        response = api_client.post(path, headers=headers, json=data)
        assert response.status_code == code, response.text
        return response.json()

    return headers, p, places, payload, call


def test_stock_transfer_reservation_damage_reconcile(api_client, stock, db):
    h, p, places, payload, call = stock
    a, b, truck = [l["id"] for l in places]
    initial = payload(destination=a)
    call(initial)
    call(initial)
    assert db.scalar(select(func.count()).select_from(StockOperation)) == 1
    call(payload(type="TRANSFER", quantity="50", source=a, destination=truck))
    line = payload()["lines"][0]
    line.pop("state")
    call(
        {
            "idempotency_key": str(uuid4()),
            "location_id": truck,
            **line,
            "quantity": "20",
            "reason": "Commande fictive",
        },
        path="/api/v1/stock/reservations",
    )
    row = api_client.get("/api/v1/stock/balances", headers=h, params={"location_id": truck}).json()[
        "items"
    ][0]
    assert Decimal(row["available"]) == 30
    assert reconcile(db)["consistent"]


def test_conversion_preview_and_atomic_insufficient(api_client, stock, db):
    h, p, places, payload, call = stock
    a, b, _ = [l["id"] for l in places]
    data = payload(destination=a, quantity="5", pack=1)
    call(data, 200, "/api/v1/stock/operations/preview")
    assert db.scalar(select(func.count()).select_from(StockMovement)) == 0
    call(data)
    row = api_client.get("/api/v1/stock/balances", headers=h, params={"location_id": a}).json()[
        "items"
    ][0]
    assert Decimal(row["physical"]) == 100
    call(payload(type="TRANSFER", quantity="101", source=a, destination=b), 409)
    db.expire_all()
    assert reconcile(db)["consistent"]
    assert (
        db.get(
            StockBalance, (__import__("uuid").UUID(p["id"]), __import__("uuid").UUID(a))
        ).saleable
        == 100
    )


def test_reservations_states_expiry_reversal(api_client, stock, db):
    h, p, places, payload, call = stock
    a, b, _ = [l["id"] for l in places]
    call(payload(destination=a))
    line = payload()["lines"][0]
    line.pop("state")
    reservation = {
        "idempotency_key": str(uuid4()),
        "location_id": a,
        **line,
        "quantity": "20",
        "reason": "Commande fictive",
        "expires_at": (now() + timedelta(hours=1)).isoformat(),
    }
    r = call(reservation, path="/api/v1/stock/reservations")
    call(reservation, path="/api/v1/stock/reservations")
    call(payload(type="STOCK_OUT", quantity="81", source=a), 409)
    damaged = call(payload(type="DAMAGE", quantity="5", source=a))
    row = api_client.get("/api/v1/stock/balances", headers=h, params={"location_id": a}).json()[
        "items"
    ][0]
    assert [
        Decimal(row[k]) for k in ("physical", "saleable", "reserved", "available", "damaged")
    ] == [100, 95, 20, 75, 5]
    release = {
        "idempotency_key": str(uuid4()),
        "quantity": "10",
        "reason": "Annulation partielle fictive",
    }
    call(release, 200, f"/api/v1/stock/reservations/{r['id']}/release")
    call(release, 200, f"/api/v1/stock/reservations/{r['id']}/release")
    call(payload(type="TRANSFER", quantity="5", source=a, destination=b, state="DAMAGED"))
    call(
        {"idempotency_key": str(uuid4()), "reason": "Correction fictive", "confirmed": True},
        409,
        f"/api/v1/stock/operations/{damaged['id']}/reverse",
    )
    assert reconcile(db)["consistent"]


def test_inventory_zero_unset_stale_and_validation(api_client, stock, db):
    h, p, places, payload, call = stock
    a = places[0]["id"]
    call(payload(destination=a))
    inv = call(
        {"location_id": a, "product_ids": [p["id"]], "reason": "Comptage fictif"},
        path="/api/v1/stock/inventories",
    )
    root = f"/api/v1/stock/inventories/{inv['id']}"
    call(None, 200, root + "/open")
    call(None, 409, root + "/submit")
    count = api_client.put(
        root + "/lines/" + p["id"],
        headers=h,
        json={
            "saleable": "96",
            "damaged": "0",
            "quarantine": "0",
            "reason": "Quatre boîtes manquantes fictives",
        },
    )
    assert count.status_code == 200, count.text
    call(None, 200, root + "/submit")
    result = call(None, 200, root + "/validate")
    assert result["status"] == "VALIDATED"
    call(None, 409, root + "/validate")
    assert reconcile(db)["consistent"]
    second = call(
        {"location_id": a, "product_ids": [p["id"]], "reason": "Second comptage fictif"},
        path="/api/v1/stock/inventories",
    )
    root = f"/api/v1/stock/inventories/{second['id']}"
    call(None, 200, root + "/open")
    api_client.put(
        root + "/lines/" + p["id"],
        headers=h,
        json={
            "saleable": "0",
            "damaged": "0",
            "quarantine": "0",
            "reason": "Zéro explicite fictif",
        },
    )
    call(payload(type="STOCK_IN", quantity="1", destination=a))
    call(None, 200, root + "/submit")
    call(None, 409, root + "/validate")


@pytest.mark.parametrize("role", ["ADMIN", "STOCK_MANAGER", "SALES_AGENT", "CUSTOMER"])
def test_api_stock_permissions(api_client, auth_headers, stock, accounts, role):
    _, p, places, payload, call = stock
    h = auth_headers(role)
    expected = 403 if role == "CUSTOMER" else 200
    assert api_client.get("/api/v1/stock/balances", headers=h).status_code == expected
    data = payload(destination=places[0]["id"])
    assert api_client.post("/api/v1/stock/operations", headers=h, json=data).status_code == (
        201 if role in ("ADMIN", "STOCK_MANAGER") else 403
    )
    assert api_client.get("/api/v1/stock/inventories", headers=h).status_code == (
        200 if role in ("ADMIN", "STOCK_MANAGER") else 403
    )
    assert api_client.post(
        "/api/v1/stock/locations",
        headers=h,
        json={"code": "NEW", "name": "Fictif", "type": "WAREHOUSE"},
    ).status_code == (201 if role == "ADMIN" else 403)


@pytest.mark.parametrize("format", ["csv", "xlsx"])
def test_initial_stock_import_and_filtered_export(api_client, stock, db, format):
    h, p, places, payload, call = stock
    raw = write_file(
        COLUMNS["initial_stock"],
        [
            [
                p["sku"],
                places[0]["code"],
                p["packagings"][1]["name"],
                "5",
                "SALEABLE",
                "Comptage initial fictif",
            ]
        ],
        format,
    )
    response = api_client.post(
        "/api/v1/imports/preview",
        headers=h,
        data={"kind": "initial_stock"},
        files={"file": ("stock." + format, raw)},
    )
    assert response.status_code == 201, response.text
    batch = response.json()
    assert batch["report"]["errors"] == 0, batch
    assert db.scalar(select(func.count()).select_from(StockMovement)) == 0
    confirm = {"confirmed": True, "integrity": batch["integrity"]}
    call(confirm, 200, f"/api/v1/imports/{batch['id']}/confirm")
    call(confirm, 409, f"/api/v1/imports/{batch['id']}/confirm")
    assert reconcile(db)["consistent"]
    for kind in ("locations", "global", "movements", "inventories"):
        export = api_client.get(
            "/api/v1/stock/exports/" + kind,
            headers=h,
            params={"format": format, "location_id": places[0]["id"]},
        )
        assert export.status_code == 200, export.text[:200]


def test_history_immutable_and_archive_protected(api_client, stock, db):
    h, p, places, payload, call = stock
    a = places[0]["id"]
    result = call(payload(destination=a))
    values = {k: v for k, v in places[0].items() if k not in ("id", "created_at", "updated_at")}
    values["is_active"] = False
    assert api_client.put("/api/v1/stock/locations/" + a, headers=h, json=values).status_code == 409
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.execute(text("UPDATE stock_movements SET quantity=0"))
    assert reconcile(db)["consistent"]
