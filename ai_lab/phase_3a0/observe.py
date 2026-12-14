"""Recipe-only timing and resource probes. Telemetry excludes bodies and SQL text."""

from contextvars import ContextVar
from functools import wraps
import json
import os
from pathlib import Path
import secrets
import sys
from threading import Thread
from time import perf_counter_ns, sleep, time_ns


ACTIVE = ContextVar("phase3a0_request", default=None)
OUT = Path("/output")
CGROUP = Path("/sys/fs/cgroup")


def emit(name, row):
    payload = (json.dumps(row, separators=(",", ":")) + "\n").encode()
    fd = os.open(OUT / f"{name}.jsonl", os.O_APPEND | os.O_WRONLY | os.O_CREAT, 0o600)
    try:
        os.write(fd, payload)
    finally:
        os.close(fd)


def sample(service):
    files = ("cpu.stat", "cpu.max", "memory.current", "memory.peak", "memory.max",
             "memory.events", "pids.current", "pids.max", "io.stat")
    started = time_ns()
    while True:
        row = {name: (CGROUP / name).read_text().strip() for name in files if (CGROUP / name).is_file()}
        row.update(t=time_ns(), started=started, threads=len(list(Path("/proc/self/task").iterdir())))
        emit(f"{service}.resources", row)
        sleep(.5)


def ms(delta):
    return round(delta / 1_000_000, 6)


def api():
    import uvicorn
    from sqlalchemy import event
    from app.db.session import get_engine
    from app.modules.catalog import intelligent_search as search
    from app.db.schema import main as check_schema

    os.environ["JWT_SECRET"] = secrets.token_urlsafe(64)
    from app.main import app

    check_schema()
    engine = get_engine()
    queue_get = engine.pool._pool.get

    def timed_get(*args, **kwargs):
        begin = perf_counter_ns()
        try:
            return queue_get(*args, **kwargs)
        finally:
            if (row := ACTIVE.get()) is not None:
                row["pool_wait_ms"] += ms(perf_counter_ns() - begin)

    engine.pool._pool.get = timed_get

    @event.listens_for(engine, "checkout")
    def checkout(_connection, record, _proxy):
        if (row := ACTIVE.get()) is not None:
            record.info["phase3a0_owner"] = row
            row["checkouts"] += 1
            row["held"] += 1
            record.info["phase3a0_checkout"] = perf_counter_ns()

    @event.listens_for(engine, "checkin")
    def checkin(_connection, record):
        row = record.info.pop("phase3a0_owner", None)
        if row is not None:
            row["held"] -= 1
            row["held_ms"] += ms(perf_counter_ns() - record.info.pop("phase3a0_checkout"))

    @event.listens_for(engine, "begin")
    def begin(connection):
        if (row := ACTIVE.get()) is not None:
            connection.info["phase3a0_tx"] = (row, perf_counter_ns())

    @event.listens_for(engine, "commit")
    @event.listens_for(engine, "rollback")
    def end(connection):
        previous = connection.info.pop("phase3a0_tx", None)
        if previous:
            row, started = previous
            row["transactions"] += 1
            row["tx_ms"] += ms(perf_counter_ns() - started)

    @event.listens_for(engine, "before_cursor_execute")
    def sql_begin(_conn, _cursor, _statement, _values, context, _executemany):
        if ACTIVE.get() is not None:
            context.phase3a0_time = perf_counter_ns()

    @event.listens_for(engine, "after_cursor_execute")
    def sql_end(_conn, _cursor, _statement, _values, context, _executemany):
        if (row := ACTIVE.get()) is not None:
            row["sql_count"] += 1
            row["sql_ms"] += ms(perf_counter_ns() - context.phase3a0_time)

    def measured(operation, field, *, encoder=False):
        @wraps(operation)
        def timed(*args, **kwargs):
            row = ACTIVE.get()
            if row is None:
                return operation(*args, **kwargs)
            begin = perf_counter_ns()
            if encoder:
                row["held_at_e5"] = row["held"]
                row["e5_started"] = time_ns()
            try:
                return operation(*args, **kwargs)
            finally:
                row[field] += ms(perf_counter_ns() - begin)
                if encoder:
                    row["e5_ended"] = time_ns()
                    row["held_after_e5"] = row["held"]

        return timed

    search.LocalEncoder.text = measured(search.LocalEncoder.text, "e5_ms", encoder=True)
    search.merge_candidates = measured(search.merge_candidates, "fusion_ms")
    run = os.environ["PHASE3A0_RUN"]

    async def observed(scope, receive, send):
        key = dict(scope.get("headers", ())).get(b"x-phase3a0-trace")
        if scope["type"] != "http" or key is None:
            await app(scope, receive, send)
            return
        row = dict.fromkeys(("pool_wait_ms", "held_ms", "tx_ms", "sql_ms", "e5_ms", "fusion_ms",
                             "held", "checkouts", "transactions", "sql_count"), 0)
        row.update(trace=key.decode("ascii"), t=time_ns())
        scope_token = ACTIVE.set(row)
        try:
            await app(scope, receive, send)
        finally:
            ACTIVE.reset(scope_token)
            row["ended"] = time_ns()
            emit(f"{run}.api", row)

    Thread(target=sample, args=("api",), daemon=True).start()
    uvicorn.run(observed, host="0.0.0.0", port=8000, access_log=False)


def encoder():
    from fetch_retrieval_models import ASSETS, REGISTRY, verify
    import serve_retrieval_encoder as sidecar

    if not all(verify(ASSETS / "e5" / name, *lock) for name, lock in REGISTRY["e5"]["files"].items()):
        raise RuntimeError("E5 ne correspond pas au verrou 2B.")

    class TimedEncoder(sidecar.Encoder):
        def text(self, values, *, query):
            started = time_ns()
            try:
                return super().text(values, query=query)
            finally:
                emit("encoder.compute", {"t": started, "ended": time_ns(), "batch": len(values), "query": query})

    server = sidecar.ThreadingHTTPServer

    def instrumented_server(address, handler):
        class TimedHandler(handler):
            def do_POST(self):
                self.started = time_ns()
                super().do_POST()

            def reply(self, status, body):
                if hasattr(self, "started"):
                    emit("encoder.http", {"t": self.started, "ended": time_ns(), "status": status})
                super().reply(status, body)

        return server(address, TimedHandler)

    sidecar.Encoder = TimedEncoder
    sidecar.ThreadingHTTPServer = instrumented_server
    Thread(target=sample, args=("encoder",), daemon=True).start()
    sidecar.serve()


def worker():
    from app.modules.documents.worker import main

    Thread(target=sample, args=("ocr",), daemon=True).start()
    main()


if __name__ == "__main__":
    {"api": api, "encoder": encoder, "worker": worker}[sys.argv[1]]()
