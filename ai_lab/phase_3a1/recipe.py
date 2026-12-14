"""Provision only the Phase 3A.1 fixture cluster and its separate identities."""

import argparse
from pathlib import Path
import os
import secrets

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
import psycopg
from psycopg import sql


HOST = "postgres"
CONTROL = "stockpilot_phase3a1_control"
ADMIN = "phase3a1_provisioner"
BUSINESS = "stockpilot"
BUSINESS_ROLE = "stockpilot_business_runtime"
AI_DATABASE = "stockpilot_ai"
AI_ROLE = "stockpilot_ai_runtime"
AI_MIGRATOR = "stockpilot_ai_migrator"
FIXTURE_USER = "phase3a1.fixtureoperator"
DENIED_USER = "phase3a1.fixturecustomer"
CREDS = Path("/run/secrets")


def generate(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    files = {"postgres_admin", "business_db", "ai_db", "ai_migrator", "web_jwt", "fixture_user", "denied_user",
             "answer_private", "answer_public", "tool_private", "tool_public"}
    if all((directory / name).is_file() for name in files):
        return
    if any((directory / name).exists() for name in files):
        raise RuntimeError("Identités de recette incomplètes. Utiliser un nouveau dossier de sortie.")
    contents = {name: secrets.token_urlsafe(64).encode("ascii") + b"\n" for name in files if "_" in name
                and name not in {"answer_private", "answer_public", "tool_private", "tool_public"}}
    for prefix in ("answer", "tool"):
        key = Ed25519PrivateKey.generate()
        contents[f"{prefix}_private"] = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        contents[f"{prefix}_public"] = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    for name, content in contents.items():
        path = directory / name
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
            stream.write(content)


def read(name: str) -> str:
    return (CREDS / name).read_text(encoding="ascii").strip()


def connect_as(database, role, password_file, **kwargs):
    return psycopg.connect(host=HOST, dbname=database, user=role, password=read(password_file),
                           connect_timeout=3, **kwargs)


def admin(database=CONTROL, **kwargs):
    if database not in (CONTROL, BUSINESS, AI_DATABASE, "stockpilot_phase3a1_regression_test"):
        raise RuntimeError("Base hors recette Phase 3A.1.")
    return connect_as(database, ADMIN, "postgres_admin", **kwargs)


def provision():
    with admin(autocommit=True) as conn:
        if conn.execute("SELECT current_database(), current_user").fetchone() != (CONTROL, ADMIN):
            raise RuntimeError("Instance hors recette Phase 3A.1.")
        conn.execute("SET log_min_error_statement = 'PANIC'")
        for owner in ("stockpilot_ai_owner", "stockpilot_business_owner"):
            if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (owner,)).fetchone():
                conn.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(owner)))
        for role, name in ((BUSINESS_ROLE, "business_db"), (AI_ROLE, "ai_db"), (AI_MIGRATOR, "ai_migrator")):
            exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
            if not exists:
                conn.execute(sql.SQL("""
                    CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT
                    NOREPLICATION NOBYPASSRLS PASSWORD {}
                """).format(sql.Identifier(role), sql.Literal(read(name))))
        for database, owner in ((BUSINESS, "stockpilot_business_owner"), (AI_DATABASE, "stockpilot_ai_owner")):
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (database,)).fetchone():
                conn.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(database), sql.Identifier(owner)))
        for database in (CONTROL, BUSINESS, AI_DATABASE, "postgres", "template1"):
            conn.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(sql.Identifier(database)))
        conn.execute("GRANT CONNECT ON DATABASE stockpilot TO stockpilot_business_runtime")
        conn.execute("GRANT CONNECT ON DATABASE stockpilot_ai TO stockpilot_ai_runtime, stockpilot_ai_migrator")
        conn.execute("GRANT stockpilot_ai_owner TO stockpilot_ai_migrator WITH INHERIT FALSE, SET TRUE")

    for database in (BUSINESS, AI_DATABASE):
        with admin(database) as conn:
            conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            if database == BUSINESS:
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
                conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
                conn.execute("GRANT USAGE ON SCHEMA public TO stockpilot_business_runtime")


def business_url(database, role, password_file, *, options=None):
    from sqlalchemy import URL

    if database not in (BUSINESS, "stockpilot_phase3a1_regression_test"):
        raise RuntimeError("Base métier hors recette.")
    return URL.create("postgresql+psycopg", username=role, password=read(password_file), host=HOST,
                      database=database, query={"options": options} if options else {}).render_as_string(hide_password=False)


def prepare_business():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    os.environ["DATABASE_URL"] = business_url(BUSINESS, ADMIN, "postgres_admin", options="-c role=stockpilot_business_owner")
    from app.core.config import get_settings
    from app.modules.auth.models import User
    from app.modules.auth.security import hash_password

    get_settings.cache_clear()
    command.upgrade(Config("/app/alembic.ini"), "head")
    url = business_url(BUSINESS, ADMIN, "postgres_admin")
    with Session(create_engine(url, hide_parameters=True)) as session, session.begin():
        for username, role, name in ((FIXTURE_USER, "ADMIN", "fixture_user"), (DENIED_USER, "CUSTOMER", "denied_user")):
            if session.scalar(select(User.id).where(User.username == username)) is None:
                session.add(User(username=username, display_name="Compte fictif Phase 3A.1",
                                 role=role, password_hash=hash_password(read(name))))
    with admin(BUSINESS) as conn:
        conn.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO stockpilot_business_runtime")
        conn.execute("GRANT INSERT, UPDATE ON auth_sessions, login_buckets TO stockpilot_business_runtime")
        conn.execute("GRANT UPDATE (password_hash, updated_at) ON users TO stockpilot_business_runtime")
        conn.execute("GRANT INSERT ON audit_events TO stockpilot_business_runtime")


def serve_business():
    import uvicorn

    os.environ["DATABASE_URL"] = business_url(BUSINESS, BUSINESS_ROLE, "business_db")
    os.environ["JWT_SECRET_FILE"] = str(CREDS / "web_jwt")
    from app.db.schema import main

    main()
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, access_log=False, timeout_graceful_shutdown=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("keys", "provision", "business-init", "business"))
    args = parser.parse_args()
    if args.stage == "keys":
        generate(Path("/credentials"))
    else:
        {"provision": provision, "business-init": prepare_business, "business": serve_business}[args.stage]()
