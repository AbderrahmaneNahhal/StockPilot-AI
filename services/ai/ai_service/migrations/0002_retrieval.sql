SET LOCAL ROLE stockpilot_ai_owner;
CREATE SCHEMA IF NOT EXISTS ai_retrieval AUTHORIZATION stockpilot_ai_owner;
REVOKE ALL ON SCHEMA ai_retrieval FROM PUBLIC;

CREATE TABLE IF NOT EXISTS ai_retrieval.editions (
    collection text NOT NULL,
    version text NOT NULL,
    digest text NOT NULL,
    manifest jsonb NOT NULL,
    PRIMARY KEY (collection, version)
);
CREATE TABLE IF NOT EXISTS ai_retrieval.active (
    collection text PRIMARY KEY,
    version text NOT NULL,
    FOREIGN KEY (collection, version) REFERENCES ai_retrieval.editions
);
CREATE TABLE IF NOT EXISTS ai_retrieval.documents (
    collection text NOT NULL,
    key text NOT NULL,
    meta jsonb NOT NULL,
    original bytea NOT NULL,
    canonical text NOT NULL,
    PRIMARY KEY (collection, key)
);
CREATE TABLE IF NOT EXISTS ai_retrieval.edition_docs (
    collection text NOT NULL,
    version text NOT NULL,
    doc_key text NOT NULL,
    PRIMARY KEY (collection, version, doc_key),
    FOREIGN KEY (collection, version) REFERENCES ai_retrieval.editions,
    FOREIGN KEY (collection, doc_key) REFERENCES ai_retrieval.documents
);
CREATE TABLE IF NOT EXISTS ai_retrieval.fragments (
    collection text NOT NULL,
    doc_key text NOT NULL,
    id text NOT NULL,
    parent text,
    strategy text NOT NULL CHECK (strategy IN ('structural','sliding','parent-child','contextual')),
    anchor text NOT NULL,
    start_offset int NOT NULL CHECK (start_offset >= 0),
    end_offset int NOT NULL CHECK (end_offset > start_offset),
    excerpt text NOT NULL,
    rendered text NOT NULL,
    normalized text NOT NULL,
    passage_hash text NOT NULL,
    tokens int NOT NULL CHECK (tokens BETWEEN 1 AND 300),
    embedding public.vector(384),
    searchable tsvector GENERATED ALWAYS AS (to_tsvector('pg_catalog.simple', normalized)) STORED,
    PRIMARY KEY (collection, doc_key, id),
    FOREIGN KEY (collection, doc_key) REFERENCES ai_retrieval.documents,
    FOREIGN KEY (collection, doc_key, parent) REFERENCES ai_retrieval.fragments
);
CREATE INDEX IF NOT EXISTS ai_fragments_fts ON ai_retrieval.fragments USING gin (searchable);
CREATE INDEX IF NOT EXISTS ai_fragments_trgm ON ai_retrieval.fragments USING gin (normalized public.gin_trgm_ops);

GRANT USAGE ON SCHEMA ai_retrieval TO stockpilot_ai_runtime, stockpilot_ai_indexer;
GRANT SELECT ON ai_retrieval.active, ai_retrieval.edition_docs, ai_retrieval.fragments TO stockpilot_ai_runtime;
GRANT SELECT (collection, key, meta, canonical) ON ai_retrieval.documents TO stockpilot_ai_runtime;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA ai_retrieval TO stockpilot_ai_indexer;
GRANT UPDATE (version) ON ai_retrieval.active TO stockpilot_ai_indexer;
