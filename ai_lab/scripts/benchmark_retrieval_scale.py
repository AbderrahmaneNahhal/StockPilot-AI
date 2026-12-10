"""Measure exact pgvector mechanics on an isolated synthetic test catalogue."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from statistics import median
from threading import Barrier, Event, Thread
from time import perf_counter
from urllib.request import urlopen
from uuid import uuid4

import psycopg
from psycopg import sql
import torch

from benchmark_retrieval import write
from matching_fixtures import isolated_url

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
from vector_exact import percentile, populate


DATABASE = "stockpilot_documents_regression_test"
DSN = isolated_url(DATABASE).replace("+psycopg", "", 1)
SIZES = (100, 1000, 4000, 10000, 20000)
DIMS = (384, 768, 1024)


def connect():
    connection = psycopg.connect(DSN, autocommit=True, connect_timeout=4, options="-c statement_timeout=15000 -c jit=off")
    if connection.execute("SELECT current_database()").fetchone()[0] != DATABASE:
        connection.close()
        raise ValueError("Serveur de test isolé requis.")
    return connection


def test_query(table, vectors, params, filtered):
    where = sql.SQL("WHERE family = 3") if filtered else sql.SQL("")
    statement = sql.SQL("SELECT id, embedding <=> %s::vector AS distance FROM {} {} ORDER BY distance, id LIMIT 10").format(table, where)
    ids = torch.arange(len(vectors))
    if filtered:
        ids = ids[ids.remainder(10) == 3]
    unit = torch.nn.functional.normalize(vectors[ids].double())
    expected = ids[torch.argsort(unit @ torch.nn.functional.normalize(params[0].double(), dim=0), descending=True)[:10]].tolist()
    query_values = [str(row.tolist()) for row in params]

    def worker(barrier):
        with connect() as connection:
            actual = connection.execute(statement, (query_values[0],)).fetchall()
            if [row[0] for row in actual] != expected:
                barrier.abort()
                raise ValueError("Top-10 PostgreSQL différent du calcul cosinus FP64.")
            barrier.wait(timeout=30)
            durations = []
            for vector in query_values * 3:
                started = perf_counter()
                connection.execute(statement, (vector,)).fetchall()
                durations.append((perf_counter() - started) * 1000)
            return durations

    profiles = []
    for concurrent in (1, 4):
        started = perf_counter()
        barrier = Barrier(concurrent)
        with ThreadPoolExecutor(max_workers=concurrent) as executor:
            tasks = [executor.submit(worker, barrier) for _ in range(concurrent)]
            values = [sample for task in tasks for sample in task.result()]
        profiles.append({"workers": concurrent, "filtered": filtered, "samples": len(values), "p50_ms": median(values),
                         "p95_ms": percentile(values, .95), "wall_seconds_with_connections": perf_counter() - started,
                         "fp64_top10_agrees": True})
    return profiles


def health(stop, outcomes):
    while not stop.is_set():
        try:
            with urlopen("http://127.0.0.1:8000/api/v1/ready", timeout=3) as response:
                outcomes.append(response.status)
        except OSError:
            outcomes.append(None)
        stop.wait(2)


def run(output):
    torch.set_num_threads(2)
    rng = torch.Generator().manual_seed(20261208)
    schema = "qa_phase2b_perf_" + uuid4().hex[:12]
    stop, readiness = Event(), []
    thread = Thread(target=health, args=(stop, readiness), daemon=True)
    thread.start()
    rows = []
    try:
        with connect() as connection:
            extension = connection.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
            connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                for dimensions in DIMS:
                    for size in SIZES:
                        table = sql.Identifier(schema, f"vectors_{dimensions}_{size}")
                        generation = perf_counter()
                        vectors = torch.randn(size, dimensions, generator=rng)
                        queries = torch.randn(6, dimensions, generator=rng)
                        generator_ms = (perf_counter() - generation) * 1000
                        build = perf_counter()
                        with connection.transaction(), connection.cursor() as cursor:
                            populate(cursor, vectors)
                            cursor.execute(sql.SQL("CREATE UNLOGGED TABLE {} AS TABLE pg_temp.benchmark_vectors").format(table))
                        connection.execute(sql.SQL("ANALYZE {}").format(table))
                        build_ms = (perf_counter() - build) * 1000
                        size_bytes, index_bytes = connection.execute(
                            "SELECT pg_total_relation_size(%s::regclass), pg_indexes_size(%s::regclass)",
                            (f"{schema}.vectors_{dimensions}_{size}", f"{schema}.vectors_{dimensions}_{size}"),
                        ).fetchone()
                        profiles = [row for filtered in (False, True) for row in test_query(table, vectors, queries, filtered)]
                        rows.append({"products": size, "dimensions": dimensions, "bytes": size_bytes, "index_bytes": index_bytes,
                                     "random_generation_ms": generator_ms, "copy_build_ms": build_ms, "profiles": profiles})
                        print(size, dimensions, "measured", flush=True)
            finally:
                connection.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
    finally:
        stop.set()
        thread.join(timeout=4)
    write(output, {"origin": "synthetic_gaussian_vectors", "pgvector": extension, "profiles": rows,
                   "main_api_readiness": {"samples": len(readiness), "http_200": readiness.count(200), "unavailable": readiness.count(None)}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
