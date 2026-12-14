"""Run only the synthetic Phase 3A.2.1 contract and tool qualification."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from statistics import median, quantiles
import sys
from time import monotonic, perf_counter, sleep, time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import jwt

from packages.contracts.answers_v2 import Answer, Question
from packages.contracts.tools_v1 import Offer, Resolve, TOOL_PATH
from packages.answer_service.fixture import FixtureAnswerService
from packages.answer_service.http import AnswerTransport, HttpAnswerService
from packages.interservice.delegation import ALGORITHM, Delegation, fingerprint, load_signing_key
from packages.interservice.tools import GRANT_TYPE, PROOF_TYPE, issue_grant, sign_call, verify_call, verify_grant
from contract_cases import cases as v1_cases, check_contract
from setup import EMPTY, HIDDEN, LOCATION, PACK, PRODUCT, VEHICLE

sys.path.insert(0, "/recipe")
from qualify import BUSINESS_URL, LOCAL_URL, commercial_state, http, isolation, login
from recipe import BUSINESS, CREDS, DENIED_USER, FIXTURE_USER, admin

OUT = Path("/evidence21")
KEY = load_signing_key(CREDS / "answer_private")
PROOF_KEY = load_signing_key(CREDS / "tool_private")
ALL = ("catalog.resolve.read", "catalog.packaging.read", "stock.available.read")
ROLE_PERMISSIONS = {
    "ADMIN": ("catalog.read", "catalog.write", "customers.read", "customers.write", "documents.manage",
              "imports.manage", "stocks.read", "stocks.write", "suppliers.manage", "users.manage"),
    "SALES_AGENT": ("catalog.read", "customers.read", "stocks.read"),
}


def web_identity():
    token = login(FIXTURE_USER, "fixture_user")
    claims = jwt.decode(token, options={"verify_signature": False})
    return token, UUID(claims["sub"]), UUID(claims["sid"])


def epoch(subject):
    with admin(BUSINESS) as db:
        role, enabled, version = db.execute("SELECT role,is_active,updated_at FROM users WHERE id=%s", (subject,)).fetchone()
    return fingerprint({"role": role, "active": enabled, "version": version.isoformat(),
                        "permissions": list(ROLE_PERMISSIONS[role]), "policy": "tools.v1"})


def grant_for(call, subject, sid, *, capabilities=ALL, budget=6):
    parent = Delegation(subject, sid, uuid4(), int(time()) + 19)
    token = issue_grant(KEY, PROOF_KEY.public_key(), parent, call.request_id, epoch(subject), capabilities, budget)
    return token, verify_grant(token, KEY.public_key(), PROOF_KEY.public_key())


def send(call, token, proof, route=TOOL_PATH):
    request = Request(BUSINESS_URL + route, data=call.model_dump_json().encode(), method="POST", headers={
        "Content-Type": "application/json", "X-Tool-Grant": token, "X-Tool-Proof": proof,
    })
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


def signed(key, typ, token, **updates):
    claims = jwt.decode(token, options={"verify_signature": False})
    return jwt.encode({**claims, **updates}, key, algorithm=ALGORITHM, headers={"typ": typ})


def case(call, subject, sid, **opts):
    token, grant = grant_for(call, subject, sid, **opts)
    return send(call, token, sign_call(PROOF_KEY, token, grant, call.model_dump(mode="json")))


def probe(token, origin, topics, reference="ECOLE-CAH-1", label="", location=LOCATION):
    request_id = uuid4()
    question = Question(request_id=request_id, question="Fournitures de recette", topics=topics,
                        lookup=Resolve(request_id=request_id, reference=reference, label=label),
                        packaging_id=PACK, location_id=location)
    status, result = http(origin + "/api/v2/ai/answers", question.model_dump(mode="json"), token=token)
    assert status == 200, ("answer_v2", status, result.get("detail"))
    response = Answer.model_validate(result)
    assert response.fixture and response.request_id == request_id
    return response


def parity(token):
    statuses = []
    for topics, reference, label, location, expected in (
        (("packaging","stock"), "ECOLE-CAH-1", "", LOCATION, "answered"),
        (("packaging","stock","returns"), "ECOLE-CAH-1", "", LOCATION, "partial"),
        (("stock",), None, "Cahier fictif", LOCATION, "needs_clarification"),
        (("stock",), "ECOLE-CAH-1", "", None, "needs_clarification"),
        (("stock",), "ECOLE-CAH-0", "", LOCATION, "insufficient_evidence"),
    ):
        pair = [probe(token, origin, topics, reference, label, location) for origin in (LOCAL_URL, BUSINESS_URL)]
        assert all(answer.status == expected for answer in pair), [answer.status for answer in pair]
        assert [(p.topic,p.status, [(f.amount,f.unit,f.revision) for f in p.evidence.facts]) for p in pair[0].parts] == [
                (p.topic,p.status, [(f.amount,f.unit,f.revision) for f in p.evidence.facts]) for p in pair[1].parts]
        if pair[0].clarification:
            assert pair[0].clarification.options == pair[1].clarification.options
            assert HIDDEN not in {opt.id for opt in pair[0].clarification.options}
        statuses.append(expected)
    return statuses


def full():
    web, subject, sid = web_identity()
    before = commercial_state()
    resolve = Resolve(request_id=uuid4(), reference="ECOLE-CAH-1")
    token, grant = grant_for(resolve, subject, sid)
    body = resolve.model_dump(mode="json")
    proof = sign_call(PROOF_KEY, token, grant, body)
    cases = {
        "valid_grant": send(resolve, token, proof)[0],
        "sequential_replay": send(resolve, token, proof)[0],
        "forged_grant": send(resolve, signed(PROOF_KEY, GRANT_TYPE, token), proof)[0],
        "wrong_audience": send(resolve, signed(KEY, GRANT_TYPE, token, aud="other"), proof)[0],
        "wrong_ai_key": send(resolve, token, signed(Ed25519PrivateKey.generate(), PROOF_TYPE, proof))[0],
        "changed_body": send(resolve.model_copy(update={"reference":"ECOLE-CAH-2"}), token, proof)[0],
        "changed_destination": send(resolve, token, proof, TOOL_PATH + "?alternate=1")[0],
        "changed_proof_destination": send(resolve, token, signed(PROOF_KEY, PROOF_TYPE, proof, htu="/other"))[0],
        "expired": send(resolve, signed(KEY, GRANT_TYPE, token, exp=int(time())-1), proof)[0],
    }
    assert cases == {"valid_grant":200,"sequential_replay":409,"forged_grant":401,"wrong_audience":401,
                     "wrong_ai_key":401,"changed_body":403,"changed_destination":403,"changed_proof_destination":401,
                     "expired":401}, cases
    denied = login(DENIED_USER, "denied_user")
    denied_user = UUID(jwt.decode(denied, options={"verify_signature":False})["sub"])
    token2 = signed(KEY, GRANT_TYPE, token, sub=str(denied_user))
    changed = grant.model_copy(update={"sub":denied_user})
    assert send(resolve, token2, sign_call(PROOF_KEY, token2, changed, body))[0] == 401
    assert case(resolve, subject, sid, capabilities=("catalog.packaging.read",))[0] == 403
    cases.update(impersonation=401, scope_widening=403)

    token, grant = grant_for(resolve, subject, sid, budget=2)
    same = sign_call(PROOF_KEY, token, grant, body)
    with ThreadPoolExecutor(max_workers=8) as pool:
        replay = sorted(pool.map(lambda _: send(resolve,token,same)[0], range(2)))
        budget = sorted(pool.map(lambda _: send(resolve,token,sign_call(PROOF_KEY,token,grant,body))[0], range(8)))
    assert replay == [200,409] and budget == [200]+[409]*7, (replay,budget)
    offer = Offer(request_id=uuid4(), product_id=PRODUCT, packaging_id=PACK, location_id=LOCATION)
    status, data = case(offer, subject, sid)
    from decimal import Decimal
    assert status == 200 and Decimal(data["stock"]["quantity"]["amount"]) == 25
    assert data["stock"]["whole_packs"] == 2 and Decimal(data["stock"]["remainder"]) == 1
    assert Decimal(case(offer.model_copy(update={"location_id":EMPTY}),subject,sid)[1]["stock"]["quantity"]["amount"]) == 0
    partial = case(offer, subject, sid, capabilities=("stock.available.read",))[1]
    assert partial["packaging_status"] == "unavailable" and partial["stock"]["whole_packs"] is None
    hidden = case(offer.model_copy(update={"product_id":HIDDEN}),subject,sid)[1]
    missing = case(offer.model_copy(update={"product_id":uuid4()}),subject,sid)[1]
    assert hidden["stock"] is missing["stock"] is hidden["packaging"] is missing["packaging"] is None
    results = parity(web)
    timings = []
    for _ in range(30):
        start = perf_counter()
        assert case(resolve, subject, sid)[0] == 200
        timings.append((perf_counter()-start)*1000)
    # Reject a previously valid grant after a change to the fixture role.
    token, grant = grant_for(offer, subject, sid)
    with admin(BUSINESS) as db:
        db.execute("UPDATE users SET role='SALES_AGENT' WHERE id=%s", (subject,))
    try:
        assert send(offer,token,sign_call(PROOF_KEY,token,grant,offer.model_dump(mode="json")))[0] == 403
        assert case(offer,subject,sid)[1]["stock"] is None
        assert case(offer.model_copy(update={"location_id":VEHICLE}),subject,sid)[1]["stock_status"] == "available"
    finally:
        with admin(BUSINESS) as db:
            db.execute("UPDATE users SET role='ADMIN' WHERE id=%s", (subject,))
    token, grant = grant_for(resolve, subject, sid)
    with admin(BUSINESS) as db:
        db.execute("UPDATE auth_sessions SET revoked=true WHERE id=%s", (sid,))
    assert send(resolve,token,sign_call(PROOF_KEY,token,grant,body))[0] == 401
    assert commercial_state() == before
    return {"security_http":cases, "concurrent_replay":replay, "concurrent_budget":budget, "epoch_changed":403,
            "revoked_session":401,"v2_parity_cases":results,"scope_hidden":True,"partial_scope":True,
            "zero_stock":True,"whole_packs":2,"remainder":"1","commercial_snapshot_unchanged":True,
            "tool_path_ms":{"n":len(timings),"median":median(timings),"p95":quantiles(timings,n=100,method="inclusive")[94]},
            "database_isolation":isolation()}


def replay_after_restart():
    _, subject, sid = web_identity()
    call = Resolve(request_id=uuid4(), reference="ECOLE-CAH-1")
    token, grant = grant_for(call, subject, sid)
    body = call.model_dump(mode="json")
    proof = sign_call(PROOF_KEY,token,grant,body)
    assert send(call,token,proof)[0] == 200
    (OUT/"restart-ready").write_text("ready")
    deadline = monotonic() + 12
    while monotonic() < deadline:
        if (OUT/"restart-done").exists():
            try:
                renewed_proof = signed(PROOF_KEY,PROOF_TYPE,proof,iat=int(time()),nbf=int(time()),
                                       exp=min(grant.exp,int(time())+5))
                status = send(call,token,renewed_proof)[0]
            except (OSError, URLError):
                sleep(.1)
                continue
            assert status == 409, status
            assert case(call,subject,sid)[0] == 200
            return {"replay_after_business_restart":status,"same_nonce_fresh_proof_window":True}
        sleep(.05)
    raise AssertionError("Redémarrage de la recette non observé à temps.")


def outage():
    web,_,_ = web_identity()
    assert probe(web,BUSINESS_URL,("stock",)).status == "degraded"
    assert probe(web,LOCAL_URL,("stock",)).status == "answered"
    assert http(BUSINESS_URL+"/api/v1/stock/balances",token=web)[0] == 200
    return {"http_adapter":"degraded","local_adapter":"answered","stock_http":200}


def compatibility():
    _, subject, sid = web_identity()
    transport = AnswerTransport("http://ai:8000", 1.5, 2)
    try:
        pairs = tuple(v1_cases())
        direct = check_contract(FixtureAnswerService(), pairs)
        remote = check_contract(HttpAnswerService(transport, KEY, subject, sid), pairs)
        assert direct == remote
    finally:
        transport.close()
    call = Resolve(request_id=uuid4(), reference="ECOLE-CAH-1")
    token, grant = grant_for(call, subject, sid)
    payload = call.model_dump(mode="json")
    proof = sign_call(PROOF_KEY, token, grant, payload)
    timings = []
    for _ in range(40):
        start = perf_counter()
        verify_call(token,proof,KEY.public_key(),PROOF_KEY.public_key(),call.request_id,payload)
        timings.append((perf_counter()-start)*1000)
    return {"v1_equivalent_cases":len(pairs),"local_verification_ms":{"n":len(timings),
            "median":median(timings),"p95":quantiles(timings,n=100,method="inclusive")[94]}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("full","restart","outage","compatibility"), default="full", nargs="?")
    mode = parser.parse_args().mode
    result = {"full":full,"restart":replay_after_restart,"outage":outage,"compatibility":compatibility}[mode]()
    (OUT/(mode+".json")).write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(mode,"qualified")
