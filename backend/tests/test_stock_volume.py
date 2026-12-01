"""4 001 références synthétiques ; transaction de fixture annulée en fin de test."""

from pathlib import Path
from uuid import uuid4
from decimal import Decimal
import json
import time
from sqlalchemy import insert
from app.modules.catalog.models import Product, ProductPackaging, Barcode
from app.modules.transfers.files import COLUMNS, write_file
from app.modules.stocks import service, queries
from app.modules.stocks.schemas import LocationInput, OperationInput
from test_transfers import process_peak_mib


def test_stock_volume_4001(api_client, auth_headers, accounts, taxonomies, db):
    headers = auth_headers()
    actor = accounts["users"]["ADMIN"]
    category = taxonomies[0]
    places = [
        service.save_location(
            db,
            LocationInput(
                code="VOL-" + str(i),
                name="[FICTIF] Emplacement " + str(i),
                type="VEHICLE" if i == 2 else "WAREHOUSE",
            ),
            actor,
        )
        for i in range(3)
    ]
    rows = []
    products = []
    packages = []
    barcodes = []
    lines = []
    for i in range(4001):
        pid, box, carton = uuid4(), uuid4(), uuid4()
        sku = f"VOL-STOCK-{i:05d}"
        products.append(
            dict(
                id=pid,
                sku=sku,
                name=f"[FICTIF] Produit stock {i}",
                name_key=f"fictif produit stock {i}",
                category_id=category.id,
            )
        )
        packages += [
            dict(
                id=box,
                product_id=pid,
                name="Boîte",
                name_key="boite",
                unit="REAM" if i % 2 else "BOX",
                factor=Decimal(1),
                is_reference=True,
            ),
            dict(
                id=carton,
                product_id=pid,
                name="Carton",
                name_key="carton",
                unit="CARTON",
                factor=Decimal(5 if i % 2 else 20),
                is_reference=False,
            ),
        ]
        barcodes.append(
            dict(
                id=uuid4(),
                packaging_id=carton,
                value="SP-" + uuid4().hex.upper(),
                kind="INTERNAL",
                format="CODE128",
            )
        )
        rows.append(
            [
                sku,
                places[i % 3].code,
                "Carton",
                "20" if i % 2 else "5",
                "SALEABLE",
                "Comptage initial fictif volumétrique",
            ]
        )
        if i % 3 == 0 and len(lines) < 100:
            lines.append(
                dict(
                    product_id=pid, packaging_id=box, quantity="1", factor="1", packaging_version=1
                )
            )
    db.execute(insert(Product), products)
    db.execute(insert(ProductPackaging), packages)
    db.execute(insert(Barcode), barcodes)
    db.commit()

    def measured(name, fn):
        started = time.perf_counter()
        value = fn()
        metrics[name] = round((time.perf_counter() - started) * 1000, 2)
        return value

    metrics = {"products": 4001, "packagings": 8002, "locations": 3}
    raw = write_file(COLUMNS["initial_stock"], rows, "csv")
    response = measured(
        "initial_preview_ms",
        lambda: api_client.post(
            "/api/v1/imports/preview",
            headers=headers,
            data={"kind": "initial_stock"},
            files={"file": ("stock-4001-fictif.csv", raw)},
        ),
    )
    assert response.status_code == 201, response.text[:200]
    batch = response.json()
    assert batch["report"]["errors"] == 0
    response = measured(
        "initial_confirm_ms",
        lambda: api_client.post(
            "/api/v1/imports/" + batch["id"] + "/confirm",
            headers=headers,
            json={"confirmed": True, "integrity": batch["integrity"]},
        ),
    )
    assert response.status_code == 200, response.text[:200]
    assert response.json()["result"]["created"] == 4001
    page = measured("page_20_ms", lambda: queries.stock_page(db, actor, page_size=20))
    assert page["total"] == 12003 and len(page["items"]) == 20
    exact = measured(
        "barcode_search_ms",
        lambda: queries.stock_page(db, actor, q=barcodes[0]["value"], location_id=places[0].id),
    )
    assert len(exact["items"]) == 1 and Decimal(exact["items"][0]["available"]) == 100
    global_rows = measured(
        "global_stock_ms", lambda: queries.stock_page(db, actor, global_stock=True, page_size=20)
    )
    assert global_rows["total"] == 4001
    operation = OperationInput(
        idempotency_key=uuid4(),
        type="TRANSFER",
        source_id=places[0].id,
        destination_id=places[2].id,
        reason="Transfert fictif de 100 produits",
        lines=lines,
        confirmed=True,
    )
    measured("transfer_100_products_ms", lambda: service.operate(db, operation, actor))
    result = measured("reconciliation_ms", lambda: service.reconcile(db))
    assert result["consistent"]
    metrics.update(
        consistent=True,
        balances=result["balances_checked"],
        process_peak_mib=process_peak_mib(),
        conditions="Windows Python 3.11, TestClient, PostgreSQL Docker, transaction annulée ; pic mémoire du processus complet",
    )
    (Path(__file__).resolve().parents[2] / ".cache/phase1c-volume.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
