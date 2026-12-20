"""PostgreSQL projections. Network inference runs outside SQL transactions."""

from dataclasses import dataclass
import json
import re

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ai_service.retrieval.chunking import project
from ai_service.retrieval.corpus import Manifest, checksum, lexical, parse
from ai_service.retrieval.encoder import IDENTITY
from packages.interservice.delegation import fingerprint


def vector(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


class Publisher:
    def __init__(self, connections, encoder):
        self.connections = connections
        self.encoder = encoder

    def publish(self, manifest, documents, *, technical_only=True):
        manifest = Manifest.model_validate(manifest.model_dump())
        if manifest.approval.state != "approved" or technical_only and manifest.purpose != "technical":
            raise ValueError("Publication refusée avant approbation du lot exact.")
        if tuple(doc.meta for doc in documents) != manifest.documents or any(
            parse(doc.meta, doc.original) != doc for doc in documents
        ):
            raise ValueError("Le manifeste et les documents divergent.")
        digest = fingerprint({"manifest": manifest.model_dump(mode="json"), "encoder": IDENTITY, "projection": "3a22-v1"})
        params = manifest.collection, manifest.version
        with self.connections() as db:
            previous = db.execute("SELECT digest FROM ai_retrieval.editions WHERE collection=%s AND version=%s", params).fetchone()
        if previous:
            if previous[0] != digest:
                raise ValueError("Édition immuable.")
            with self.connections() as db:
                db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (manifest.collection,))
                self.activate(db, params)
            return False
        # Build and validate all four projections before acquiring an edition lock.
        prepared = []
        for doc in documents:
            chunks = project(doc, self.encoder)
            searchable = [chunk for chunk in chunks if chunk.strategy != "parent-child" or chunk.parent]
            embeddings = self.encoder.embed([chunk.rendered for chunk in searchable], "passage")
            by_id = dict(zip((chunk.id for chunk in searchable), embeddings, strict=True))
            prepared.append((doc, chunks, by_id))
        with self.connections() as db:
            db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (manifest.collection,))
            created = db.execute("""
                INSERT INTO ai_retrieval.editions VALUES (%s,%s,%s,%s)
                ON CONFLICT DO NOTHING RETURNING digest
            """, (*params, digest, Jsonb(manifest.model_dump(mode="json")))).fetchone()
            if not created:
                actual = db.execute("SELECT digest FROM ai_retrieval.editions WHERE collection=%s AND version=%s", params).fetchone()
                if actual != (digest,):
                    raise ValueError("Édition immuable.")
            else:
                for doc, chunks, by_id in prepared:
                    meta = doc.meta.model_dump(mode="json")
                    saved = db.execute("""
                        INSERT INTO ai_retrieval.documents VALUES (%s,%s,%s,%s,%s)
                        ON CONFLICT DO NOTHING RETURNING key
                    """, (manifest.collection, doc.meta.key, Jsonb(meta), doc.original, doc.canonical)).fetchone()
                    if not saved:
                        existing = db.execute("""
                            SELECT meta FROM ai_retrieval.documents WHERE collection=%s AND key=%s
                        """, (manifest.collection, doc.meta.key)).fetchone()
                        if existing != (meta,):
                            raise ValueError("Révision immuable.")
                    db.execute("INSERT INTO ai_retrieval.edition_docs VALUES (%s,%s,%s)", (*params, doc.meta.key))
                    with db.cursor() as cursor:
                        cursor.executemany("""
                            INSERT INTO ai_retrieval.fragments
                            (collection, doc_key, id, parent, strategy, anchor, start_offset, end_offset,
                             excerpt, rendered, normalized, passage_hash, tokens, embedding)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::public.vector)
                            ON CONFLICT DO NOTHING
                        """, [(manifest.collection, item.source_key, item.id, item.parent, item.strategy,
                               item.anchor, item.start, item.end, item.excerpt, item.rendered, item.normalized,
                               checksum(lexical(item.excerpt).encode()), item.tokens,
                               vector(by_id[item.id]) if item.id in by_id else None) for item in chunks])
            self.activate(db, params)
        return bool(created)

    @staticmethod
    def activate(db, params):
        db.execute("""
            INSERT INTO ai_retrieval.active VALUES (%s,%s)
            ON CONFLICT(collection) DO UPDATE SET version=excluded.version
        """, params)


@dataclass(frozen=True)
class Context:
    collection: str
    role: str
    family: str
    channel: str
    session: str
    expires_at: int


ELIGIBILITY = """
    SELECT d.collection, d.key, d.meta, editions.version
    FROM ai_retrieval.active a
    JOIN ai_retrieval.edition_docs editions USING (collection, version)
    JOIN ai_retrieval.documents d ON d.collection = editions.collection AND d.key = editions.doc_key
    WHERE d.collection=%(collection)s AND d.meta->>'family'=%(family)s
      AND (d.meta->'audience') ? %(role)s
      AND ((d.meta->'channels') ? %(channel)s OR (d.meta->'channels') ? 'all')
      AND d.meta->>'lifecycle'='active' AND (d.meta->>'valid_from')::timestamptz <= statement_timestamp()
      AND ((d.meta->>'valid_until') IS NULL OR (d.meta->>'valid_until')::timestamptz > statement_timestamp())
      AND NOT (d.key = ANY(%(denied)s::text[]))
"""

