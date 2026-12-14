"""Phase 3A.0 paired load experiment on the isolated synthetic recipe."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
from threading import Event, Thread, local
from time import monotonic, sleep, time_ns
from urllib.parse import urlencode

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from observe import OUT, emit


DB = "stockpilot_phase3a0_test"
URL = f"postgresql+psycopg://phase3a0@postgres/{DB}"
FIXTURE_USER = "phase3a0.fixture.admin"
FIXTURE_PASSWORD = "Fictitious Phase 3A.0 fixture only"
PATH = "/api/v1"
QUERIES = (
    ("stylo bille bleu Alm éa", "QA23-SBL"),
    ("ورق أبيض A5 148x210 mm 80g", "QA23-P82"),
    ("cahier petits carreaux 96 pages A4", "QA23-N96P"),
    ("stilo noir Alm éa", "QA23-SNR"),
    ("équerre transparente 20 cm Rivola", "QA23-EQ20"),
    ("gomme bicolore", "QA23-G2"),
)
ORDER = ("ADBC", "BCAD", "CDAB")
STOCK_PER_BLOCK = 100
STOCK_PERIOD = .055
CLIENT = local()


def checked_session():
    if os.environ.get("APP_ENV") != "test" or os.environ.get("DATABASE_URL") != URL:
        raise RuntimeError("Connexion réservée au PostgreSQL éphémère Phase 3A.0.")
    engine = create_engine(URL, hide_parameters=True, connect_args={"connect_timeout": 3})
    with Session(engine) as session:
        if session.execute(text("SELECT current_database(), current_user")).one() != (DB, "phase3a0"):
            raise RuntimeError("Identité PostgreSQL inattendue.")
    return engine


def seed(engine):
    from alembic import command
    from alembic.config import Config
    from app.modules.auth.models import User
    from app.modules.auth.security import hash_password
    from app.modules.catalog.intelligent_search import E5_SPACE, LocalEncoder
    from app.modules.catalog.models import Product
    from app.modules.catalog.vector_search import VectorStore
    from app.modules.catalog.vector_sources import text_sources
    from app.modules.stocks.models import StockBalance, StockLocation
    from benchmark_retrieval import index_catalog
    import matching_fixtures
    from scripts import phase2c1_recipe as recipe

    command.upgrade(Config("/app/alembic.ini"), "head")
    with engine.begin() as conn:
        for role in recipe.USERS:
            conn.execute(text(f"""DO $$ BEGIN CREATE ROLE phase2c1_{role} LOGIN;
                EXCEPTION WHEN duplicate_object THEN NULL; END $$"""))
        conn.execute(text(f"REVOKE ALL ON DATABASE {DB} FROM PUBLIC"))
        conn.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
        recipe.IA_DB = DB
        recipe.grants(conn.connection.driver_connection, DB)

    matching_fixtures.ISOLATED_DATABASES.add(DB)
    _, catalogue, _ = matching_fixtures.load_manifest(matching_fixtures.CORPUS)
    with Session(engine) as session, session.begin():
        matching_fixtures.seed(session, catalogue)
        location = StockLocation(code="P3A0", name="Dépôt fictif 3A.0", type="WAREHOUSE")
        session.add_all([location, User(username=FIXTURE_USER, display_name="Opérateur fictif 3A.0", role="ADMIN",
                                        password_hash=hash_password(FIXTURE_PASSWORD))])
        session.flush()
        products = session.scalars(select(Product.id).order_by(Product.id)).all()
        session.add_all(StockBalance(product_id=product, location_id=location.id, saleable=20, initialized=True)
                        for product in products)
        encoder = LocalEncoder("http://catalog-encoder:9079", timeout=8)
        index = index_catalog(VectorStore(session), E5_SPACE, products, lambda product: text_sources(session, product),
                              lambda values: encoder.text(values, query=False))
    print(json.dumps({"database": DB, "stock_rows": len(products), "index": index}), flush=True)


def request(method, path, *, bearer=None, trace=None, body=None, content_type=None):
    handle = getattr(CLIENT, "handle", None)
    if handle is not None and monotonic() - CLIENT.last > 2:
        handle.close()
        handle = None
    if handle is None:
        handle = CLIENT.handle = HTTPConnection("backend", 8000, timeout=6)
    headers = {}
    if bearer:
        headers["Authorization"] = "Bearer " + bearer
    if trace:
        headers["X-Phase3A0-Trace"] = trace
    if content_type:
        headers["Content-Type"] = content_type
    t = time_ns()
    try:
        handle.request(method, PATH + path, body, headers)
        response = handle.getresponse()
        payload = response.read()
        return {"http": response.status, "t": t, "ended": time_ns()}, json.loads(payload)
    except (OSError, HTTPException, ValueError) as exc:
        handle.close()
        return {"http": 0, "error": type(exc).__name__, "t": t, "ended": time_ns()}, {}
    finally:
        CLIENT.last = monotonic()


def login():
    stats, answer = request("POST", "/auth/login", body=json.dumps({"username": FIXTURE_USER, "password": FIXTURE_PASSWORD}),
                            content_type="application/json")
    if stats["http"] != 200:
        raise RuntimeError(f"Connexion fictive refusée ({stats['http']}).")
    return answer["access_token"]


def search(token, key, index):
    phrase, expected = QUERIES[index % len(QUERIES)]
    row, body = request("GET", "/products/intelligent-search?" + urlencode({"q": phrase}), bearer=token, trace=key)
    candidates = body.get("candidates", [])
    return {**row, "trace": key, "query_id": index % len(QUERIES), "expected": expected,
            "ranked": [item["sku"] for item in candidates], "state": body.get("state"),
            "semantic": any("dense" in item.get("retrieval", {}) for item in candidates),
            "fallback": body.get("fallback")}


def upload(token, block, index):
    name = f"{block}-{index:02d}.pdf"
    source = "fictif-test-ar-scan.pdf" if index % 2 else "fictif-test-fr-scan.pdf"
    pdf = (Path("/fixtures") / source).read_bytes() + f"\n% synthetic workload {name}\n".encode()
    body = (f'--fixture\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            "Content-Type: application/pdf\r\n\r\n").encode() + pdf + b"\r\n--fixture--\r\n"
    row, data = request("POST", "/documents", bearer=token, body=body, content_type="multipart/form-data; boundary=fixture")
    if row["http"] != 202:
        raise RuntimeError(f"Admission OCR fictive {name} inattendue ({row['http']}, {row.get('error', '')}).")
    return data["id"]


def document_events(engine, block):
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(text("""
            SELECT d.filename, d.status, a.status AS attempt_status,
                (extract(epoch FROM a.started_at)*1000000000)::bigint AS t,
                (extract(epoch FROM a.finished_at)*1000000000)::bigint AS ended
            FROM documents d LEFT JOIN document_attempts a ON a.document_id=d.id
            WHERE d.filename LIKE :prefix ORDER BY d.filename, a.number
        """), {"prefix": block + "-%"}).mappings()]


def drain(engine, block):
    deadline = monotonic() + 135
    while monotonic() < deadline:
        events = document_events(engine, block)
        if events and all(row["status"] in ("REVIEW", "FAILED") for row in events):
            if any(row["status"] != "REVIEW" for row in events):
                raise RuntimeError("Une pièce fictive n’a pas atteint la revue.")
            return events
        sleep(.25)
    raise RuntimeError("File OCR fictive non drainée.")


def sample_database(engine, stop, block):
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        while not stop.is_set():
            counts = [list(row) for row in conn.execute(text("""
                SELECT usename, state, wait_event_type, count(*)
                FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid()
                GROUP BY usename, state, wait_event_type ORDER BY 1,2,3
            """))]
            counters = dict(conn.execute(text("""
                SELECT xact_commit, xact_rollback, blks_read, blks_hit, temp_bytes, deadlocks
                FROM pg_stat_database WHERE datname=current_database()
            """)).mappings().one())
            emit("postgres.activity", {"block": block, "t": time_ns(), "sessions": counts, **counters})
            stop.wait(.5)


def stock(token, key, due):
    row, _ = request("GET", "/stock/balances?page_size=20", bearer=token, trace=key)
    return {**row, "trace": key, "scheduled": due}


def continuous_search(token, label, worker, stop):
    result = []
    while not stop.is_set():
        index = len(result)
        result.append(search(token, f"{label}.e{worker}.{index:03d}", index + worker))
    return result


def mixed(engine, token, label, mode):
    has_ocr = mode in "BD"
    has_e5 = mode in "CD"
    stop = Event()
    sampler = Thread(target=sample_database, args=(engine, stop, label), daemon=True)
    sampler.start()
    if has_ocr:
        for item in range(3):
            upload(token, label, item)
        deadline = monotonic() + 12
        while not any(row["status"] == "PROCESSING" for row in document_events(engine, label)):
            if monotonic() >= deadline:
                raise RuntimeError("Recouvrement OCR initial non observé.")
            sleep(.025)
    try:
        with ThreadPoolExecutor(max_workers=16) as pool:
            searches = [pool.submit(continuous_search, token, label, i, stop) for i in range(4)] if has_e5 else []
            start = time_ns() + 30_000_000
            stocks = []
            for i in range(STOCK_PER_BLOCK):
                due = start + int(i * STOCK_PERIOD * 1_000_000_000)
                sleep(max(0, (due - time_ns()) / 1_000_000_000))
                stocks.append(pool.submit(stock, token, f"{label}.s{i:03d}", due))
                if has_ocr and i == 45:
                    extra = pool.submit(upload, token, label, 3)
            rows = [item.result() for item in stocks]
            stop.set()
            e5_rows = [row for item in searches for row in item.result()]
            if has_ocr:
                extra.result()
    finally:
        stop.set()
        sampler.join(timeout=3)
    return {"block": label, "mode": mode, "stock": rows, "search": e5_rows,
            "ocr": drain(engine, label) if has_ocr else []}


def hot(token, run, concurrency, count, block):
    label = f"{run}.hot{concurrency}.{block}"
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        return list(pool.map(lambda index: search(token, f"{label}.{index:03d}", index), range(count)))


def load(engine, run):
    token = login()
    warm = [search(token, f"{run}.warm.{i:02d}", i) for i in range(12)]
    if not all(item["semantic"] for item in warm):
        raise RuntimeError("Chauffe incomplète, des recherches éligibles ne retournent pas de preuve.")
    blocks = []
    for i, modes in enumerate(ORDER):
        for mode in modes:
            block = mixed(engine, token, f"{run}.{i}.{mode}", mode)
            blocks.append(block)
            print(run, i, mode, sum(row["semantic"] for row in block["search"]),
                  "OCR", len(block["ocr"]), flush=True)
    raw = {"mixed": blocks, "hot": {str(n): [hot(token, run, n, 100, i) for i in range(3)] for n in (1, 2, 4)}}
    with (OUT / f"{run}.campaign.json").open("x", encoding="utf-8") as stream:
        json.dump(raw, stream, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("seed", "before", "after", "deferred"))
    args = parser.parse_args()
    engine = checked_session()
    if args.stage == "seed":
        seed(engine)
    else:
        load(engine, args.stage)
