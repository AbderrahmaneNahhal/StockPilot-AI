"""Provision and inspect the disposable Phase 2D catalogue database."""

import json
import os
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from ai_lab.scripts.matching_fixtures import PACK_NAMES, insert_fixture
from app.core.domain import normalize_name
from app.modules.auth.models import User
from app.modules.catalog.alias_models import ProductAlias
from app.modules.catalog.intelligent_search import E5_SPACE, LocalEncoder
from app.modules.catalog.match_text import designation
from app.modules.catalog.models import Brand, Category, Product, ProductPackaging
from app.modules.catalog.vector_search import VectorStore
from app.modules.catalog.vector_sources import text_sources

from .corpus import fingerprint, stable_id

DATABASE = "stockpilot_phase2d_pilot_test"
OWNER_URL = f"postgresql+psycopg://phase2d@postgres/{DATABASE}"
READER_URL = f"postgresql+psycopg://phase2d_reader@postgres/{DATABASE}"
TABLES = ("products", "product_packagings", "product_aliases", "product_embeddings",
          "stock_balances", "stock_movements", "stock_operations", "stock_reservations")
READ_TABLES = ("brands", "categories", "barcodes", "product_suppliers", "suppliers", *TABLES)


def engine_for(url):
    if os.environ.get("DATABASE_URL") != OWNER_URL or os.environ.get("APP_ENV") != "test":
        raise RuntimeError("La campagne requiert exclusivement sa base Docker éphémère Phase 2D.")
    return create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 3})


def check_database(session, role):
    database, user = session.execute(text("SELECT current_database(), current_user")).one()
    if database != DATABASE or user != role:
        raise RuntimeError("Base ou rôle de campagne inattendu.")


def load_catalogue(folder, manifest):
    payload = (folder / "catalogue.json").read_bytes()
    if fingerprint(payload) != manifest["sha256"]["catalogue.json"]:
        raise ValueError("Empreinte du catalogue invalide.")
    return json.loads(payload)


def seed(session, catalogue):
    reviewer, category, brand = map(stable_id, ("reviewer", "category", "brand"))
    insert_fixture(session, User, id=reviewer, username="phase2d-fixture-reviewer",
                   display_name="Relecteur fictif désactivé", role="ADMIN", password_hash="!", is_active=False)
    insert_fixture(session, Category, id=category, name="Papeterie Nacrel fictive", name_key="papeterie nacrel fictive")
    insert_fixture(session, Brand, id=brand, name="Nacrel", name_key="nacrel")
    for product in catalogue["products"]:
        identifier = UUID(product["id"])
        sku = product["sku"]
        insert_fixture(session, Product, id=identifier, sku=sku, name=product["name"],
                       name_key=normalize_name(product["name"]), description=product["description"],
                       category_id=category, brand_id=brand, is_demo=True)
        for index, unit in enumerate(product["packs"]):
            name = PACK_NAMES[unit]
            insert_fixture(session, ProductPackaging, id=stable_id(f"{sku}/{unit}"), product_id=identifier,
                           unit="OTHER" if unit == "PIECE" else unit, name=name, name_key=normalize_name(name),
                           factor=1 + 5 * index, is_reference=index == 0)
    for alias in catalogue["aliases"]:
        parsed = designation(alias["original"])
        insert_fixture(session, ProductAlias, id=stable_id(f"{alias['product_id']}/{alias['original']}"),
                       original=alias["original"], normalized=parsed.normalized, language=parsed.language,
                       product_id=UUID(alias["product_id"]), status="VALIDATED",
                       source="synthetic_catalogue", validated_by=reviewer)


def index(session, catalogue):
    encoder = LocalEncoder("http://catalog-encoder:9079", timeout=5)
    store = VectorStore(session)
    encoded = 0
    for product in catalogue["products"]:
        identifier = UUID(product["id"])
        planned = text_sources(session, identifier)
        existing = store.state(identifier, E5_SPACE)
        changed = [item for item in planned if existing.get(item.key, (None,))[0] != item.fingerprint]
        vectors = encoder.text([item.content for item in changed], query=False) if changed else []
        if not store.publish(identifier, E5_SPACE, planned, dict(zip((item.key for item in changed), vectors, strict=True)),
                             lambda: text_sources(session, identifier)):
            raise RuntimeError("Le catalogue a changé pendant son indexation.")
        encoded += len(changed)
    return encoded


def snapshot(session):
    counts = {name: session.scalar(text(f"SELECT count(*) FROM public.{name}")) for name in TABLES}
    permissions = {name: session.scalar(text("SELECT has_table_privilege(current_user, :table, 'INSERT,UPDATE,DELETE,TRUNCATE')"),
                                        {"table": f"public.{name}"}) for name in TABLES}
    return {"row_counts": counts, "write_privileges": permissions,
            "transaction_read_only": session.scalar(text("SHOW transaction_read_only")) == "on",
            "postgresql_version": session.scalar(text("SHOW server_version")),
            "extensions": dict(session.execute(text("SELECT extname, extversion FROM pg_extension "
                                                    "WHERE extname IN ('pg_trgm','vector')")).all())}


def index_fingerprint(session):
    return session.scalar(text("""
        SELECT encode(sha256(convert_to(string_agg(concat_ws('|', product_id, space_key,
            source_key, content_sha256, state, embedding::text), E'\\n'
            ORDER BY product_id, space_key, source_key), 'UTF8')), 'hex')
        FROM product_embeddings
    """))


def provision(catalogue):
    engine = engine_for(OWNER_URL)
    with Session(engine) as session:
        check_database(session, "phase2d")
    command.upgrade(Config("/app/alembic.ini"), "head")
    with Session(engine) as session, session.begin():
        check_database(session, "phase2d")
        if not session.scalar(text("SELECT EXISTS (SELECT FROM pg_roles WHERE rolname='phase2d_reader')")):
            session.execute(text("CREATE ROLE phase2d_reader LOGIN"))
        session.execute(text("ALTER ROLE phase2d_reader SET default_transaction_read_only = on"))
        session.execute(text("GRANT USAGE ON SCHEMA public TO phase2d_reader"))
        session.execute(text(f"GRANT SELECT ON {', '.join(READ_TABLES)} TO phase2d_reader"))
        seed(session, catalogue)
    with Session(engine) as session, session.begin():
        check_database(session, "phase2d")
        encoded = index(session, catalogue)
    return {"encoded_sources": encoded}


if __name__ == "__main__":
    path = Path("/input")
    print(json.dumps(provision(load_catalogue(path, json.loads((path / "manifest.json").read_bytes())))))
