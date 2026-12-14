CREATE SCHEMA IF NOT EXISTS rag_security AUTHORIZATION stockpilot_business_owner;
REVOKE ALL ON SCHEMA rag_security FROM PUBLIC;
CREATE TABLE IF NOT EXISTS rag_security.tool_uses (
    grant_id uuid PRIMARY KEY,
    expires_at timestamptz NOT NULL,
    nonces uuid[] NOT NULL CHECK (cardinality(nonces) BETWEEN 1 AND 12)
);
ALTER TABLE rag_security.tool_uses OWNER TO stockpilot_business_owner;
CREATE INDEX IF NOT EXISTS ix_tool_uses_expiry ON rag_security.tool_uses (expires_at);
GRANT USAGE ON SCHEMA rag_security TO stockpilot_business_runtime;
GRANT SELECT ON rag_security.tool_uses TO stockpilot_business_runtime;
GRANT INSERT (grant_id, expires_at, nonces), UPDATE (nonces)
    ON rag_security.tool_uses TO stockpilot_business_runtime;
