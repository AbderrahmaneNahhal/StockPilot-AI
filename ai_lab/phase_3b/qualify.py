"""Targeted HTTP qualification against the 3B recipe, split across real restarts."""
from pathlib import Path
from uuid import uuid4
import json
import sys
from time import monotonic
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from packages.contracts.agent_v4 import AgentAnswer, AgentQuestion
from ai_service.agent import graph

sys.path.insert(0, "/recipe")
from recipe import AI_DATABASE, BUSINESS, DENIED_USER, FIXTURE_USER, admin, read

ROOT = Path("/evidence")
URL = "http://business:8000/api/v1/ai/agent/answers"


def login(user, secret):
    request = Request("http://business:8000/api/v1/auth/login",
                      data=json.dumps({"username": user, "password": read(secret)}).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=5) as response:
        return json.load(response)["access_token"]


def http(url, *, token, body):
    request = Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {token}"})
    start = monotonic()
    try:
        with urlopen(request, timeout=25) as response:
            return response.status, json.load(response), round((monotonic() - start) * 1000, 2)
    except HTTPError as error:
        with error:
            return error.code, json.load(error), round((monotonic() - start) * 1000, 2)


def fact(answer, topic):
    if answer.result:
        for part in answer.result.parts:
            if part.topic == topic and part.evidence.facts:
                return part.evidence.facts[0].amount
    return None


def citations(answer):
    return tuple(p for part in answer.result.parts for p in part.evidence.passages) if answer.result else ()


def ask(token, question, *, conversation=None, choice=None, expected=200, request_id=None):
    body = AgentQuestion(request_id=request_id or uuid4(), question=question, conversation_id=conversation, choice_id=choice)
    status, raw, elapsed = http(URL, token=token, body=body.model_dump(mode="json"))
    assert status == expected, (question, status, raw.get("detail"))
    if status != 200:
        return None, {"http": status, "elapsed_ms": elapsed}
    answer = AgentAnswer.model_validate(raw)
    assert answer.request_id == body.request_id and answer.route_mode == "rules"
    assert answer.steps <= 20 and answer.tool_calls <= 3
    if conversation:
        assert answer.conversation_id == conversation
    return answer, {"http": status, "elapsed_ms": elapsed, "answer": answer.model_dump(mode="json")}


