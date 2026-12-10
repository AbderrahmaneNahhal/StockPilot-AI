"""Read-only database compatibility checks for the API image."""

import logging
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_engine

BUSINESS_REVISIONS = frozenset({"a21e5173b804", "d2b000000002", "d2c100000001"})
CORE_TABLES = ("users", "auth_sessions", "login_buckets", "products", "product_packagings", "customers",
               "suppliers", "stock_locations", "stock_balances", "stock_movements", "audit_events")


class IncompatibleSchema(RuntimeError):
    pass


@dataclass(frozen=True)
class Capabilities:
    documents: bool
    catalog: bool
    worker_status: bool


def has_tables(connection, *names: str) -> bool:
    return connection.scalar(text("""
        SELECT bool_and(pg_catalog.to_regclass('public.' || name) IS NOT NULL)
        FROM unnest(CAST(:names AS text[])) AS t(name)
    """), {"names": list(names)}) is True


def inspect_schema(connection) -> Capabilities:
    if not has_tables(connection, "alembic_version", *CORE_TABLES):
        raise IncompatibleSchema("Schéma métier incomplet.")
    revisions = connection.execute(text("SELECT version_num FROM public.alembic_version")).scalars().all()
    if len(revisions) != 1 or revisions[0] not in BUSINESS_REVISIONS:
        raise IncompatibleSchema("Révision PostgreSQL incompatible avec cette version du backend.")
    documents = revisions[0] != "a21e5173b804" and has_tables(connection, "documents", "document_attempts")
    catalog = revisions[0] != "a21e5173b804" and has_tables(connection, "product_aliases", "product_embeddings")
    return Capabilities(documents, catalog, documents and revisions[0] == "d2c100000001" and
                        has_tables(connection, "document_worker_health"))


def main() -> None:
    try:
        with get_engine().connect() as connection:
            inspect_schema(connection)
    except (SQLAlchemyError, IncompatibleSchema) as error:
        reason = str(error) if isinstance(error, IncompatibleSchema) else "PostgreSQL indisponible ou accès au schéma refusé."
        logging.error("Démarrage refusé. %s", reason)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
