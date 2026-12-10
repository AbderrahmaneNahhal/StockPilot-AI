"""Provision and qualify the dedicated Phase 2C.1 PostgreSQL recipe."""

import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".cache/phase2c1"
IA_DB = "stockpilot_e2e_phase2c1_test"
BUSINESS_DB = "stockpilot_phase2c1_business_test"
TRANSITION_DB = "stockpilot_phase2c1_transition_test"
NO_VECTOR_DB = "stockpilot_phase2c1_no_vector_test"
REGRESSION_DB = "stockpilot_phase2c1_regression_test"
UNKNOWN_DB = "stockpilot_phase2c1_unknown_test"
ADMIN = "phase2c1_provisioner"
OWNER = "phase2c1_owner"
STABLE = "a21e5173b804"
HEAD = "d2c100000001"
USERS = ("api", "worker", "indexer", "migrator")
DATABASES = {IA_DB: HEAD, BUSINESS_DB: STABLE, TRANSITION_DB: "d2b000000002",
             REGRESSION_DB: HEAD, UNKNOWN_DB: "c3dd31a7f104"}
BUSINESS_TABLES = frozenset({"users", "auth_sessions", "login_buckets", "products", "product_packagings", "barcodes",
    "categories", "brands", "customers", "suppliers", "product_suppliers", "import_batches", "stock_locations",
    "stock_balances", "stock_operations", "stock_movements", "stock_reservations", "stock_reservation_events",
    "stock_inventories", "stock_inventory_lines", "stock_thresholds"})


def initialize():
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    (WORK / "temp").mkdir(mode=0o700, exist_ok=True)
    keys_file = WORK / "keys.json"
    if not keys_file.exists():
        keys = {role: secrets.token_urlsafe(32) for role in ("admin", *USERS)}
        with os.fdopen(os.open(keys_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as output:
            json.dump(keys, output)
    env_file = WORK / "recipe.env"
    if not env_file.exists():
        keys = json.loads(keys_file.read_bytes())
        entries = {"P2C1_DB_ADMIN": keys["admin"], "P2C1_JWT": secrets.token_urlsafe(64)}
        for role in ("api", "worker", "indexer"):
            connection = url(IA_DB, role).set(host="postgres", port=5432)
            entries[f"P2C1_{role.upper()}_URL"] = connection.render_as_string(hide_password=False)
        with os.fdopen(os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as output:
            output.writelines(f"{key}={value}\n" for key, value in entries.items())


def url(database: str, role: str) -> URL:
    if database not in (*DATABASES, NO_VECTOR_DB) and not database.startswith("stockpilot_phase2c1_restore_"):
        raise ValueError("Base distincte de la recette Phase 2C.1.")
    if role not in (*USERS, "admin"):
        raise ValueError("Rôle hors recette Phase 2C.1.")
    secrets = json.loads((WORK / "keys.json").read_bytes())
    return URL.create("postgresql+psycopg", username=ADMIN if role == "admin" else f"phase2c1_{role}",
                      password=secrets[role], host="127.0.0.1", port=55491, database=database)


def connect(database, role="admin", *, autocommit=False):
    source = url(database, role)
    conn = psycopg.connect(source.set(drivername="postgresql").render_as_string(hide_password=False),
                           autocommit=autocommit, connect_timeout=4)
    if conn.execute("SELECT current_database(), current_user, inet_server_port()").fetchone() != (
        database, source.username, 5432,
    ):
        conn.close()
        raise RuntimeError("Identité PostgreSQL de recette inattendue.")
    return conn


def grants(conn, database):
    existing = {row[0] for row in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")}

    def grant(rights, names, recipient):
        if names:
            conn.execute(sql.SQL("GRANT {} ON TABLE {} TO {}").format(
                sql.SQL(rights), sql.SQL(", ").join(sql.Identifier("public", n) for n in sorted(names)),
                sql.Identifier(f"phase2c1_{recipient}")))

    ia = database == IA_DB or database.startswith("stockpilot_phase2c1_restore_")
    roles = USERS if ia else ("api", "migrator")
    for role in roles:
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(database),
                                                                          sql.Identifier(f"phase2c1_{role}")))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(f"phase2c1_{role}")))
    grant("SELECT, INSERT, UPDATE", (BUSINESS_TABLES | {"documents", "document_attempts", "product_aliases"}) & existing, "api")
    grant("SELECT, INSERT", {"audit_events"} & existing, "api")
    grant("SELECT", {"alembic_version", "product_embeddings", "document_worker_health"} & existing, "api")
    if not ia:
        return
    grant("SELECT", {"documents", "document_attempts", "document_worker_health", "products", "product_packagings", "barcodes", "brands", "categories"}, "worker")
    grant("SELECT (id, role, is_active)", {"users"}, "worker")
    grant("SELECT (id, is_active, name_key)", {"suppliers"}, "worker")
    grant("SELECT (supplier_id, reference_key, product_id, packaging_id, is_active)", {"product_suppliers"}, "worker")
    grant("UPDATE (status, lease_until, pages_done, attempt_count, version, extraction, review, checks, document_type, updated_at)", {"documents"}, "worker")
    grant("INSERT, UPDATE (status, error_code, finished_at)", {"document_attempts"}, "worker")
    grant("INSERT, UPDATE (seen_at)", {"document_worker_health"}, "worker")
    grant("SELECT", {"products", "product_packagings", "product_aliases", "categories", "brands", "product_embeddings"}, "indexer")
    conn.execute("GRANT EXECUTE ON FUNCTION public.lock_catalog_embedding_source(uuid) TO phase2c1_indexer")
    grant("INSERT, UPDATE", {"product_embeddings"}, "indexer")


