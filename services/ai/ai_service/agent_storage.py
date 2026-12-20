"""Native PostgreSQL checkpoints and durable per-user invocation admission."""
from contextlib import contextmanager
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver


class AgentRejected(Exception):
    def __init__(self, status):
        self.status = status


def migrate(connection_settings):
    with psycopg.connect(**connection_settings, autocommit=True, row_factory=dict_row,
                         prepare_threshold=0) as conn:
        conn.execute("SET ROLE stockpilot_ai_owner")
        conn.execute("CREATE SCHEMA IF NOT EXISTS ai_agent AUTHORIZATION stockpilot_ai_owner")
        conn.execute("REVOKE ALL ON SCHEMA ai_agent FROM PUBLIC")
        conn.execute("SET search_path TO ai_agent, pg_catalog")
        PostgresSaver(conn).setup()
        conn.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id uuid PRIMARY KEY, subject uuid NOT NULL, lease uuid,
            lease_until timestamptz, created_at timestamptz NOT NULL DEFAULT now()
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS requests (
            conversation_id uuid NOT NULL REFERENCES conversations(id),
            request_id uuid NOT NULL, PRIMARY KEY (conversation_id, request_id)
        )""")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS agent_unique_request ON requests(request_id)")
        conn.execute("GRANT USAGE ON SCHEMA ai_agent TO stockpilot_ai_runtime")
        conn.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA ai_agent TO stockpilot_ai_runtime")
        conn.execute("REVOKE INSERT, UPDATE, DELETE ON checkpoint_migrations FROM stockpilot_ai_runtime")
        conn.execute("REVOKE UPDATE, DELETE ON conversations, requests FROM stockpilot_ai_runtime")
        conn.execute("GRANT UPDATE (lease, lease_until) ON conversations TO stockpilot_ai_runtime")


class AgentStorage:
    def __init__(self, settings):
        self.settings = dict(settings)
        self.settings["options"] = "-c statement_timeout=1500 -c lock_timeout=350 -c search_path=ai_agent,pg_catalog"

    @contextmanager
    def checkpoint(self, data, subject):
        thread = data.conversation_id or uuid4()
        lease = uuid4()
        with psycopg.connect(**self.settings, autocommit=True, row_factory=dict_row, prepare_threshold=0) as conn:
            with conn.transaction():
                if not data.conversation_id:
                    conn.execute("INSERT INTO conversations (id, subject) VALUES (%s,%s)", (thread, subject))
                row = conn.execute("SELECT subject, lease_until > now() AS busy FROM conversations WHERE id=%s FOR UPDATE",
                                   (thread,)).fetchone()
                if not row or row["subject"] != subject:
                    raise AgentRejected(403)
                if row["busy"]:
                    raise AgentRejected(409)
                if conn.execute("SELECT count(*) AS n FROM requests WHERE conversation_id=%s", (thread,)).fetchone()["n"] >= 64:
                    raise AgentRejected(409)
                if not conn.execute("""INSERT INTO requests VALUES (%s,%s) ON CONFLICT DO NOTHING RETURNING request_id""",
                                    (thread, data.request_id)).fetchone():
                    raise AgentRejected(409)
                conn.execute("UPDATE conversations SET lease=%s, lease_until=now()+interval '60 seconds' WHERE id=%s",
                             (lease, thread))
            try:
                yield thread, PostgresSaver(conn)
            finally:
                conn.execute("UPDATE conversations SET lease=NULL, lease_until=NULL WHERE id=%s AND lease=%s",
                             (thread, lease))
