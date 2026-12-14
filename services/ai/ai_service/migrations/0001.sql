SET LOCAL ROLE stockpilot_ai_owner;
CREATE SCHEMA IF NOT EXISTS ai_security AUTHORIZATION stockpilot_ai_owner;
REVOKE ALL ON SCHEMA ai_security FROM PUBLIC;
GRANT USAGE ON SCHEMA ai_security TO stockpilot_ai_runtime;

CREATE TABLE IF NOT EXISTS ai_security.schema_revision (
    version integer PRIMARY KEY CHECK (version = 1)
);
INSERT INTO ai_security.schema_revision VALUES (1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS ai_security.used_delegations (
    jti uuid PRIMARY KEY,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS used_delegations_expiry ON ai_security.used_delegations (expires_at);
GRANT SELECT ON ai_security.schema_revision TO stockpilot_ai_runtime;
GRANT INSERT (jti, expires_at), SELECT (jti) ON ai_security.used_delegations TO stockpilot_ai_runtime;