def migrate(database, revision):
    target = url(database, "migrator").set(query={"options": f"-c role={OWNER}"})
    config = dict(os.environ, DATABASE_URL=target.render_as_string(hide_password=False), PYTHONUTF8="1", APP_ENV="test")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", revision], cwd=ROOT / "backend", env=config, check=True)


def provision() -> None:
    keys = json.loads((WORK / "keys.json").read_bytes())
    with connect(IA_DB, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(612021)")
        for role in (OWNER, *(f"phase2c1_{name}" for name in USERS)):
            existing = conn.execute("SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
            if existing:
                if any(existing):
                    raise RuntimeError("Privilèges interdits pour une identité de recette existante.")
                continue
            clause = sql.SQL("NOLOGIN") if role == OWNER else sql.SQL("LOGIN PASSWORD {}").format(sql.Literal(keys[role.removeprefix("phase2c1_")]))
            conn.execute(sql.SQL("CREATE ROLE {} {} NOSUPERUSER NOCREATEROLE NOCREATEDB NOINHERIT NOBYPASSRLS").format(sql.Identifier(role), clause))
        conn.execute("GRANT phase2c1_owner TO phase2c1_migrator")
        try:
            for database, revision in DATABASES.items():
                identifier = sql.Identifier(database)
                if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone():
                    conn.execute(sql.SQL("CREATE DATABASE {} OWNER phase2c1_owner").format(identifier))
                conn.execute(sql.SQL("ALTER DATABASE {} OWNER TO phase2c1_owner").format(identifier))
                conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(identifier))
                conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO phase2c1_migrator").format(identifier))
                with connect(database) as isolated:
                    isolated.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
                    isolated.execute("CREATE EXTENSION IF NOT EXISTS vector")
                    isolated.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
                migrate(database, revision)
                with connect(database) as isolated:
                    grants(isolated, database)
                    print(database, isolated.execute("SELECT version_num FROM public.alembic_version").fetchone()[0])
        finally:
            conn.execute("REVOKE phase2c1_owner FROM phase2c1_migrator")


def provision_without_vector():
    container = "stockpilot-phase2c1-postgres-1"
    inspected = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]
    if inspected["Config"]["Labels"]["com.docker.compose.project"] != "stockpilot-phase2c1":
        raise RuntimeError("Conteneur PostgreSQL hors recette.")
    with connect(BUSINESS_DB, autocommit=True) as source:
        if source.execute("SELECT 1 FROM pg_database WHERE datname=%s", (NO_VECTOR_DB,)).fetchone():
            raise RuntimeError("La base de contrôle sans extension existe déjà.")
        source.execute(sql.SQL("CREATE DATABASE {} OWNER phase2c1_owner").format(sql.Identifier(NO_VECTOR_DB)))
        source.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(NO_VECTOR_DB)))
    commands = ["docker", "exec"]
    dump = subprocess.check_output([*commands, container, "pg_dump", "-Fc", "-U", ADMIN,
                                    "--exclude-extension=vector", "-d", BUSINESS_DB])
    subprocess.run([*commands, "-i", container, "pg_restore", "--exit-on-error", "-U", ADMIN,
                    "-d", NO_VECTOR_DB], input=dump, check=True)
    with connect(NO_VECTOR_DB) as target:
        grants(target, NO_VECTOR_DB)
        assert not target.execute("SELECT 1 FROM pg_extension WHERE extname='vector'").fetchone()


def assert_denied(database, role, statement):
    with connect(database, role) as conn:
        try:
            conn.execute(statement)
        except psycopg.errors.InsufficientPrivilege:
            conn.rollback()
            return True
        conn.rollback()
    return False


def verify(database=IA_DB):
    checks = {}
    for role in ("api", "worker", "indexer"):
        with connect(database, role) as conn:
            role_flags = conn.execute("SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls, rolreplication FROM pg_roles WHERE rolname=current_user").fetchone()
            owners = conn.execute("SELECT pg_has_role(current_user, 'phase2c1_owner', 'MEMBER')").fetchone()[0]
            create = conn.execute("SELECT has_schema_privilege(current_user, 'public', 'CREATE')").fetchone()[0]
            checks[f"{role}_restricted"] = not any(role_flags) and not owners and not create
    negatives = {
        "worker_stock": ("worker", "UPDATE stock_balances SET version=version WHERE false"),
        "worker_product": ("worker", "UPDATE products SET description='fixture' WHERE false"),
        "worker_contacts": ("worker", "UPDATE customers SET name='fixture' WHERE false"),
        "worker_auth": ("worker", "SELECT password_hash FROM users WHERE false"),
        "api_ddl": ("api", "CREATE TABLE public.phase2c1_ddl_fixture(id integer)"),
        "api_ready": ("api", "UPDATE product_embeddings SET state='READY' WHERE false"),
        "indexer_catalogue": ("indexer", "UPDATE products SET description='fixture' WHERE false"),
        "indexer_stock": ("indexer", "UPDATE stock_balances SET version=version WHERE false"),
    }
    checks.update({name: assert_denied(database, role, statement) for name, (role, statement) in negatives.items()})
    with connect(database) as conn:
        checks["migrator_owner_revoked"] = not conn.execute("SELECT pg_has_role('phase2c1_migrator', 'phase2c1_owner', 'MEMBER')").fetchone()[0]
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "provision", "provision-without-vector", "verify"))
    args = parser.parse_args()
    if args.action == "init":
        initialize()
    elif args.action == "provision":
        provision()
    elif args.action == "provision-without-vector":
        provision_without_vector()
    else:
        checks = verify()
        print(json.dumps(checks, indent=2))
        raise SystemExit(0 if all(checks.values()) else 1)
