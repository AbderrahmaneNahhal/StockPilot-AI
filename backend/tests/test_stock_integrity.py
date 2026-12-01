from datetime import timedelta
from decimal import Decimal
from uuid import UUID, uuid4
import pytest
from sqlalchemy import select, func
from app.modules.stocks import service
from app.modules.stocks.models import StockBalance, StockMovement, StockReservation, StockOperation
from app.modules.catalog.models import ProductPackaging
from app.modules.auth.security import now
from app.modules.transfers.files import write_file, COLUMNS
from test_stocks import stock


def test_multiline_atomic_failure(api_client, stock, db):
    h, p, places, payload, call = stock
    a, b, _ = [l["id"] for l in places]
    call(payload(destination=a))
    data = payload(type="TRANSFER", quantity="70", source=a, destination=b)
    data["lines"].append(dict(data["lines"][0]))
    call(data, 409)
    assert db.scalar(select(func.count()).select_from(StockOperation)) == 1
    rows = api_client.get("/api/v1/stock/balances", headers=h, params={"location_id": a}).json()
    assert Decimal(rows["items"][0]["physical"]) == 100
    assert service.reconcile(db)["consistent"]


def test_factor_snapshot_and_reversal_exactly_once(api_client, stock, db):
    h, p, places, payload, call = stock
    a = places[0]["id"]
    initial = call(payload(destination=a, quantity="5", pack=1))
    pack = db.get(ProductPackaging, UUID(p["packagings"][1]["id"]))
    pack.factor = Decimal(25)
    pack.version += 1
    db.commit()
    call(payload(type="STOCK_IN", destination=a, quantity="1", pack=1), 409)
    reversal = {
        "idempotency_key": str(uuid4()),
        "reason": "Annulation initiale fictive",
        "confirmed": True,
    }
    result = call(reversal, 200, f"/api/v1/stock/operations/{initial['id']}/reverse")
    assert Decimal(result["entries"][0]["factor"]) == 20
    call(reversal, 200, f"/api/v1/stock/operations/{initial['id']}/reverse")
    reversal["idempotency_key"] = str(uuid4())
    call(reversal, 409, f"/api/v1/stock/operations/{initial['id']}/reverse")
    assert service.reconcile(db)["consistent"]


def test_expiry_partial_release_and_quarantine_disposal(api_client, stock, db):
    h, p, places, payload, call = stock
    a = places[0]["id"]
    call(payload(destination=a))
    line = payload()["lines"][0]
    line.pop("state")
    r = call(
        (
            line
            | dict(
                idempotency_key=str(uuid4()),
                location_id=a,
                quantity="20",
                reason="Commande fictive",
                expires_at=(now() + timedelta(hours=1)).isoformat(),
            )
        ),
        path="/api/v1/stock/reservations",
    )
    exp = {"idempotency_key": str(uuid4()), "reason": "Échéance dépassée fictive"}
    call(exp, 409, f"/api/v1/stock/reservations/{r['id']}/expire")
    record = db.get(StockReservation, UUID(r["id"]))
    record.expires_at = now() - timedelta(minutes=1)
    db.commit()
    call(exp, 200, f"/api/v1/stock/reservations/{r['id']}/expire")
    call(payload(type="QUARANTINE", quantity="10", source=a))
    call(payload(type="RECOVERY", quantity="4", source=a, state="QUARANTINE"))
    call(payload(type="DISPOSAL", quantity="6", source=a, state="QUARANTINE"))
    row = api_client.get("/api/v1/stock/balances", headers=h, params={"location_id": a}).json()[
        "items"
    ][0]
    assert Decimal(row["physical"]) == 94 and Decimal(row["quarantine"]) == 0
    assert service.reconcile(db)["consistent"]


