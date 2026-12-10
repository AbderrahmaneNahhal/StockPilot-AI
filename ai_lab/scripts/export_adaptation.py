"""Freeze the validation selection and publish the synthetic Phase 2C measurements."""

import argparse
from collections import defaultdict
import csv
from hashlib import file_digest
import json
from pathlib import Path
from random import Random
from statistics import mean, quantiles

from adaptation_data import LAB, PROTOCOL, PROTOCOL_PATH, RUNS, save_json


ARMS = ("lora-hard-17", "lora-hard-41", "lora-hard-73", "lora-easy-17", "partial-hard-17")
SMOKES = ("smoke-cpu", "smoke-cpu-interrupted", "smoke-cuda-reference", "smoke-full-cuda")
PUBLISHED = LAB.parent / "docs/phase_2c_results"


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def select(root):
    candidates = []
    for arm in ARMS:
        path = root / arm
        data = load(path / "metrics.json")
        chosen = next(row for row in data["validation"] if row["step"] == data["best_step"])
        candidates.append({"run": arm, "validation": chosen, "checkpoint_sha256": digest(path / "best.pt")})
    candidates.sort(key=lambda row: (-row["validation"]["mrr"], row["validation"]["step"], row["run"]))
    result = {"rule": "validation MRR, then fewer optimizer steps", "selected": candidates[0]["run"], "candidates": candidates}
    path = root / "selection.json"
    if path.exists() and load(path) != result:
        raise ValueError("La sélection gelée a changé. Utiliser un nouveau dossier de campagne.")
    save_json(path, result)
    return result


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def paired(treatment, baseline, metric):
    groups = defaultdict(list)
    controls = {row["id"]: row for row in baseline}
    won, lost = 0, 0
    for row in treatment:
        base = controls[row["id"]]
        assert row["expected"] == base["expected"]
        sku = row["expected"]["product_id"]
        eligible = {"top1": sku is not None, "joint": row["complete_expected"], "hard": row["hard_trial"]}[metric]
        if eligible:
            key = {"top1": "rank", "joint": "joint_correct", "hard": "hard_win"}[metric]
            difference = (int(row[key] == 1) - int(base[key] == 1))
            groups[sku].append(difference)
            won += difference > 0
            lost += difference < 0
    clusters = [(sum(rows), len(rows)) for rows in groups.values()]
    n = sum(size for _, size in clusters)
    rng = Random(23187)
    bootstrap = []
    for _ in range(2000):
        draw = rng.choices(clusters, k=len(clusters))
        bootstrap.append(sum(total for total, _ in draw) / sum(size for _, size in draw))
    percentiles = quantiles(bootstrap, n=40, method="inclusive")
    return {"n": n, "sku_clusters": len(clusters), "wins": won, "losses": lost, "delta": (won - lost) / n,
            "cluster_bootstrap_95": [percentiles[0], percentiles[-1]]}


def gate(all_rows, summaries, resources):
    base, adapted = [summaries[(mode, "all", "all")] for mode in ("e5-hybrid", "adapted-hybrid")]
    screen = PROTOCOL["screen"]
    changes = {key: 100 * (adapted[key] - base[key]) for key in ("top1", "hard_accuracy", "joint_when_complete")}
    languages = [value for mode, field, value in summaries if mode == "e5-hybrid" and field == "language"]
    language_loss = max(100 * (summaries[("e5-hybrid", "language", lang)]["top1"] -
                               summaries[("adapted-hybrid", "language", lang)]["top1"]) for lang in languages)
    controls = {row["id"]: row for row in all_rows["e5-hybrid"]}
    new_errors = [row["id"] for row in all_rows["adapted-hybrid"] if row["incorrect_proposal"] and not controls[row["id"]]["incorrect_proposal"]]
    checks = {"top1": changes["top1"] >= screen["minimum_top1_gain_points"],
              "hard": changes["hard_accuracy"] >= screen["minimum_hard_negative_gain_points"],
              "joint": changes["joint_when_complete"] >= screen["minimum_joint_gain_points"],
              "unknown": adapted["unknown_false_proposals"] <= base["unknown_false_proposals"],
              "new_errors": not new_errors, "ambiguity": adapted["ambiguity_detection"] >= base["ambiguity_detection"],
              "contradiction": adapted["contradiction_detection"] >= base["contradiction_detection"],
              "language": language_loss <= screen["maximum_top1_loss_points_per_language"],
              "latency": adapted["p95_ms"] <= screen["maximum_p95_ms"],
              "cpu_memory": resources["torch"].endswith("+cpu") and resources["peak_rss_mib"] <= screen["maximum_cpu_peak_rss_mib"]}
    return {"status": "GO" if all(checks.values()) else "NO-GO", "checks": checks,
            "points": changes, "max_language_loss_points": language_loss, "new_error_ids": new_errors}


