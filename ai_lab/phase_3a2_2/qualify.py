"""Technical qualification only. The approval drafts are never mounted here."""

import argparse
from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
from itertools import product
import json
from pathlib import Path
import sys
from time import time
from uuid import uuid4

import psycopg

from ai_service.retrieval.chunking import STRATEGIES, project
from ai_service.retrieval.corpus import Approval, Document, Manifest, canonicalize, checksum, parse
from ai_service.retrieval.encoder import E5, IDENTITY
from ai_service.retrieval.ledger import Revocations
from ai_service.retrieval.service import Lookup, RETRIEVAL, Retrieval, RetrievalForbidden
from ai_service.retrieval.store import Context, Publisher, Store
from packages.interservice.delegation import ANSWER, issue, load_signing_key

sys.path.insert(0, "/recipe")
from qualify import AI_URL, BUSINESS_URL, commercial_state, http, login
from recipe import AI_DATABASE, AI_MIGRATOR, AI_ROLE, BUSINESS, BUSINESS_ROLE, CREDS, FIXTURE_USER, admin, connect_as

EVIDENCE = Path("/evidence")
ROUTE = AI_URL + "/internal/v1/retrieval"
LEDGER = Revocations(Path("/ledger"), "stockpilot-phase3a22-technical")
KEY = load_signing_key(CREDS / "answer_private")
CLIENT = E5("http://encoder:9079", timeout=4)
STORE = Store(host="postgres", dbname=AI_DATABASE, user=AI_ROLE, password=(CREDS/"ai_db").read_text().strip(),
              options="-c statement_timeout=650 -c search_path=pg_catalog", connect_timeout=2)
PUBLISHER = Publisher(lambda: connect_as(AI_DATABASE, "stockpilot_ai_indexer", "indexer"), CLIENT)
FAMILY = "cahiers-fictifs"
ROLES = ("admin", "stock", "commercial", "client")
STATES = ("active", "future", "expired", "superseded", "revoked")


def fixture(source, body, *, life="active", restricted=False, language="fr", revision="v1", exceptions=None):
    start = "2099-01-01T00:00:00Z" if life == "future" else "2000-01-01T00:00:00Z"
    raw = body.encode()
    meta = Document(source=source, revision=revision, family=FAMILY, lineage=source, translation_group=source,
                    authority="autorite-technique", authoritative=True, language=language, kind="returns",
                    audience=("admin","stock") if restricted else ("admin","stock","commercial"),
                    channels=("all",), valid_from=start, valid_until="2001-01-01T00:00:00Z" if life == "expired" else None,
                    lifecycle=life if life in {"superseded", "revoked"} else "active", provenance="template_generated",
                    original_sha256=checksum(raw), canonical_sha256=checksum(canonicalize(raw).encode()),
                    exceptions=exceptions or {})
    return parse(meta, raw)


def package(collection, edition, docs, *, approve=True):
    manifest = Manifest(collection=collection, version=edition, purpose="technical",
                        approval=Approval(state="draft"), documents=tuple(doc.meta for doc in docs))
    if not approve:
        return manifest
    return manifest.model_copy(update={"approval": Approval(state="approved", reviewer="fixture technique",
                               reviewed_at=datetime(2026, 1, 1, tzinfo=timezone.utc), payload_sha256=manifest.digest())})


def request(collection, query, *, role="admin", strategy="structural", mode="hybrid", k=60, policy="none"):
    return Lookup(request_id=uuid4(), collection=collection, role=role, family=FAMILY,
                  query=query, strategy=strategy, mode=mode, k=k, reservation=policy)


def send(data, *, sid=None, profile=RETRIEVAL, transmitted=None):
    token = issue(KEY, profile, uuid4(), sid or uuid4(), data.request_id, data.model_dump(mode="json"))
    return http(ROUTE, (transmitted or data).model_dump(mode="json"), token=token, request_id=data.request_id)


def candidate_docs():
    pairs = {}
    entries = []
    for index, (access, state) in enumerate(product(("open","restricted"), STATES), 10):
        key, literal = f"{access}-{state}", f"FICTIF-{index}"
        body = (f"## clause | Règle fictive\r\n\r\n{literal} Cahier دفتر dafter, retour sous 12 jours sur preuve.\r\n"
                f"\r\n## exception | Exception\r\n\r\n{literal} Si le cahier est ouvert, le retour est exclu.\r\n")
        entries.append(fixture(key, body, life=state, restricted=access == "restricted",
                               language="mix", exceptions={"exception":"clause"}))
        pairs[access,state] = (key,literal)
    return tuple(entries), pairs