def save(name, result):
    (ROOT / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8")


def commercial_state():
    with admin(BUSINESS) as db:
        return (
            db.execute("SELECT id, sku, is_active FROM products ORDER BY id").fetchall(),
            db.execute("SELECT id, product_id, factor FROM product_packagings ORDER BY id").fetchall(),
            db.execute("SELECT product_id, location_id, saleable, reserved FROM stock_balances ORDER BY product_id, location_id").fetchall(),
            db.execute("SELECT count(*) FROM stock_movements").fetchone(),
            db.execute("SELECT count(*) FROM stock_reservations").fetchone(),
        )


def initial():
    token, other = login(FIXTURE_USER, "fixture_user"), login(DENIED_USER, "denied_user")
    results = {}
    before = commercial_state()
    direct, results["direct"] = ask(token, "Stock ECOLE-STY-1 au Camion ?")
    assert direct.status == "answered" and fact(direct, "stock") == 75
    multi, results["multi_tools"] = ask(token, "Ch7al kayn f stock, 3 cartons dyal ECOLE-STY-1 ?")
    assert multi.status == "answered" and fact(multi, "packaging") == 20 and fact(multi, "stock") == 75
    assert multi.calculation.amount == 60 and multi.tool_calls == 3
    pending, results["interrupt"] = ask(token, "Bghit 3 cartons dyal stylos BIC.")
    assert pending.interrupted and pending.discriminator == "product" and len(pending.choices) == 2, pending.text
    _, results["foreign_thread"] = ask(other, "Les stylos bleus.", conversation=pending.conversation_id, expected=403)
    assert commercial_state() == before
    results["read_only"] = {"commercial_state_unchanged": True}
    save("initial", results)
    (ROOT / "graph.mmd").write_text(graph().get_graph().draw_mermaid(), encoding="utf8")


def resumed():
    token = login(FIXTURE_USER, "fixture_user")
    before = commercial_state()
    initial = json.loads((ROOT / "initial.json").read_text(encoding="utf8"))
    conversation = AgentAnswer.model_validate(initial["interrupt"]["answer"]).conversation_id
    results = {}
    resumed, results["resume_after_restart"] = ask(token, "Les stylos bleus.", conversation=conversation)
    assert resumed.status == "answered" and fact(resumed, "stock") == 75 and resumed.calculation.amount == 60, (
        resumed.status, resumed.discriminator, resumed.text, resumed.intent)
    returned, results["contextual_returns"] = ask(token, "Wach n9der nrje3hom ila 7ellit emballage ?", conversation=conversation)
    assert returned.status == "answered" and len(citations(returned)) == 5
    assert "scellés" in returned.text and "8 jours" in returned.text
    conflict, results["conflicting_policy"] = ask(token, "Retour ECOLE-STY-2 ?")
    assert conflict.mode_used == "abstention" and not citations(conflict) and conflict.status == "insufficient_evidence"
    missing, results["insufficient_evidence"] = ask(token, "Stock INCONNU-999 ?")
    assert missing.mode_used == "abstention" and not missing.result
    pending, results["revocation_interrupt"] = ask(token, "Bghit 3 cartons dyal stylos BIC.")
    assert pending.interrupted
    with admin(BUSINESS) as db:
        db.execute("UPDATE users SET role='CUSTOMER', updated_at=now() WHERE username=%s", (FIXTURE_USER,))
    try:
        _, results["revoked_resume"] = ask(token, "Les stylos bleus.", conversation=pending.conversation_id, expected=403)
    finally:
        with admin(BUSINESS) as db:
            db.execute("UPDATE users SET role='SALES_AGENT', updated_at=now() WHERE username=%s", (FIXTURE_USER,))
    token = login(FIXTURE_USER, "fixture_user")
    stale, results["stale_choice_interrupt"] = ask(token, "Bghit 3 cartons dyal stylos BIC.")
    with admin(BUSINESS) as db:
        db.execute("UPDATE products SET sku='ECOLE-TEMP-1' WHERE sku='ECOLE-STY-1'")
        db.execute("UPDATE products SET sku='ECOLE-STY-1' WHERE sku='ECOLE-STY-2'")
    try:
        changed, results["stale_choice_resume"] = ask(token, "Les stylos bleus.", conversation=stale.conversation_id)
        assert changed.status == "insufficient_evidence" and changed.mode_used == "abstention" and not changed.result
    finally:
        with admin(BUSINESS) as db:
            db.execute("UPDATE products SET sku='ECOLE-STY-2' WHERE sku='ECOLE-STY-1'")
            db.execute("UPDATE products SET sku='ECOLE-STY-1' WHERE sku='ECOLE-TEMP-1'")
    pending, results["budget_interrupt"] = ask(token, "Bghit 3 cartons dyal stylos BIC.")
    for turn in range(3):
        pending, results[f"budget_resume_{turn+1}"] = ask(token, "Je ne sais pas.", conversation=pending.conversation_id)
    assert not pending.interrupted and pending.mode_used == "abstention"
    rid = uuid4()
    direct, results["first_request"] = ask(token, "Stock ECOLE-STY-1 ?", request_id=rid)
    _, results["replay"] = ask(token, "Stock ECOLE-STY-1 ?", conversation=direct.conversation_id, request_id=rid, expected=409)
    assert commercial_state() == before
    results["read_only"] = {"commercial_state_unchanged": True}
    with admin(AI_DATABASE) as db:
        counts = db.execute("SELECT count(*) FROM ai_agent.checkpoints").fetchone()[0]
        assert counts > 0
        # Only inspect checkpoint metadata and serialized payload lengths; do not export checkpoints.
        results["persistence"] = {"checkpoints": counts, "conversation_count": db.execute(
            "SELECT count(*) FROM ai_agent.conversations").fetchone()[0]}
        for table, column in (("checkpoints", "checkpoint"), ("checkpoint_blobs", "blob"), ("checkpoint_writes", "blob")):
            # The checkpoint JSON and binary values must not contain protocol tokens.
            cast = f"{column}::text" if table == "checkpoints" else f"encode({column}, 'escape')"
            leaked = db.execute(f"""SELECT count(*) FROM ai_agent.{table}
                WHERE {cast} ~ 'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+'
                OR {cast} LIKE '%PRIVATE KEY%' OR {cast} LIKE '%X-Tool-Grant%'""").fetchone()[0]
            assert leaked == 0
        results["persistence"]["token_pattern_hits"] = 0
    save("resumed", results)


def outage():
    token = login(FIXTURE_USER, "fixture_user")
    result, evidence = ask(token, "Stock ECOLE-STY-1 au Camion et conditionnement en carton")
    assert result.status == "answered" and result.mode_used == "extractive"
    assert result.fallback_reason in ("unavailable", "timeout") and fact(result, "stock") == 75
    returned, returns_evidence = ask(token, "Wach n9der nrje3 ECOLE-STY-1 ila 7ellit emballage ?")
    assert returned.mode_used == "extractive" and returned.status == "answered" and len(citations(returned)) == 5
    save("outage", {"structured": evidence, "documented": returns_evidence})


if __name__ == "__main__":
    {"initial": initial, "resumed": resumed, "outage": outage}[sys.argv[1]]()
    print("Targeted checks passed:", sys.argv[1])
