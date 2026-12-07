\set ON_ERROR_STOP on
-- Sur une COPIE PostgreSQL : reconstruit les index du schéma public.
REINDEX SCHEMA public;
BEGIN;
CREATE EXTENSION amcheck;
SELECT count(*) AS heap_findings
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
CROSS JOIN LATERAL verify_heapam(c.oid, check_toast => true)
WHERE n.nspname = 'public' AND c.relkind = 'r';
SELECT count(*) AS btree_indexes_checked FROM (
  SELECT bt_index_check(c.oid, true) FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  JOIN pg_am a ON a.oid = c.relam
  WHERE n.nspname = 'public' AND c.relkind = 'i' AND a.amname = 'btree'
) checks;
ROLLBACK;
SELECT count(*) AS invalid_indexes
FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND NOT i.indisvalid;