def offsets_and_limits():
    long = fixture("long-arabic", "## clause | دَفْتَر révision\n\n" +
                   ("دَفْتَر مربعات ٩٦ مع فقرة Darija bghit cahier FICTIF-12. " * 100) +
                   "\n\n## table | وحدات\n\n| Ref | Unité |\n|---|---|\n" +
                   "".join(f"| FICTIF-{k} | ١٢ قطعة |\n" for k in range(40)), language="mix")
    rows = project(long, CLIENT)
    counts = Counter(row.strategy for row in rows)
    assert set(counts) == set(STRATEGIES) and all(n > 2 for n in counts.values())
    index = {row.id: row for row in rows}
    for row in rows:
        assert row.excerpt == long.canonical[row.start:row.end] and CLIENT.count(row.rendered) == row.tokens
        assert row.tokens <= (120 if row.parent else 240 if row.strategy == "sliding" else 300)
        if row.parent:
            parent = index[row.parent]
            assert parent.start <= row.start < row.end <= parent.end
        if row.anchor == "table":
            assert "| Ref | Unité |" in row.rendered
            assert all(line.startswith("|") and line.endswith("|") for line in row.excerpt.splitlines())
    return dict(counts)


def invariants(collection, docs):
    manifest = package(collection, "v1", docs)
    try:
        PUBLISHER.publish(package(collection, "v1", docs, approve=False), docs)
    except ValueError:
        pass
    else:
        raise AssertionError("draft activated")
    assert PUBLISHER.publish(manifest, docs) and not PUBLISHER.publish(manifest, docs)
    modified = fixture(docs[0].meta.source, "## clause | Conflit immuable\n\nRévision remplacée à tort.\n")
    fresh = fixture("pre-insert", "## clause | Provisoire\n\nDocument jamais publié.\n")
    try:
        PUBLISHER.publish(package(collection, "failed", (fresh, modified)), (fresh, modified))
    except ValueError:
        pass
    else:
        raise AssertionError("immutable revision overwritten")
    with admin(AI_DATABASE) as db:
        assert db.execute("SELECT version FROM ai_retrieval.active WHERE collection=%s",(collection,)).fetchone()==("v1",)
        assert not db.execute("SELECT 1 FROM ai_retrieval.editions WHERE collection=%s AND version='failed'",
                              (collection,)).fetchone()
        assert not db.execute("SELECT 1 FROM ai_retrieval.documents WHERE collection=%s AND key=%s",
                              (collection,fresh.meta.key)).fetchone()
        dimensions = db.execute("""SELECT DISTINCT public.vector_dims(embedding) FROM ai_retrieval.fragments
                                   WHERE collection=%s AND embedding IS NOT NULL""",(collection,)).fetchall()
        assert dimensions == [(384,)]


def matrix(collection, pairs):
    outcome = Counter()
    for role, visibility, state, mode in product(ROLES, ("open", "restricted"), STATES, ("lexical", "dense", "hybrid")):
        source, literal = pairs[visibility,state]
        body = request(collection, f"{literal} cahier retour si le cahier est ouvert", role=role, mode=mode)
        status, result = send(body)
        if role == "client":
            assert status == 403, (role, state, mode, status)
            outcome["profile_refused"] += 1
            continue
        assert status == 200 and not result["fallback"], (visibility, state, mode, status)
        actual = {row["source"] for row in result["ranked"] + result["passages"]}
        for observed in actual:
            assert observed in {"open-active", "restricted-active"}, (mode, observed)
        authorized = state == "active" and (visibility == "open" or role != "commercial")
        if not authorized:
            assert source not in actual
            outcome["target_excluded"] += 1
        else:
            if mode == "lexical":
                assert source in actual, (role, visibility)
            outcome["target_eligible"] += 1
        assert all(count <= 20 for count in result["branch_counts"].values())
        assert len(result["passages"]) <= 6 and result["tokens"] <= 1400
    return dict(outcome)