def draw_loss(path, training):
    from PIL import Image, ImageDraw, ImageFont

    chart = Image.new("RGB", (1250, 680), "#ffffff")
    draw = ImageDraw.Draw(chart)
    font = ImageFont.load_default(size=17)
    title = ImageFont.load_default(size=27)
    colors = ("#17648a", "#974107", "#58308a", "#b22655", "#27724d")
    draw.text((54, 28), "Phase 2C - apprentissage contrastif E5", fill="#192433", font=title)
    panels = [(72, 115, 571, 545, 0., 1.1, "Loss moyenne par lot de 15 pas"),
              (676, 115, 1175, 545, .90, 1., "MRR sur 95 lignes de validation")]
    for panel_id, (left, top, right, bottom, lo, hi, label) in enumerate(panels):
        draw.text((left, 82), label, fill="#192433", font=font)
        for tick in range(6):
            value = lo + (hi - lo) * tick / 5
            y = bottom - (bottom - top) * tick / 5
            draw.line((left, y, right, y), fill="#dce2e9", width=1)
            draw.text((left - 54, y - 9), f"{value:.2f}", fill="#3b4c60", font=font)
        for step in range(0, 181, 45):
            x = left + step / 180 * (right - left)
            draw.text((x - 11, bottom + 14), str(step), fill="#3b4c60", font=font)
        draw.text(((left + right) / 2 - 59, bottom + 40), "Pas optimiseur", fill="#3b4c60", font=font)
        for arm, color in zip(ARMS, colors, strict=True):
            run = training[arm]
            if panel_id == 0:
                rows = run["training"]
                chunks = (rows[start:start + 15] for start in range(0, len(rows), 15))
                data = [(chunk[-1]["step"], mean(row["loss"] for row in chunk)) for chunk in chunks]
            else:
                data = [(row["step"], row["mrr"]) for row in run["validation"]]
            points = [(left + step / 180 * (right - left), bottom - (score - lo) / (hi - lo) * (bottom - top)) for step, score in data]
            draw.line(points, fill=color, width=3)
            for x, y in points:
                draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=color)
    for index, (arm, color) in enumerate(zip(ARMS, colors, strict=True)):
        x = 71 + 230 * index
        draw.line((x, 637, x + 32, 637), fill=color, width=4)
        draw.text((x + 43, 625), arm, fill="#192433", font=font)
    chart.save(path)


def export(root, output):
    selection = load(root / "selection.json")
    modes = ["lexical", "e5", "bge", "adapted", *(arm for arm in ARMS if arm != selection["selected"])]
    exams = {mode: load(root / f"eval-{mode}.json") for mode in modes}
    regression = {mode: load(root / f"ocr-{mode}.json") for mode in ("lexical", "e5", "bge", "adapted")}
    training = {arm: load(root / arm / "metrics.json") for arm in (*ARMS, *SMOKES)}
    rows = defaultdict(list)
    evidence = []
    for exam in exams.values():
        for row in exam["rows"]:
            rows[row["mode"]].append(row)
            raw = row["match"]
            evidence.append({**{key: value for key, value in row.items() if key != "match"}, "state": raw["state"],
                             "proposed_product_id": raw["proposed_product_id"],
                             "conflicting_candidates": [{"product_id": item["product_id"], "conflicts": item.get("conflicts")}
                                                        for item in raw["candidates"] if item.get("conflicts")]})
    summaries = [item for exam in exams.values() for item in exam["summary"]]
    ocr = [item for exam in regression.values() for item in exam["summary"]]
    lookup = {(row["mode"], row["stratum"], row["value"]): row for row in summaries}
    comparisons = [("adapted-dense", "e5-dense"), ("adapted-hybrid", "e5-hybrid"), ("bge-hybrid", "e5-hybrid"),
                   ("adapted-hybrid-extraction", "e5-hybrid-extraction"), ("e5-hybrid-extraction", "e5-hybrid"),
                   ("e5-hybrid-reranked", "e5-hybrid"), ("lora-hard-17-dense", "adapted-dense")]
    comparisons = [{"treatment": a, "baseline": b, **{metric: paired(rows[a], rows[b], metric) for metric in ("top1", "joint", "hard")}}
                   for a, b in comparisons]
    results = {"selection": selection, "dataset_sha256": exams["e5"]["dataset"], "protocol_sha256": digest(PROTOCOL_PATH),
               "integration": gate(rows, lookup, exams["adapted"]["resources"]), "comparisons": comparisons,
               "benchmark_resources": {mode: {k: exam[k] for k in ("space", "resources", "index")} for mode, exam in exams.items()},
               "summary": summaries, "ocr_regression": ocr, "resume_check": load(root / "resume-check.json")}
    output.mkdir(parents=True, exist_ok=True)
    save_json(output / "comparaison.json", results)
    save_json(output / "diagnostic-phase2b.json", load(root / "diagnostic-phase2b.json"))
    save_json(output / "entrainement.json", {"runs": training, "heads": load(root / "heads.json")})
    with (output / "observations.json").open("w", encoding="utf-8", newline="\n") as file:
        file.write("[\n")
        for index, row in enumerate(evidence):
            file.write((",\n" if index else "") + json.dumps(row, ensure_ascii=False, separators=(",", ":")))
        file.write("\n]\n")
    write_csv(output / "comparaison.csv", [
        {"dataset": tag, **{key: value for key, value in row.items() if key != "wilson_top1"},
         "top1_ic_95_bas": (row["wilson_top1"] or [None, None])[0], "top1_ic_95_haut": (row["wilson_top1"] or [None, None])[1]}
        for tag, section in (("test", summaries), ("ocr_regression", ocr)) for row in section])
    write_csv(output / "loss.csv", [{"run": arm, **line} for arm, run in training.items() for line in run["training"]])
    write_csv(output / "validation.csv", [{"run": arm, **line} for arm, run in training.items() for line in run["validation"]])
    draw_loss(output / "loss-validation.png", training)
    print(results["integration"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--output", type=Path, default=PUBLISHED)
    parser.add_argument("--select", action="store_true")
    args = parser.parse_args()
    if args.select:
        print(select(args.runs)["selected"])
    else:
        export(args.runs, args.output)
