"""Apply the control-plane migration with the separate migration identity."""

import os
from pathlib import Path

import psycopg

from ai_service.persistence import DATABASE


def main():
    password = Path(os.environ["SPO_AI_MIGRATION_PASSWORD_FILE"]).read_text(encoding="ascii").strip()
    with psycopg.connect(host=os.environ["SPO_AI_DB_HOST"], port=int(os.getenv("SPO_AI_DB_PORT", "5432")),
                         dbname=DATABASE, user="stockpilot_ai_migrator", password=password, connect_timeout=3) as conn:
        if conn.execute("SELECT current_database(), current_user").fetchone() != (DATABASE, "stockpilot_ai_migrator"):
            raise RuntimeError("Cible de migration IA invalide.")
        source = Path(__file__).with_name("migrations") / "0001.sql"
        conn.execute(source.read_text(encoding="utf-8"))
        if os.getenv("SPO_AI_RETRIEVAL_SCHEMA") == "1":
            conn.execute(source.with_name("0002_retrieval.sql").read_text(encoding="utf-8"))
    if os.getenv("SPO_AI_AGENT_SCHEMA") == "1":
        from ai_service.agent_storage import migrate

        migrate(dict(host=os.environ["SPO_AI_DB_HOST"], port=int(os.getenv("SPO_AI_DB_PORT", "5432")),
                     dbname=DATABASE, user="stockpilot_ai_migrator", password=password, connect_timeout=3))


if __name__ == "__main__":
    main()