def test_sales_scope_and_sensitive_writes(api_client, stock, auth_headers, accounts, db):
    h, p, places, payload, call = stock
    a, b, t = [l["id"] for l in places]
    call(payload(destination=a))
    transfer = call(payload(type="TRANSFER", source=a, destination=t, quantity="20"))
    from app.modules.stocks.models import StockLocation

    truck = db.get(StockLocation, UUID(t))
    truck.sales_agent_id = accounts["users"]["SALES_AGENT"].id
    db.commit()
    sales = auth_headers("SALES_AGENT")
    rows = api_client.get("/api/v1/stock/balances", headers=sales).json()["items"]
    assert len(rows) == 1 and rows[0]["location_id"] == t
    assert api_client.get("/api/v1/stock/locations/" + a, headers=sales).status_code == 403
    detail = api_client.get("/api/v1/stock/operations/" + transfer["id"], headers=sales)
    assert detail.status_code == 200 and {e["location_id"] for e in detail.json()["entries"]} == {t}
    for path in ["/stock/exports/locations", "/stock/reconcile", "/stock/inventories"]:
        assert api_client.get("/api/v1" + path, headers=sales).status_code == 403
    line = payload()["lines"][0]
    line.pop("state")
    data = line | {
        "idempotency_key": str(uuid4()),
        "location_id": t,
        "quantity": "5",
        "reason": "Fictif réservation camion",
    }
    reservation = call(data, path="/api/v1/stock/reservations")
    assert (
        api_client.get("/api/v1/stock/reservations/" + reservation["id"], headers=sales).status_code
        == 200
    )
    data["idempotency_key"] = str(uuid4())
    data["location_id"] = a
    other = call(data, path="/api/v1/stock/reservations")
    assert (
        api_client.get("/api/v1/stock/reservations/" + other["id"], headers=sales).status_code
        == 403
    )
    assert (
        api_client.post("/api/v1/stock/reservations", headers=sales, json=data).status_code == 403
    )
    assert (
        api_client.post(
            "/api/v1/stock/operations/" + transfer["id"] + "/reverse",
            headers=sales,
            json={
                "idempotency_key": str(uuid4()),
                "reason": "Fictif correction",
                "confirmed": True,
            },
        ).status_code
        == 403
    )
    note = api_client.get("/api/v1/stock/operations/" + transfer["id"] + "/print", headers=h)
    assert (
        note.status_code == 200
        and "@page{size:A4;margin:15mm}" in note.text
        and "Document logistique interne" in note.text
    )
    manager = auth_headers("STOCK_MANAGER")
    data = payload(type="DISPOSAL", source=a)
    assert (
        api_client.post("/api/v1/stock/operations", headers=manager, json=data).status_code == 403
    )


def test_conversion_never_rounds_silently(api_client, stock, db):
    h, p, places, payload, call = stock
    pack = db.get(ProductPackaging, UUID(p["packagings"][1]["id"]))
    pack.factor = Decimal("0.123456")
    pack.version += 1
    db.commit()
    data = payload(destination=places[0]["id"], quantity="0.000001", pack=1)
    data["lines"][0].update(factor="0.123456", packaging_version=pack.version)
    call(data, 422)
    assert db.scalar(select(func.count()).select_from(StockMovement)) == 0


@pytest.mark.parametrize("quantity", ["0", "-1", "NaN", "Infinity", "0.0000001", "1e999999999"])
def test_stock_quantity_rejected(api_client, stock, quantity):
    h, p, places, payload, call = stock
    call(payload(destination=places[0]["id"], quantity=quantity), 422)


def test_initial_import_duplicates_stale_and_repeat_initialization(api_client, stock, db):
    h, p, places, payload, call = stock
    row = [
        p["sku"],
        places[0]["code"],
        p["packagings"][0]["name"],
        "10",
        "SALEABLE",
        "Comptage fictif",
    ]

    def stage(rows):
        r = api_client.post(
            "/api/v1/imports/preview",
            headers=h,
            data={"kind": "initial_stock"},
            files={"file": ("stock.csv", write_file(COLUMNS["initial_stock"], rows, "csv"))},
        )
        assert r.status_code == 201, r.text
        return r.json()

    duplicate = stage([row, row])
    assert duplicate["report"]["errors"] == 1
    batch = stage([row])
    call(payload(destination=places[0]["id"]))
    call(
        {"confirmed": True, "integrity": batch["integrity"]},
        409,
        f"/api/v1/imports/{batch['id']}/confirm",
    )
    assert stage([row])["report"]["errors"] == 1


def test_thresholds_barcode_search_and_logout(api_client, stock, db):
    h, p, places, payload, call = stock
    a = places[0]["id"]
    call(payload(destination=a))
    result = api_client.put(
        "/api/v1/stock/thresholds",
        headers=h,
        json={"product_id": p["id"], "location_id": a, "minimum": "120", "target": "150"},
    )
    assert result.status_code == 200, result.text
    code = p["packagings"][1]["barcodes"][0]["value"]
    rows = api_client.get(
        "/api/v1/stock/balances", headers=h, params={"q": code, "state": "low"}
    ).json()["items"]
    assert len(rows) == 1 and rows[0]["product_id"] == p["id"]
    assert api_client.get("/api/v1/stock/reconcile", headers=h).json()["consistent"]
    csrf = api_client.cookies.get("sp_csrf")
    assert api_client.post(
        "/api/v1/auth/logout", headers={"X-CSRF-Token": csrf, "Origin": "http://localhost:5173"}
    ).status_code in (200, 204)
    assert api_client.get("/api/v1/stock/balances", headers=h).status_code == 401
