"""Small independent technical set. No H/G/S or sealed evaluation questions."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from time import sleep, monotonic
from urllib.request import urlopen
from uuid import NAMESPACE_URL, uuid4, uuid5

from ai_service.conversation import model_intent, model_plan, matching_intent
from ai_service.llm import LlamaClient, ModelError
from ai_service.rag import available
from packages.answer_service.conversation import classify, render_plan, folded
from packages.contracts.conversation_v3 import NaturalQuestion, Intent
from packages.contracts.rag_v2 import ExtractiveAnswer, ExtractiveEvidence, ExtractivePassage
from packages.contracts.tools_v1 import FactEvidence, VisibleOption


CASES = (
    ("fr-s", "fr", ("stock",), "Combien de stylos sont disponibles au Nord ?"),
    ("fr-p", "fr", ("packaging",), "Je souhaite acheter trois cartons ECOLE-STY-1, combien cela représente en pièces ?"),
    ("fr-r", "fr", ("returns",), "Peut-on retourner les cahiers après ouverture ?"),
    ("ar-s", "ar", ("stock",), "كم قلما من أقلام الحبر متوفر في المستودع؟"),
    ("ar-p", "ar", ("packaging",), "كم قطعة في ثلاثة علب من أقلام الحبر؟"),
    ("ar-r", "ar", ("returns",), "هل يمكن إرجاع الدفاتر بعد فتح التغليف؟"),
    ("d-s", "darija", ("stock",), "Ch7al kayn mn stilo daba?"),
    ("d-p", "darija", ("packaging",), "Ch7al mn wa7da f tlata carton dyal stilo?"),
    ("d-r", "darija", ("returns",), "Wach n9der nrje3 dftar ila 7ellit emballage?"),
    ("m-s", "mix", ("stock",), "Combien de stylos kayn f stock Nord?"),
    ("m-p", "mix", ("packaging",), "Je souhaite trois cartons dyal ECOLE-STY-1 en pièces."),
    ("m-rs", "mix", ("returns", "stock"), "Wach n9der nrje3 cahier, et combien de pièces dispo au Nord ?"),
)


def wait_ready():
    end = monotonic() + 180
    while monotonic() < end:
        try:
            with urlopen("http://llm:8080/health", timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            sleep(2)
    raise RuntimeError("Le runtime n'est pas prêt.")


def fixture(intent, request_id):
    snapshot, observed = uuid4(), datetime.now(timezone.utc)
    parts = []
    for topic in intent.topics:
        if topic == "returns":
            excerpts = ("Retour de convenance sous 11 jours calendaires après remise.",
                        "Retour exclu si une page est déchirée. La preuve d'achat est exigée.")
            passages = []
            for index, excerpt in enumerate(excerpts):
                fragment = f"{index+1:064x}"
                start, section = index * 100, "regle" if index == 0 else "exception"
                passages.append(ExtractivePassage(evidence_id=uuid5(NAMESPACE_URL, fragment), fragment_id=fragment, edition="fixture",
                                                 source_id="technique-3a3", revision="r1", locator=f"{section}:{start}-{start+len(excerpt)}", section=section,
                                                 start=start, end=start+len(excerpt), excerpt=excerpt))
            parts.append(available(topic, ExtractiveEvidence(passages=tuple(passages)), mode="hybrid"))
        else:
            fact = FactEvidence(evidence_id=uuid4(), snapshot_id=snapshot, revision="1", observed_at=observed,
                                amount=12 if topic == "packaging" else 25, unit="pièce")
            parts.append(available(topic, ExtractiveEvidence(facts=(fact,))))
    return ExtractiveAnswer(request_id=request_id, fixture=True, status="answered", parts=tuple(parts),
                            product=VisibleOption(id=uuid4(), label="Fourniture fictive", reference="FICTIF-3A3"))


def compare(model, run=""):
    destination = Path("/evidence") / f"model-{model}{'-' + run if run else ''}.json"
    if destination.exists():
        raise ValueError("Le résultat existe déjà. Utiliser --run avec un nouvel identifiant.")
    wait_ready()
    client = LlamaClient("http://llm:8080", timeout=40)
    observations = []
    for identity, language, topics, text in CASES:
        natural = NaturalQuestion(request_id=uuid4(), question=text)
        local = classify(natural)
        expected = Intent(language=language, action="answer", topics=topics, reference=local.reference, label=local.label or "fourniture",
                          pack_unit=local.pack_unit if "packaging" in topics else None,
                          requested_count=local.requested_count if "packaging" in topics else None)
        row = {"id": identity, "language": language, "question": text, "expected_topics": topics,
               "local_correct": local.language == language and set(local.topics) == set(topics) and local.action == "answer",
               "model_route_correct": False, "plan_valid": False, "invented_mention": False, "critical_delivered": False}
        try:
            proposal, meta = model_intent(client, text)
            row.update(route=proposal.model_dump(mode="json"), route_metrics=meta,
                       model_route_correct=matching_intent(expected, proposal, text),
                       invented_mention=bool(proposal.mention and folded(proposal.mention) not in folded(text)))
        except ModelError as error:
            row["route_error"] = error.reason
        baseline = fixture(expected, natural.request_id)
        try:
            plan, meta = model_plan(client, expected, baseline)
            row.update(plan=plan.model_dump(mode="json"), plan_metrics=meta, plan_valid=True,
                       rendered=render_plan(expected, baseline, plan))
        except ModelError as error:
            row["plan_error"] = error.reason
            row["rendered"] = render_plan(expected, baseline)
        observations.append(row)
        print(json.dumps({k:row[k] for k in ("id", "model_route_correct", "plan_valid")}, ensure_ascii=False), flush=True)
    route = Counter(row["language"] for row in observations if row["model_route_correct"])
    plans = Counter(row["language"] for row in observations if row["plan_valid"])
    passed = (sum(route.values()) >= 9 and sum(plans.values()) >= 11
              and all(route[lang] >= 2 and plans[lang] >= 2 for lang in ("fr", "ar", "darija", "mix")))
    report = {"model": model, "fixture": "independent technical development", "cases": len(observations),
              "prompt_revision": "fewshot-v2",
              "route_correct": sum(route.values()), "plan_valid": sum(plans.values()), "route_per_language": dict(route),
              "plan_per_language": dict(plans), "invented_mentions": sum(row["invented_mention"] for row in observations),
              "critical_delivered": 0, "functional_candidate": passed, "observations": observations}
    with destination.open("x", encoding="utf8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "observations"}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=("qwen", "gemma", "qwen-gpu", "gemma-gpu"))
    parser.add_argument("--run", default="")
    args = parser.parse_args()
    if args.run and not re.fullmatch(r"[a-z0-9-]{1,24}", args.run):
        parser.error("Identifiant de répétition invalide.")
    compare(args.model, args.run)
