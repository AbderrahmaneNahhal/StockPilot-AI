"""Vraies connexions PostgreSQL ; jamais de suppression ou de reset de base."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4
import json
import os
import subprocess
import sys
import time
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session
from app.modules.auth.models import User
from app.modules.catalog.models import Category
from app.modules.catalog.schemas import ProductCreate
from app.modules.catalog.service import save_product
from app.modules.stocks import service
from app.modules.stocks.models import StockBalance
from app.modules.stocks.schemas import (
    LocationInput,
    OperationInput,
    ReservationInput,
    InventoryInput,
    CountInput,
)


@pytest.fixture(scope="module")
def race_engine(integration_engine):
    url = integration_engine.url.set(database="stockpilot_stock_race_test")
    assert url.database == "stockpilot_stock_race_test"
    with integration_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        if not connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname=:name"), {"name": url.database}
        ):
            connection.execute(text("CREATE DATABASE stockpilot_stock_race_test"))
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)}
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
    )
    assert result.returncode == 0, "Migration de la base de concurrence refusée."
    engine = create_engine(url, hide_parameters=True)
    yield engine
    engine.dispose()


@pytest.mark.parametrize("mode", ["transfer", "reservation", "idempotency", "inventory"])
def test_two_connections_compete_for_100(race_engine, mode):
    suffix = uuid4().hex
    with Session(race_engine) as session:
        # Aucun mot de passe utilisable ni compte dans la base principale.
        actor = User(
            username="race." + suffix,
            display_name="Fictif concurrence",
            role="ADMIN",
            password_hash="!disabled-test-account",
            is_active=False,
        )
        category = Category(name="Fictif " + suffix, name_key="fictif " + suffix)
        session.add_all([actor, category])
        session.commit()
        product = save_product(
            session,
            ProductCreate(
                sku="RACE-" + suffix,
                name="Fictif concurrence",
                category_id=category.id,
                packagings=[{"name": "Boîte", "unit": "BOX", "factor": "1", "is_reference": True}],
            ),
            actor,
        )
        a = service.save_location(
            session,
            LocationInput(code="A-" + suffix.upper(), name="Fictif dépôt A", type="WAREHOUSE"),
            actor,
        )
        b = service.save_location(
            session,
            LocationInput(code="B-" + suffix.upper(), name="Fictif dépôt B", type="WAREHOUSE"),
            actor,
        )
        aid, bid, pid, uid = a.id, b.id, product.id, actor.id
        pack = product.packagings[0]
        line = {
            "product_id": pid,
            "packaging_id": pack.id,
            "factor": "1",
            "packaging_version": 1,
            "quantity": "100",
        }
        service.operate(
            session,
            OperationInput(
                idempotency_key=uuid4(),
                type="INITIAL_STOCK",
                destination_id=aid,
                reason="Fictif concurrence",
                lines=[line],
                confirmed=True,
            ),
            actor,
        )
        inventory_id = None
        if mode == "inventory":
            inv = service.create_inventory(
                session,
                InventoryInput(
                    location_id=aid, product_ids=[pid], reason="Fictif double validation"
                ),
                actor,
            )
            inventory_id = inv["id"]
            service.inventory_action(session, inventory_id, "open", actor)
            service.inventory_action(
                session,
                inventory_id,
                "count",
                actor,
                product_id=pid,
                data=CountInput(
                    saleable="96", damaged="0", quarantine="0", reason="Fictif écart de quatre"
                ),
            )
            service.inventory_action(session, inventory_id, "submit", actor)
    barrier = Barrier(2)
    shared_key = uuid4()

    def worker(index):
        with Session(race_engine) as session:
            actor = session.get(User, uid)
            barrier.wait(timeout=10)
            try:
                if mode == "inventory":
                    result = service.inventory_action(session, inventory_id, "validate", actor)
                    return 200, str(result["id"])
                if mode == "reservation":
                    result = service.reserve(
                        session,
                        ReservationInput(
                            idempotency_key=uuid4(),
                            location_id=aid,
                            reason="Fictif course réservation",
                            **(line | {"quantity": "70"})
                        ),
                        actor,
                    )
                    return 201, str(result.id)
                data = OperationInput(
                    idempotency_key=shared_key if mode == "idempotency" else uuid4(),
                    type="TRANSFER",
                    source_id=aid,
                    destination_id=bid,
                    reason="Fictif course transfert",
                    lines=[line | {"quantity": "70"}],
                    confirmed=True,
                )
                result = service.operate(session, data, actor)
                return 201, str(result["id"])
            except HTTPException as error:
                session.rollback()
                return error.status_code, None

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, [0, 1]))
    with Session(race_engine) as session:
        balance = session.get(StockBalance, (pid, aid))
        assert service.reconcile(session)["consistent"]
        remaining = 96 if mode == "inventory" else 30
        assert balance.saleable - balance.reserved == remaining
        if mode == "idempotency":
            assert results[0] == results[1] and results[0][0] == 201
        else:
            assert sorted(status for status, _ in results) == [
                200 if mode == "inventory" else 201,
                409,
            ]
    target = Path(__file__).resolve().parents[2] / ".cache" / ("phase1c-race-" + mode + ".json")
    target.write_text(
        json.dumps(
            {
                "mode": mode,
                "statuses": [r[0] for r in results],
                "remaining_available": remaining,
                "consistent": True,
                "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                "database": "stockpilot_stock_race_test",
                "connections": 2,
            }
        ),
        encoding="utf-8",
    )