LEXICAL_SCORE = """
    ts_rank_cd(f.searchable, plainto_tsquery('pg_catalog.simple',%(query)s)) +
    public.similarity(f.normalized,%(query)s)
"""
LEXICAL_MATCH = """
    (f.searchable @@ plainto_tsquery('pg_catalog.simple',%(query)s) OR f.normalized OPERATOR(public.%%) %(query)s)
    AND (cardinality(%(literals)s::text[]) = 0 OR EXISTS (
        SELECT 1 FROM regexp_matches(f.normalized,'[[:alnum:]_]+(?:[-./][[:alnum:]_]+)*','g') AS word
        WHERE word[1] = ANY(%(literals)s::text[])
    ))
"""
DENSE_SCORE = "1 - (f.embedding OPERATOR(public.<=>) %(embedding)s::public.vector)"


class Store:
    def __init__(self, **settings):
        self.settings = settings

    def connect(self):
        return psycopg.connect(**self.settings, row_factory=dict_row)

    @staticmethod
    def bindings(context, denied):
        return {"collection": context.collection, "family": context.family, "role": context.role,
                "channel": context.channel, "denied": list(denied)}

    def rank(self, context, denied, strategy, question, *, embedding=None):
        normalized = lexical(question)
        if not normalized:
            return []
        literals = [word for word in re.findall(r"\w+(?:[-./]\w+)*", normalized) if any(c.isdecimal() for c in word)]
        fields = {**self.bindings(context, denied), "query": normalized, "strategy": strategy, "literals": literals,
                  "embedding": vector(embedding) if embedding is not None else None}
        score, match = (LEXICAL_SCORE, LEXICAL_MATCH) if embedding is None else (
            DENSE_SCORE, f"f.embedding IS NOT NULL AND {DENSE_SCORE} >= 0.65")
        sql = f"""
            WITH eligible AS MATERIALIZED ({ELIGIBILITY}), hits AS (
                SELECT f.collection, f.doc_key, coalesce(f.parent,f.id) AS evidence,
                       f.id AS matched, {score} AS score
                FROM eligible e JOIN ai_retrieval.fragments f ON (f.collection,f.doc_key)=(e.collection,e.key)
                WHERE f.strategy=%(strategy)s AND (f.strategy!='parent-child' OR f.parent IS NOT NULL)
                AND ({match})
            ), deduplicated AS (
                SELECT h.matched, h.score, c.*, e.version, e.meta,
                       row_number() OVER (PARTITION BY c.doc_key,c.passage_hash
                                          ORDER BY h.score DESC,c.id,h.matched) AS copy
                FROM hits h JOIN ai_retrieval.fragments c ON (c.collection,c.doc_key,c.id)=(h.collection,h.doc_key,h.evidence)
                JOIN eligible e ON (e.collection,e.key)=(c.collection,c.doc_key)
            )
            SELECT id, doc_key, matched, version, meta, anchor, start_offset, end_offset, excerpt, rendered,
                   passage_hash, tokens, score FROM deduplicated WHERE copy = 1
            ORDER BY score DESC, id LIMIT 20
        """
        with self.connect() as db:
            db.execute("SET LOCAL pg_trgm.similarity_threshold = 0.3")
            return db.execute(sql, fields).fetchall()

    def recheck(self, context, denied, rows):
        with self.connect() as db:
            valid = db.execute(f"""
                WITH eligible AS MATERIALIZED ({ELIGIBILITY})
                SELECT f.id, e.version, e.key, e.meta FROM eligible e
                JOIN ai_retrieval.documents d ON (d.collection,d.key)=(e.collection,e.key)
                LEFT JOIN ai_retrieval.fragments f ON (f.collection,f.doc_key)=(e.collection,e.key)
                  AND f.id=ANY(%(ids)s::text[])
                  AND substring(d.canonical FROM f.start_offset + 1 FOR f.end_offset - f.start_offset) = f.excerpt
            """, {**self.bindings(context, denied), "ids": [row["id"] for row in rows]}).fetchall()
        matches = {(row["id"], row["version"]) for row in valid if row["id"] is not None}
        confirmed = {row["id"] for row in rows if (row["id"], row["version"]) in matches}
        return confirmed, {row["key"]: row["meta"] for row in valid}

    def policy_rows(self, context, denied, ids):
        """Resolve exact fragments and currently eligible policy metadata in one snapshot."""
        with self.connect() as db:
            return db.execute(f"""
                WITH eligible AS MATERIALIZED ({ELIGIBILITY})
                SELECT e.key, e.version, e.meta, d.canonical, f.id, f.anchor,
                       f.start_offset, f.end_offset, f.excerpt
                FROM eligible e
                JOIN ai_retrieval.documents d ON (d.collection,d.key)=(e.collection,e.key)
                LEFT JOIN ai_retrieval.fragments f ON (f.collection,f.doc_key)=(e.collection,e.key)
                  AND f.id=ANY(%(ids)s::text[])
                  AND substring(d.canonical FROM f.start_offset + 1 FOR f.end_offset - f.start_offset) = f.excerpt
            """, {**self.bindings(context, denied), "ids": list(ids)}).fetchall()
