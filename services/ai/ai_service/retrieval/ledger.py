"""External deny ledger. Keep it independent of PostgreSQL snapshots."""

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
from uuid import UUID

from ai_service.retrieval.corpus import read_bounded


class LedgerUnavailable(Exception):
    pass


@dataclass(frozen=True)
class Denials:
    serial: int
    documents: frozenset[str]
    sessions: frozenset[str]


class Revocations:
    def __init__(self, directory: Path, identity: str):
        self.directory = directory
        self.identity = identity

    def state(self):
        try:
            state = json.loads(read_bounded(self.directory / "revocations.json", 1024 * 1024))
            if set(state) != {"id", "events"} or state["id"] != self.identity or not isinstance(state["events"], list):
                raise ValueError
            denials = {"document": set(), "session": set()}
            for serial, entry in enumerate(state["events"], 1):
                if set(entry) != {"serial", "kind", "key"} or entry["serial"] != serial:
                    raise ValueError
                key = entry["key"]
                if not isinstance(key, str) or not 1 <= len(key) <= 160:
                    raise ValueError
                if entry["kind"] == "session":
                    UUID(key)
                denials[entry["kind"]].add(key)
            return state
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise LedgerUnavailable() from error

    @contextmanager
    def read(self):
        try:
            lock = (self.directory / "revocations.lock").open("rb")
        except OSError as error:
            raise LedgerUnavailable() from error
        with lock:
            fcntl.flock(lock, fcntl.LOCK_SH)
            state = self.state()
            rows = state["events"]
            yield Denials(len(rows), frozenset(r["key"] for r in rows if r["kind"] == "document"),
                          frozenset(r["key"] for r in rows if r["kind"] == "session"))

    def append(self, kind, key):
        if kind not in {"document", "session"} or not isinstance(key, str) or not 1 <= len(key) <= 160:
            raise ValueError("Révocation invalide.")
        if kind == "session":
            UUID(key)
        with (self.directory / "revocations.lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = self.state()
            if any(e["kind"] == kind and e["key"] == key for e in data["events"]):
                return
            data["events"].append({"serial": len(data["events"]) + 1, "kind": kind, "key": key})
            temporary = self.directory / "revocations.pending"
            with temporary.open("w", encoding="utf8") as stream:
                json.dump(data, stream)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.directory / "revocations.json")
            descriptor = os.open(self.directory, os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
