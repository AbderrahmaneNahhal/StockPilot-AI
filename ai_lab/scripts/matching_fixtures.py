"""Load only the synthetic matching catalogue on a named, isolated test database."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.domain import normalize_name
from app.modules.auth.models import User
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.match_text import designation
from app.modules.catalog.models import Barcode, Brand, Category, Product, ProductPackaging
from app.modules.documents import models as document_models
from app.modules.partners.models import ProductSupplier, Supplier

CORPUS = ROOT / "ai_lab/datasets/synthetic/catalog-matching-v1"
ISOLATED_DATABASES = {"stockpilot_documents_regression_test", "stockpilot_e2e_documents_demo_test"}
PACK_NAMES = {"BOX": "Boîte", "CARTON": "Carton", "PACK": "Paquet", "PIECE": "Pièce", "REAM": "Rame"}


def load_manifest(folder):
    def read(name, expected=None):
        path = folder / name
        data = path.read_bytes()
        if expected and sha256(data).hexdigest() != expected:
            raise ValueError(f"Empreinte différente pour {name}.")
        return json.loads(data)

    manifest = read("manifest.json")
    if manifest["dataset"] != "stockpilot-commercial-matching-v1":
        raise ValueError("Choisissez le corpus synthétique de rapprochement.")
    for doc in manifest["documents"]:
        name = Path(doc["path"])
        if name.name != str(name) or sha256((folder / name).read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError(f"PDF invalide pour {doc['id']}.")
    catalogue = read("catalogue.json", manifest["catalogue_sha256"])
    orders = read("orders.json", manifest["orders_sha256"])
    return manifest, catalogue, orders


def key(label):
    return uuid5(NAMESPACE_URL, "stockpilot-phase2a3-fixtures/" + label)


def insert_fixture(session, model, **values):
    session.execute(insert(model).values(**values).on_conflict_do_nothing())


def seed(session, catalogue):
    if session.scalar(text("SELECT current_database()")) not in ISOLATED_DATABASES:
        raise ValueError("Catalogue fictif réservé aux bases isolées de la recette 2A.3.")
    reviewer = key("seed-reviewer")
    insert_fixture(session, User, id=reviewer, username="qa23-fixture-audit", display_name="Compte fictif désactivé",
                   role="ADMIN", password_hash="!", is_active=False)
    category = key("category")
    insert_fixture(session, Category, id=category, name="Papeterie fictive QA23", name_key="papeterie fictive qa23")
    for brand in {row["brand"] for row in catalogue["products"]}:
        insert_fixture(session, Brand, id=key(brand), name=brand, name_key=normalize_name(brand))
    for supplier in catalogue["suppliers"]:
        insert_fixture(session, Supplier, id=UUID(supplier["id"]), name=supplier["name"],
                       code="QA23-" + supplier["key"].upper(), name_key=normalize_name(supplier["name"]))
    for row in catalogue["products"]:
        product_id = UUID(row["id"])
        insert_fixture(session, Product, id=product_id, sku=row["sku"], name=row["name"], name_key=normalize_name(row["name"]),
                       category_id=category, brand_id=key(row["brand"]), is_demo=True)
        for index, unit in enumerate(row["packs"]):
            insert_fixture(session, ProductPackaging, id=key(f"{product_id}/{unit}"), product_id=product_id, unit=unit if unit != "PIECE" else "OTHER",
                           name=PACK_NAMES[unit], name_key=normalize_name(PACK_NAMES[unit]), factor=1 + 5 * index, is_reference=index == 0)
    for row in catalogue["barcodes"]:
        insert_fixture(session, Barcode, id=key(row["value"]), packaging_id=key(f"{row['product_id']}/{row['unit']}"),
                       value=row["value"], kind="MANUFACTURER", format="CODE128")
    for row in catalogue["references"]:
        insert_fixture(session, ProductSupplier, id=key(row["reference"]), product_id=UUID(row["product_id"]),
                       supplier_id=UUID(row["supplier_id"]), reference=row["reference"], reference_key=row["reference"].casefold(),
                       packaging_id=key(f"{row['product_id']}/{row['unit']}"))
    for row in catalogue["aliases"]:
        parsed = designation(row["original"])
        insert_fixture(session, ProductAlias, id=key(str(row)), original=row["original"], normalized=parsed.normalized,
                       language=parsed.language, product_id=UUID(row["product_id"]),
                       supplier_id=UUID(row["supplier_id"]) if row["supplier_id"] else None,
                       status="VALIDATED", source="synthetic_catalogue", validated_by=reviewer)
    expected = {row["sku"]: UUID(row["id"]) for row in catalogue["products"]}
    sku_ids = dict(session.execute(select(Product.sku, Product.id).where(Product.sku.in_(expected))).all())
    if sku_ids != expected:
        raise ValueError("Collision avec un produit hors du catalogue fictif.")


def isolated_url(database):
    if database not in ISOLATED_DATABASES:
        raise ValueError("Nom de base de recette inconnu.")
    return f"postgresql+psycopg://documents_demo:documents_local_fixture_only@127.0.0.1:55481/{database}"


if __name__ == "__main__":
    from sqlalchemy import create_engine

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--database", choices=sorted(ISOLATED_DATABASES), required=True)
    args = cli.parse_args()
    with Session(create_engine(isolated_url(args.database), hide_parameters=True)) as session:
        _, catalogue, _ = load_manifest(CORPUS)
        seed(session, catalogue)
        session.commit()
    print("Catalogue de recette synthétique chargé.")
