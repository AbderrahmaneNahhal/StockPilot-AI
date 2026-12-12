"""Fit and seal the policy before reading the final mounted split."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import platform
from time import perf_counter
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.modules.catalog.intelligent_search import intelligent_match
from app.modules.catalog.match_repository import PostgresCandidates
from app.modules.catalog.matching import match
from app.modules.catalog.models import Product

from .corpus import fingerprint, ROOT
from .database import READER_URL, check_database, engine_for, index_fingerprint, load_catalogue, snapshot
from .metrics import baseline, decisions, intervals, latency, reliability, risk_curve
from .pipeline import grade, review
from .policy import decide, fit, probability, select as select_policy

IN = Path("/input")
OUT = Path("/output")
PROTOCOL = ROOT / "ai_lab/configs/phase_2d/protocol.json"
STOCK_TABLES = ("stock_balances", "stock_movements", "stock_operations", "stock_reservations")


def now():
    return datetime.now(timezone.utc).isoformat()


def save(name, data):
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False, default=str) + "\n").encode("utf-8")
    with (OUT / name).open("xb") as stream:
        stream.write(payload)
    return fingerprint(payload)


def split(name, manifest):
    filename = f"{name}.jsonl"
    source = (IN / filename).read_bytes()
    if fingerprint(source) != manifest["sha256"][filename]:
        raise ValueError(f"Empreinte invalide pour {filename}.")
    rows = [json.loads(line) for line in source.splitlines()]
    if len(rows) != manifest["partitions"][name]["orders"] or not all(
        row["synthetic_fixture"] is True and row["split"] == name for row in rows
    ):
        raise ValueError(f"Partition {name} non conforme.")
    return rows


def file_locks():
    pilot = ROOT / "ai_lab/phase_2d"
    catalog = Path("/app/app/modules/catalog")
    fixed = [PROTOCOL, PROTOCOL.with_name("compose.yml"), ROOT / "docs/PHASE_2D_EXPERIMENT_PROTOCOL.md",
             ROOT / "ai_lab/configs/phase_2b/models.json",
             ROOT / "ai_lab/scripts/calibration_integrity.py", ROOT / "ai_lab/scripts/matching_fixtures.py",
             Path("/app/app/core/config.py"), Path("/app/app/core/domain.py"), Path("/app/app/db/schema.py")]
    return {str(path): fingerprint(path.read_bytes()) for path in
            sorted([*fixed, *pilot.glob("*.py"), *catalog.glob("*.py")])}


def runtime(session, catalogue):
    status = snapshot(session)
    products = set(session.execute(select(Product.id, Product.sku)).all())
    if products != {(UUID(item["id"]), item["sku"]) for item in catalogue["products"]}:
        raise RuntimeError("La base contient un catalogue différent du contexte figé.")
    if (not status["transaction_read_only"] or any(status["write_privileges"].values()) or
            any(status["row_counts"][table] != 0 for table in STOCK_TABLES)
            or set(status["extensions"]) != {"vector", "pg_trgm"} or not status["row_counts"]["product_embeddings"]):
        raise RuntimeError("Le contrôle d’isolation du pilote a échoué.")
    return {**status, "index_sha256": index_fingerprint(session), "python": platform.python_version(),
            "sqlalchemy": version("sqlalchemy"), "psycopg": version("psycopg")}


def campaign(session, rows, config, *, comparisons):
    lexical = PostgresCandidates(session)

    def hybrid(line):
        return intelligent_match(session, line, lexical)

    def lexical_only(line):
        return match(line, lexical)

    for _ in range(3):
        review("2 boîtes papier vélin A5", hybrid, config)
    result = defaultdict(list)
    for row in rows:
        raw = row["text"]
        result["raw_hybrid"].append(grade(row, review(raw, hybrid, config)))
        if comparisons:
            segments = [(item["start"], item["text"]) for item in row["lines"]]
            result["segmented_hybrid"].append(grade(row, review(raw, hybrid, config, segments)))
            result["raw_lexical"].append(grade(row, review(raw, lexical_only, config)))
            result["segmented_lexical"].append(grade(row, review(raw, lexical_only, config, segments)))
    return dict(result)


def model_answers(rows, selected, method):
    result = []
    for row in rows:
        start = perf_counter()
        score = probability(selected["model"], method["method"], row["features"])
        answer = decide(row["blockers"] if method["gated"] else [], score, method["threshold"])
        result.append({**answer, "latency_ms": row["pipeline_ms"] + (perf_counter() - start) * 1000})
    return result


def strata(rows, answers):
    groups = defaultdict(list)
    for index, row in enumerate(rows):
        for name in ("language", "difficulty", "scenario", "origin"):
            groups[name, row[name]].append(index)
        for unit in {line["packaging"] or "missing_or_conflicting" for line in row["expected"]}:
            groups["packaging", unit].append(index)
        for state in {line["status"] for line in row["expected"]}:
            groups["ambiguity", state].append(index)
    result = []
    for (name, value), indexes in sorted(groups.items()):
        subset = [rows[index] for index in indexes]
        subanswers = [answers[index] for index in indexes]
        result.append({"stratum": name, "value": value, "baseline": baseline(subset),
                       **decisions(subset, subanswers)})
    return result


def errors(rows, answers):
    critical, missed = [], []
    reasons = Counter()
    for row, answer in zip(rows, answers, strict=True):
        reasons.update({reason["code"] for reason in answer["reasons"]})
        identifier = row["id"]
        if answer["decision"] == "ACCEPT" and not row["correct"]:
            critical.append({"id": identifier, "language": row["language"], "scenario": row["scenario"],
                             "unresolvable": row["unresolvable"], "field_checks": row["fields"]})
        if answer["decision"] != "ACCEPT" and row["correct"]:
            missed.append(identifier)
    return {"accepted_critical": critical, "correct_but_not_accepted": missed, "decision_reason_orders": dict(reasons),
            "extraction_misalignment": [row["id"] for row in rows if not row["all_aligned"]],
            "forced_triplet_failures_on_resolvable": [row["id"] for row in rows if not row["unresolvable"] and not row["correct"]]}


def results(rows, raw, selected, config):
    detail = {}
    comparison = {}
    curves, reliability_tables = {}, {}
    for name, key in (("forced", "correct"), ("existing", "existing_correct"), ("lexical_forced", "correct")):
        method_rows = rows["raw_lexical"] if name == "lexical_forced" else raw
        answers = [{"decision": "ACCEPT" if name != "existing" or row["existing_accept"] else "ABSTAIN"}
                   for row in method_rows]
        comparison[name] = {**decisions(method_rows, answers, key),
                            "latency": latency([row["pipeline_ms"] for row in method_rows])}
    for name, method in selected["thresholds"].items():
        answers = model_answers(raw, selected, method)
        detail[name] = answers
        scores = [answer["confidence"] for answer in answers]
        table = reliability_tables.setdefault(method["method"], reliability(raw, scores, config["reliability_equal_width_bins"]))
        curve = curves[name] = risk_curve(raw, scores, method["gated"])
        comparison[name] = {**decisions(raw, answers), "threshold": method["threshold"], "brier": table["brier"],
                            "ece": table["ece"], "aurc": curve["area"], "aurc_kind": curve["area_kind"],
                            "max_curve_coverage": curve["coverage_max"],
                            "latency": latency([answer["latency_ms"] for answer in answers])}
    chosen = selected["selected"]
    answers = detail[chosen]
    return {
        "selected": chosen, "baseline": {mode: baseline(entries) for mode, entries in rows.items()},
        "comparison": comparison, "strata": strata(raw, answers), "errors": errors(raw, answers),
        "intervals": intervals(raw, answers, config["bootstrap"]), "curves": curves, "reliability": reliability_tables,
        "test_detailed": [{**row, "decisions": {name: method[index] for name, method in detail.items()}}
                          for index, row in enumerate(raw)],
        "segmented_detailed": rows["segmented_hybrid"],
    }


def calibrate(session, manifest, config, before):
    if (IN / "test.jsonl").exists() or (OUT / "seal.json").exists():
        raise RuntimeError("Le processus de calibration refuse un test monté ou un sceau existant.")
    dev = split("development", manifest)
    cal = split("calibration", manifest)
    dev_rows = campaign(session, dev, config, comparisons=False)["raw_hybrid"]
    cal_rows = campaign(session, cal, config, comparisons=False)["raw_hybrid"]
    selected = select_policy(cal_rows, fit(dev_rows, config), config)
    selected.update({
        "schema": 1, "created_utc": now(), "fit_split": "development", "selection_split": "calibration",
        "development_baseline": baseline(dev_rows), "calibration_baseline": baseline(cal_rows),
        "calibration_selected": decisions(cal_rows, model_answers(cal_rows, selected, selected["thresholds"][selected["selected"]])),
    })
    policy_hash = save("policy.json", selected)
    seal = {"sealed_utc": now(), "files": file_locks(), "corpus_manifest_sha256": fingerprint((IN / "manifest.json").read_bytes()),
            "partition_sha256": manifest["sha256"], "policy_sha256": policy_hash, "runtime": before}
    save("seal.json", seal)
    print(json.dumps({"selected": selected["selected"], "calibration": selected["calibration_selected"]}))


def evaluate(session, manifest, config, before, catalogue):
    if any((IN / f"{name}.jsonl").exists() for name in ("development", "calibration")) or (OUT / "test.json").exists():
        raise RuntimeError("Le processus final attend uniquement le test et une sortie vierge.")
    seal = json.loads((OUT / "seal.json").read_bytes())
    policy_bytes = (OUT / "policy.json").read_bytes()
    if (seal["files"] != file_locks() or seal["runtime"] != before or
            seal["corpus_manifest_sha256"] != fingerprint((IN / "manifest.json").read_bytes()) or
            seal["partition_sha256"] != manifest["sha256"] or seal["policy_sha256"] != fingerprint(policy_bytes)):
        raise RuntimeError("Le sceau de campagne a changé.")
    selected = json.loads(policy_bytes)
    opened_at = now()
    test = split("test", manifest)
    rows = campaign(session, test, config, comparisons=True)
    run = results(rows, rows["raw_hybrid"], selected, config)
    after = runtime(session, catalogue)
    if before != after:
        raise RuntimeError("Le catalogue ou l’état métier a changé pendant le test.")
    summary = run["comparison"][selected["selected"]]
    cal = selected["calibration_selected"]
    recipe = config["recipe_gate"]
    checks = {
        "test_coverage": summary["coverage"]["rate"] >= recipe["min_coverage_each_of_calibration_and_test"],
        "calibration_coverage": cal["coverage"]["rate"] >= recipe["min_coverage_each_of_calibration_and_test"],
        "test_critical_errors": summary["critical_risk"]["num"] <= recipe["max_critical_errors_each_of_calibration_and_test"],
        "calibration_critical_errors": cal["critical_risk"]["num"] <= recipe["max_critical_errors_each_of_calibration_and_test"],
        "test_latency": summary["latency"]["p95_ms"] <= recipe["max_test_p95_ms"],
    }
    save("test.json", {**run, "test_opened_utc": opened_at, "test_completed_utc": now(), "recipe_gate": checks,
                       "runtime_before": before, "runtime_after": after})
    print(json.dumps({"selected": selected["selected"], "test": summary, "recipe_gate": checks}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("calibrate", "evaluate"))
    args = parser.parse_args()
    manifest = json.loads((IN / "manifest.json").read_bytes())
    config = json.loads(PROTOCOL.read_bytes())
    if manifest["dataset"] != config["dataset"] or manifest["origin"] != "synthetic":
        raise ValueError("Le corpus synthétique figé est requis.")
    catalogue = load_catalogue(IN, manifest)
    engine = engine_for(READER_URL)
    with Session(engine) as session:
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        check_database(session, "phase2d_reader")
        before = runtime(session, catalogue)
        if args.stage == "calibrate":
            calibrate(session, manifest, config, before)
        else:
            evaluate(session, manifest, config, before, catalogue)


if __name__ == "__main__":
    main()
