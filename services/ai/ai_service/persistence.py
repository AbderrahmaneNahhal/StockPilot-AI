from datetime import datetime, timezone

import psycopg

from ai_service.config import Settings
from packages.interservice.delegation import Delegation


DATABASE = "stockpilot_ai"
RUNTIME_ROLE = "stockpilot_ai_runtime"


class ReplayStore:
    def __init__(self, settings: Settings):
        self.connection_settings = {
            "host": settings.db_host, "port": settings.db_port, "dbname": DATABASE, "user": RUNTIME_ROLE,
            "password": settings.db_password_file.read_text(encoding="ascii").strip(), "connect_timeout": 2,
            "options": "-c statement_timeout=650 -c lock_timeout=350 -c search_path=pg_catalog",
        }

    def ready(self) -> bool:
        with psycopg.connect(**self.connection_settings) as conn:
            return conn.execute("""
                SELECT current_database(), current_user, version,
                    has_column_privilege(current_user, 'ai_security.used_delegations', 'jti', 'INSERT'),
                    has_column_privilege(current_user, 'ai_security.used_delegations', 'expires_at', 'INSERT'),
                    (SELECT count(jti) FROM ai_security.used_delegations WHERE FALSE)
                FROM ai_security.schema_revision
            """).fetchone() == (DATABASE, RUNTIME_ROLE, 1, True, True, 0)

    def consume(self, delegation: Delegation) -> bool:
        expiry = datetime.fromtimestamp(delegation.expires_at, timezone.utc)
        with psycopg.connect(**self.connection_settings) as conn:
            return conn.execute("""
                INSERT INTO ai_security.used_delegations (jti, expires_at)
                SELECT %s, %s::timestamptz WHERE %s::timestamptz > clock_timestamp()
                ON CONFLICT (jti) DO NOTHING RETURNING jti
            """, (delegation.token_id, expiry, expiry)).fetchone() is not None