def revalidate(collection, docs):
    data = request(collection, "FICTIF-10 cahier ouvert et retour", mode="lexical")
    session = str(uuid4())
    context = Context(collection, "admin", FAMILY, "all", session, int(time())+30)
    engine = Retrieval(STORE, CLIENT, LEDGER)
    alternative = fixture("next-edition", "## clause | Nouvelle édition\n\nFICTIF-10 Cahier et retour.\n")
    assert PUBLISHER.publish(package(collection, "v2", (alternative,)), (alternative,))
    assert engine.run(context, data)["passages"][0]["source"] == "next-edition"
    # Return to the older edition and revoke during the interval after ranking.
    assert not PUBLISHER.publish(package(collection, "v1", docs), docs)
    for kind, key, target in (
        ("document", f"{collection}/open-active@v1", context),
        ("session", session, context),
    ):
        try:
            engine.run(target, data, before_return=lambda: LEDGER.append(kind,key))
        except RetrievalForbidden:
            pass
        else:
            raise AssertionError("changed rights accepted")
    assert not PUBLISHER.publish(package(collection, "v2", (alternative,)), (alternative,))
    assert not PUBLISHER.publish(package(collection, "v1", docs), docs)
    assert not engine.run(replace(context, session=str(uuid4())), data)["passages"]
    return {"source_revoked_between_retrieval_and_return":True,"session_revoked_between_retrieval_and_return":True,
            "revocation_survives_pointer_rollback":True}


def full():
    initial = commercial_state()
    collection = "technical-" + uuid4().hex[:10]
    docs,pairs = candidate_docs()
    counts = offsets_and_limits()
    invariants(collection,docs)
    observed = matrix(collection,pairs)
    data = request(collection, "FICTIF-10 cahier retour si le cahier est ouvert")
    assert send(data, profile=ANSWER)[0] == 401
    assert send(data, transmitted=data.model_copy(update={"role":"commercial"}))[0] == 403
    examples = []
    for strategy, k, reserve in zip(STRATEGIES, (10,30,60,60), ("none","limited","adaptive","none"), strict=True):
        status, result = send(request(collection, data.query, strategy=strategy,k=k,policy=reserve))
        assert status == 200 and result["passages"], (strategy,status)
        restricted = dict((doc.meta.source,doc) for doc in docs)
        for row in result["passages"]:
            doc = restricted[row["source"]]
            assert row["excerpt"] == doc.canonical[row["start"]:row["end"]]
        examples.append({"strategy":strategy,"k":k,"reservation":reserve,"branches":result["branch_counts"],
                         "champions":result["champions"],"tokens":result["tokens"]})
    # A fallback collection is isolated from the revocation tests.
    fallback = "technical-" + uuid4().hex[:10]
    assert PUBLISHER.publish(package(fallback,"v1",(docs[0],)), (docs[0],))
    rights = revalidate(collection, docs)
    for role,key,database in ((AI_ROLE,"ai_db",BUSINESS),(AI_MIGRATOR,"ai_migrator",BUSINESS),
                              (BUSINESS_ROLE,"business_db",AI_DATABASE),("stockpilot_ai_indexer","indexer",BUSINESS)):
        try:
            with connect_as(database,role,key):
                raise AssertionError("cross-database login")
        except psycopg.OperationalError as error:
            assert "permission denied for database" in str(error)
    with connect_as(AI_DATABASE, AI_ROLE,"ai_db") as db:
        assert db.execute("""SELECT has_table_privilege('ai_retrieval.fragments','INSERT'),
                            has_column_privilege('ai_retrieval.documents','original','SELECT')""").fetchone()==(False,False)
    assert initial == commercial_state()
    return {"projection_fragments_long_fixture":counts,"technical_matrix":observed,
            "two_invalid_admissions_refused":True,"publication_idempotent":True,"failed_publication_atomic":True,
            "hybrid_cases":examples,"rights":rights,"database_connection_refusals":4,"fixture_data_unchanged":True,
            "identity":IDENTITY,"fallback_collection":fallback}


def fallback():
    collection = json.loads((EVIDENCE/"technical.json").read_text())["fallback_collection"]
    status, result = send(request(collection, "FICTIF-10 cahier retour"))
    assert status == 200 and result["fallback"] == "e5_unavailable" and result["passages"]
    assert set(result["branch_counts"]) == {"lexical"}
    return {"http":status,"fallback":result["fallback"],"lexical_passages":len(result["passages"])}


def outage():
    token = login(FIXTURE_USER, "fixture_user")
    code, _ = http(BUSINESS_URL+"/api/v1/stock/balances",token=token)
    assert code == 200
    return {"business_stock_http":code}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("technical","fallback","outage"), default="technical", nargs="?")
    mode = parser.parse_args().mode
    result = {"technical":full,"fallback":fallback,"outage":outage}[mode]()
    (EVIDENCE/(mode+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(mode, "qualified")
