"""Mesure Top-K cosinus sur tables temporaires et contrôle par référence FP64."""

import argparse
from array import array
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
from statistics import median
from struct import pack
import sys
from time import perf_counter

import psycopg
import torch


K = 10
SEED = 2101
QUERIES = 8
WARMUPS = 2
REPEATS = 5


def populate(cursor, vectors):
    rows, dimensions = vectors.shape
    cursor.execute(
        f"CREATE TEMP TABLE benchmark_vectors "
        f"(id integer, family smallint, embedding vector({dimensions})) ON COMMIT DROP"
    )
    with cursor.copy("COPY benchmark_vectors FROM STDIN (FORMAT binary)") as copy:
        copy.write(b"PGCOPY\n\xff\r\n\0" + pack("!ii", 0, 0))
        for item_id, vector in enumerate(vectors):
            coordinates = array("f", vector.tolist())
            if sys.byteorder == "little":
                coordinates.byteswap()
            header = pack("!hiiihihh", 3, 4, item_id, 2, item_id % 10,
                          4 + dimensions * 4, dimensions, 0)
            copy.write(header + coordinates.tobytes())
        copy.write(pack("!h", -1))
    cursor.execute("ANALYZE benchmark_vectors")
    assert cursor.execute("SELECT count(*) FROM benchmark_vectors").fetchone()[0] == rows


def percentile(times, percent):
    return sorted(times)[math.ceil(percent * len(times)) - 1]


def measure(cursor, vectors, queries, filtered):
    query = "SELECT id, embedding <=> %s::vector AS distance FROM benchmark_vectors"
    if filtered:
        query += " WHERE family = 3"
    query += " ORDER BY distance, id LIMIT %s"

    candidate_ids = torch.arange(len(vectors))
    if filtered:
        candidate_ids = candidate_ids[candidate_ids.remainder(10) == 3]
    candidates = vectors[candidate_ids].double()
    candidates = candidates / candidates.norm(dim=1, keepdim=True)
    distances = 1 - candidates @ torch.nn.functional.normalize(queries.double(), dim=1).T
    times = []
    max_error = 0.0
    plan = cursor.execute(
        "EXPLAIN (FORMAT JSON) " + query, (str(queries[0].tolist()), K)
    ).fetchone()[0][0]["Plan"]

    def contains_scan(node):
        return node["Node Type"] == "Seq Scan" or any(
            contains_scan(child) for child in node.get("Plans", [])
        )

    if not contains_scan(plan):
        raise ValueError("Le plan ne présente pas de parcours séquentiel")
    for i, vector in enumerate(queries):
        expected = torch.argsort(distances[:, i], stable=True)[:K]
        expected_ids = candidate_ids[expected].tolist()
        expected_distances = distances[expected, i].tolist()
        params = (str(vector.tolist()), K)
        for repetition in range(WARMUPS + REPEATS):
            start = perf_counter()
            actual = cursor.execute(query, params).fetchall()
            duration = (perf_counter() - start) * 1000
            if [item_id for item_id, _ in actual] != expected_ids:
                raise ValueError(f"Ordre Top-{K} différent de la référence, requête {i}")
            error = max(abs(row[1] - ref) for row, ref in zip(actual, expected_distances, strict=True))
            max_error = max(max_error, error)
            if error > 2e-6:
                raise ValueError(f"Écart cosinus hors tolérance, requête {i}")
            if repetition >= WARMUPS:
                times.append(duration)
    return {
        "metadata_filter": "family=3" if filtered else None,
        "candidates": len(candidate_ids),
        "samples": len(times),
        "p50_ms": round(median(times), 3),
        "p95_ms": round(percentile(times, .95), 3),
        "max_absolute_distance_error": max_error,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection", type=Path, required=True)
    args = parser.parse_args()
    connection = json.loads(args.connection.read_text(encoding="utf-8"))
    if not re.fullmatch(r"stockpilot-qual-phase21-[a-z0-9-]+-vector", connection["project"]):
        parser.error("Choisir vector-connection.json d'un projet de qualification")

    torch.set_num_threads(2)
    generator = torch.Generator().manual_seed(SEED)
    results = []
    with psycopg.connect(
        host="127.0.0.1", port=connection["port"], user="stockpilot_qual",
        password=connection["password"], dbname="stockpilot_restore", connect_timeout=4, autocommit=True,
    ) as conn, conn.cursor() as cursor:
        if cursor.execute("SELECT current_database(), current_user").fetchone() != (
            "stockpilot_restore", "stockpilot_qual"
        ):
            raise ValueError("Serveur de qualification requis")
        extension = cursor.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
        if extension is None:
            raise ValueError("Appliquer la migration pgvector sur la copie avant le benchmark")
        cursor.execute("SET statement_timeout = '90s'")
        cursor.execute("SET jit = off")
        for rows in (4000, 20000):
            for dimensions in (384, 768, 1024):
                vectors = torch.randn(rows, dimensions, generator=generator)
                queries = torch.randn(QUERIES, dimensions, generator=generator)
                with conn.transaction():
                    populate(cursor, vectors)
                    for filtered in (False, True):
                        results.append({
                            "rows": rows,
                            "dimensions": dimensions,
                            **measure(cursor, vectors, queries, filtered),
                        })
    print(json.dumps({
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "pgvector": extension[0],
        "torch": torch.__version__,
        "seed": SEED,
        "top_k": K,
        "queries_per_case": QUERIES,
        "warmups_per_query": WARMUPS,
        "repeats_per_query": REPEATS,
        "results": results,
    }, indent=2))


if __name__ == "__main__":
    main()
