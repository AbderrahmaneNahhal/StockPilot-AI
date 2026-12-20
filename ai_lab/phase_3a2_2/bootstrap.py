"""Provision new credentials and SQL grants only inside the 3A.2.2 fixture."""

import argparse
import json
import os
from pathlib import Path
import secrets
import sys

from psycopg import sql

sys.path.insert(0, "/recipe")
from recipe import AI_DATABASE, admin, generate, read

LEDGER_ID = "stockpilot-phase3a22-technical"
INDEXER = "stockpilot_ai_indexer"


def keys():
    generate(Path("/credentials"))
    indexer = Path("/credentials/indexer")
    if not indexer.exists():
        with os.fdopen(os.open(indexer, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            file.write(secrets.token_urlsafe(48) + "\n")
    directory = Path("/ledger")
    state = directory / "revocations.json"
    if not state.exists():
        with state.open("x", encoding="utf8") as file:
            json.dump({"id": LEDGER_ID, "events": []}, file)
    (directory / "revocations.lock").touch(exist_ok=True)


def provision():
    with admin(autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (INDEXER,)).fetchone():
            conn.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD {}")
                         .format(sql.Identifier(INDEXER), sql.Literal(read("indexer"))))
        conn.execute("GRANT CONNECT ON DATABASE stockpilot_ai TO stockpilot_ai_indexer")
    with admin(AI_DATABASE) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
        conn.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public")
        conn.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
        conn.execute("GRANT USAGE ON SCHEMA public TO stockpilot_ai_owner, stockpilot_ai_runtime, stockpilot_ai_indexer")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("keys", "provision"))
    {"keys": keys, "provision": provision}[parser.parse_args().action]()
