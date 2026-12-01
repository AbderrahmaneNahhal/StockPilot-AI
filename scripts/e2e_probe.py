"""Lecture SQL de recette uniquement ; garde strictement la base générée *_test."""

import json
from pathlib import Path
import sys
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from app.modules.stocks.service import reconcile


def main():
    config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    url = make_url(config["database_url"])
    if (
        url.database != config["database"]
        or not url.database.startswith("stockpilot_e2e_")
        or not url.database.endswith("_test")
    ):
        raise SystemExit("Lecture refusée : base de recette isolée requise.")
    engine = create_engine(url, hide_parameters=True, isolation_level="REPEATABLE READ")
    with Session(engine) as session:
        rows = (
            session.execute(
                text(
                    "SELECT p.sku,l.code,b.saleable,b.damaged,b.quarantine,b.reserved,b.saleable-b.reserved AS available,b.saleable+b.damaged+b.quarantine AS physical FROM stock_balances b JOIN products p ON p.id=b.product_id JOIN stock_locations l ON l.id=b.location_id ORDER BY p.sku,l.code"
                )
            )
            .mappings()
            .all()
        )
        balances = [
            {k: str(v) if isinstance(v, Decimal) else v for k, v in row.items()} for row in rows
        ]
        counts = {
            t: session.scalar(text("SELECT count(*) FROM " + t))
            for t in [
                "customers",
                "suppliers",
                "products",
                "product_packagings",
                "barcodes",
                "stock_locations",
                "stock_operations",
                "stock_movements",
                "stock_balances",
                "stock_reservations",
                "stock_inventories",
            ]
        }
        negative = session.scalar(
            text(
                "SELECT count(*) FROM stock_balances WHERE saleable<0 OR damaged<0 OR quarantine<0 OR reserved<0 OR reserved>saleable"
            )
        )
        duplicates = {
            table: session.scalar(
                text(
                    "SELECT count(*) FROM (SELECT "
                    + column
                    + " FROM "
                    + table
                    + " GROUP BY "
                    + column
                    + " HAVING count(*)>1) d"
                )
            )
            for table, column in [
                ("products", "sku"),
                ("customers", "code"),
                ("suppliers", "code"),
                ("stock_locations", "code"),
                ("stock_operations", "idempotency_key"),
            ]
        }
        inventories = [
            dict(r)
            for r in session.execute(
                text(
                    "SELECT i.reference,l.code,i.status FROM stock_inventories i JOIN stock_locations l ON l.id=i.location_id"
                )
            ).mappings()
        ]
        result = {
            "balances": balances,
            "counts": counts,
            "duplicates": duplicates,
            "inventories": inventories,
            "negative_or_invalid_balances": negative,
            "reconciliation": reconcile(session),
            "operations": dict(
                session.execute(
                    text("SELECT type,count(*) FROM stock_operations GROUP BY type")
                ).all()
            ),
        }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
