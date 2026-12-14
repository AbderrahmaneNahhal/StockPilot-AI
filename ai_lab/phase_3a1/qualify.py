"""Exercise the actual private HTTP and PostgreSQL boundaries on synthetic fixtures."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata, util
import json
from math import ceil
from pathlib import Path
from time import monotonic, perf_counter, sleep, time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import jwt
import psycopg
from psycopg import sql

from contract_cases import cases, check_contract
from packages.answer_service.fixture import FIXTURE_QUESTION, FIXTURE_SCOPE, FixtureAnswerService
from packages.answer_service.http import ANSWER_PATH, AnswerTransport, HttpAnswerService
from packages.contracts.v1 import AnswerQuestion, AnswerRequest, AnswerResponse
from packages.interservice.delegation import (ALGORITHM, ANSWER, TOOL_READ, TYPE, InvalidToken,
                                              issue, load_signing_key, load_verification_key, verify)
from recipe import AI_DATABASE, AI_MIGRATOR, AI_ROLE, BUSINESS, BUSINESS_ROLE, CREDS, DENIED_USER, FIXTURE_USER
from recipe import admin, connect_as, read


AI_URL = "http://ai:8000"
BUSINESS_URL = "http://business:8000"
LOCAL_URL = "http://business-local:8000"
OUT = Path("/evidence")
COMMERCIAL = ("products", "product_packagings", "customers", "suppliers", "stock_balances",
              "stock_operations", "stock_movements", "stock_reservations")


def http(url, body=None, *, token=None, request_id=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if request_id:
        headers["X-Request-ID"] = str(request_id)
    request = Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


def login(user, secret):
    status, answer = http(BUSINESS_URL + "/api/v1/auth/login", {"username": user, "password": read(secret)})
    assert status == 200, ("fixture login", status)
    return answer["access_token"]


def commercial_state():
    with admin(BUSINESS) as conn:
        return {name: list(conn.execute(sql.SQL("""
            SELECT count(*), md5(coalesce(string_agg(t::text, E'\n' ORDER BY t::text), ''))
            FROM public.{} t
        """).format(sql.Identifier(name))).fetchone()) for name in COMMERCIAL}


def isolation():
    rejected = []
    for role, key, database in ((AI_ROLE, "ai_db", BUSINESS), (AI_MIGRATOR, "ai_migrator", BUSINESS),
                                (BUSINESS_ROLE, "business_db", AI_DATABASE)):
        try:
            with connect_as(database, role, key):
                raise AssertionError(f"Cross-database connection succeeded for {role}.")
        except psycopg.OperationalError as error:
            assert "permission denied for database" in str(error)
            rejected.append({"role": role, "target": database, "denied": True})

    with connect_as(AI_DATABASE, AI_ROLE, "ai_db") as conn:
        identity = conn.execute("SELECT current_database(), current_user").fetchone()
        rights = list(conn.execute("""
            SELECT has_schema_privilege(current_user, 'ai_security', 'CREATE'),
                   has_table_privilege(current_user, 'ai_security.used_delegations', 'UPDATE,DELETE,TRUNCATE'),
                   has_column_privilege(current_user, 'ai_security.used_delegations', 'expires_at', 'SELECT'),
                   has_schema_privilege(current_user, 'public', 'USAGE')
        """).fetchone())
        assert identity == (AI_DATABASE, AI_ROLE) and rights == [False] * 4
        assert conn.execute("SELECT version FROM ai_security.schema_revision").fetchone() == (1,)
    with admin(AI_DATABASE) as conn:
        role = conn.execute("SELECT rolcanlogin, rolsuper FROM pg_roles WHERE rolname='stockpilot_ai_owner'").fetchone()
        vector_enabled = conn.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='vector')").fetchone()[0]
        tables = conn.execute("""
            SELECT table_schema || '.' || table_name FROM information_schema.tables
            WHERE table_schema IN ('ai_security', 'public') AND table_type='BASE TABLE' ORDER BY 1
        """).fetchall()
    assert role == (False, False)
    assert not vector_enabled
    assert tables == [("ai_security.schema_revision",), ("ai_security.used_delegations",)]
    return {"rejected_connections": rejected, "ai_identity": identity, "ai_owner_no_login": True,
            "runtime_cannot_create_update_delete_read_expiry_or_use_public_schema": True,
            "ai_tables": [name for name, in tables], "ai_pgvector_installed": vector_enabled}


def security(key, actor, session):
    request = AnswerRequest(request_id=uuid4(), scope=FIXTURE_SCOPE, question=FIXTURE_QUESTION)
    body = request.model_dump(mode="json")
    token = issue(key, ANSWER, actor, session, request.request_id, body)
    claims = jwt.decode(token, options={"verify_signature": False})
    now = int(time())

    def modified(**changes):
        return jwt.encode({**claims, **changes}, key, algorithm=ALGORITHM, headers={"typ": TYPE})

    def call(value, data=body, rid=request.request_id):
        return http(AI_URL + ANSWER_PATH, data, token=value, request_id=rid)[0]

    tool_key = load_signing_key(CREDS / "tool_private")
    tool_token = issue(tool_key, TOOL_READ, actor, session, request.request_id, body)
    signed_wrong = jwt.encode(claims, Ed25519PrivateKey.generate(), algorithm=ALGORITHM, headers={"typ": TYPE})
    cases_to_try = (
        ("missing", None, 401), ("expired", modified(iat=now-25, nbf=now-25, exp=now-5), 401),
        ("wrong_audience", modified(aud="stockpilot-business-read"), 401), ("wrong_issuer", modified(iss="stockpilot-ai"), 401),
        ("wrong_scope", modified(scope="tools:read"), 403), ("wrong_purpose", modified(purpose="tool_read"), 403),
        ("invalid_subject", modified(sub="fake"), 401), ("invalid_signature", signed_wrong, 401),
        ("tool_profile_on_answer", tool_token, 401), ("excessive_ttl", modified(exp=now+100), 401),
        ("wrong_type", jwt.encode(claims, key, algorithm=ALGORITHM, headers={"typ": "JWT"}), 401),
        ("wrong_algorithm", jwt.encode(claims, b"x" * 32, algorithm="HS256", headers={"typ": TYPE}), 401),
    )
    results = {}
    for name, value, expected in cases_to_try:
        code = call(value)
        assert code == expected, (name, code)
        results[name] = code
    results["changed_request_id"] = call(token, rid=uuid4())
    results["changed_question"] = call(token, data={**body, "question": "Autre question fictive"})
    results["extra_field"] = call(token, data={**body, "unexpected": "fixture"})
    assert results["changed_request_id"] == results["changed_question"] == 403 and results["extra_field"] == 422
    altered_scope = request.model_copy(update={"scope": FIXTURE_SCOPE.model_copy(update={"corpus_id": "unapproved"})})
    invalid_body = altered_scope.model_dump(mode="json")
    invalid_scope = issue(key, ANSWER, actor, session, request.request_id, invalid_body)
    results["unapproved_corpus"] = call(invalid_scope, data=invalid_body)
    assert results["unapproved_corpus"] == 403
    with ThreadPoolExecutor(max_workers=2) as pool:
        results["concurrent_replay"] = sorted(pool.map(call, (token, token)))
    assert results["concurrent_replay"] == [200, 409]
    with admin(AI_DATABASE) as conn:
        count = conn.execute("SELECT count(*) FROM ai_security.used_delegations WHERE jti=%s", (claims["jti"],)).fetchone()[0]
    assert count == 1
    try:
        verify(token, load_verification_key(CREDS / "tool_public"), TOOL_READ, request.request_id, body)
        raise AssertionError("Forward delegation accepted in the reverse profile.")
    except InvalidToken:
        pass
    actor_verified = verify(tool_token, load_verification_key(CREDS / "tool_public"), TOOL_READ, request.request_id, body)
    assert actor_verified.subject == actor and actor_verified.session == session
    return {**results, "durable_replay_rows": count, "both_directions_scoped": True}


def metrics(values):
    vals = sorted(values)
    return {"n": len(vals), **{f"p{p}_ms": vals[ceil(p / 100 * len(vals)) - 1] for p in (50, 95, 99)}}


def training_free_benchmark(local, remote):
    def paired(i):
        req = AnswerRequest(request_id=uuid4(), scope=FIXTURE_SCOPE, question=FIXTURE_QUESTION)
        adapters = (("in_process", local), ("http", remote))
        if i % 2:
            adapters = tuple(reversed(adapters))
        durations, answers = {}, {}
        for name, adapter in adapters:
            start = perf_counter()
            answers[name] = adapter.answer(req)
            durations[name] = (perf_counter() - start) * 1000
        assert answers["in_process"] == answers["http"] and answers["http"].status == "answered"
        return durations

    for index in range(12):
        paired(index)
    rows = [paired(index) for index in range(120)]
    return {**{name: metrics([row[name] for row in rows]) for name in ("in_process", "http")},
            "paired_delta": metrics([row["http"] - row["in_process"] for row in rows]),
            "warmup_pairs": 12, "identical_answers": len(rows), "rows_ms": rows}


def gateway(token, data, origin=BUSINESS_URL):
    return http(origin + "/api/v1/ai/answers", data.model_dump(mode="json"), token=token)


def saturation(key, actor, session, web_token):
    """Hold the two admitted calls at their own synthetic replay table."""
    def direct_call():
        req = AnswerRequest(request_id=uuid4(), scope=FIXTURE_SCOPE, question=FIXTURE_QUESTION)
        body = req.model_dump(mode="json")
        return http(AI_URL + ANSWER_PATH, body, token=issue(key, ANSWER, actor, session, req.request_id, body),
                    request_id=req.request_id)[0]

    with admin(AI_DATABASE) as lock, admin(AI_DATABASE, autocommit=True) as observer, ThreadPoolExecutor(max_workers=2) as pool:
        lock.execute("LOCK TABLE ai_security.used_delegations IN ACCESS EXCLUSIVE MODE")
        try:
            clients = [pool.submit(direct_call) for _ in range(2)]
            deadline = monotonic() + .25
            blocked = 0
            while blocked < 2 and monotonic() < deadline:
                blocked = observer.execute("""
                    SELECT count(*) FROM pg_stat_activity
                    WHERE datname = current_database() AND usename = %s AND wait_event_type = 'Lock'
                    """, (AI_ROLE,)).fetchone()[0]
                if blocked < 2:
                    sleep(.004)
            assert blocked == 2, "La sonde de saturation n’a pas occupé les deux places."
            refused = direct_call()
            business = http(BUSINESS_URL + "/api/v1/stock/balances", token=web_token)[0]
        finally:
            lock.rollback()
        admitted = [client.result() for client in clients]
    assert refused == 429 and business == 200 and all(code in (200, 503) for code in admitted)
    return {"occupied_slots": blocked, "third_ai_request_http": refused, "business_stock_http": business,
            "admitted_requests_http": admitted}


def full():
    initial = commercial_state()
    token = login(FIXTURE_USER, "fixture_user")
    denied = login(DENIED_USER, "denied_user")
    key = load_signing_key(CREDS / "answer_private")
    actor, session = uuid4(), uuid4()
    transport = AnswerTransport(AI_URL, timeout=1.5, concurrency=2)
    local, remote = FixtureAnswerService(), HttpAnswerService(transport, key, actor, session)
    try:
        samples = list(cases())
        assert check_contract(local, samples) == check_contract(remote, samples)
        sample = AnswerQuestion(request_id=uuid4(), question=FIXTURE_QUESTION)
        gateway_cases = {"missing_bearer": gateway(None, sample)[0], "no_permission": gateway(denied, sample)[0]}
        assert gateway_cases == {"missing_bearer": 401, "no_permission": 403}
        a, via = gateway(token, sample)
        b, inline = gateway(token, sample, LOCAL_URL)
        assert (a, b) == (200, 200) and via == inline and via["status"] == "answered" and via["fixture"]
        gateway_cases.update({"same_http_and_in_process_answer": True, "stock": http(BUSINESS_URL + "/api/v1/stock/balances", token=token)[0]})
        assert gateway_cases["stock"] == 200
        security_results = security(key, actor, session)
        timings = training_free_benchmark(local, remote)
        security_results["saturation"] = saturation(key, actor, session, token)
    finally:
        transport.close()
    after = commercial_state()
    assert initial == after
    forbidden = ("torch", "transformers", "numpy", "tensorflow", "langgraph", "mcp", "app")
    assert all(util.find_spec(name) is None for name in forbidden)
    return {"contract_cases": [name for name, _, _ in samples], "gateway": gateway_cases, "security": security_results,
            "databases": isolation(), "commercial_state_before": initial, "commercial_state_after": after,
            "control_image_imports_absent": forbidden, "locked_packages": sorted((d.metadata["Name"], d.version)
                                                                                 for d in metadata.distributions()),
            "timings": timings}


def failure():
    token = login(FIXTURE_USER, "fixture_user")
    sample = AnswerQuestion(request_id=uuid4(), question=FIXTURE_QUESTION)
    code, result = gateway(token, sample)
    ready = http(BUSINESS_URL + "/api/v1/ready")[0]
    stock = http(BUSINESS_URL + "/api/v1/stock/balances", token=token)[0]
    local_code, local = gateway(token, sample, LOCAL_URL)
    assert code == ready == stock == local_code == 200
    assert result["status"] == "degraded" and result["reason"]["code"] in ("service_unavailable", "timeout")
    assert local["status"] == "answered"
    return {"gateway": result["status"], "reason": result["reason"]["code"], "business_ready_http": ready,
            "business_stock_http": stock, "in_process": local["status"], "commercial_state": commercial_state()}


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--failure", action="store_true")
    stopped = arg.parse_args().failure
    name, evidence = ("outage.json", failure()) if stopped else ("qualification.json", full())
    (OUT / name).write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    if not stopped:
        for label, model in (("request", AnswerRequest), ("response", AnswerResponse)):
            (OUT / f"schema-{label}.json").write_text(json.dumps(model.model_json_schema(), indent=2) + "\n", encoding="utf8")
    print(name, "qualified")
