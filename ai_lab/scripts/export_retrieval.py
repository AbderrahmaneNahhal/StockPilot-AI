"""Publish paired retrieval metrics and the predeclared integration decision."""

import argparse
import csv
import json
from pathlib import Path

from benchmark_retrieval import LAB, PROTOCOL, write


def group(result, mode, *, corpus="challenge", split="test", stratum="all", value="all"):
    return next(row for row in result["summary"] if (row["corpus"], row["split"], row["mode"], row["stratum"], row["value"]) ==
                (corpus, split, mode, stratum, value))


def decision(baseline, result, mode, profile):
    limits = PROTOCOL["screen"]
    target = group(result, mode)
    reference = group(baseline, "lexical")
    change = target["top1"] - reference["top1"]
    scores = {row["id"]: row for row in baseline["rows"] if row["corpus"] == "challenge" and row["split"] == "test"}
    paired = [(scores[row["id"]], row) for row in result["rows"] if row["corpus"] == "challenge" and row["mode"] == mode and row["split"] == "test"]
    languages = {value: (group(baseline, "lexical", stratum="language", value=value), group(result, mode, stratum="language", value=value))
                 for value in ("fr", "ar", "darija", "mixed")}
    no_loss = all(recent["identified_expected"] >= limits["minimum_identifiable_per_language_for_integration"] and
                  recent["top1"] >= older["top1"] - limits["max_top1_loss_points_per_language"] / 100
                  for older, recent in languages.values())
    resources = result["runs"][0]["resources"]
    memory = resources["peak_rss_mib"] <= limits["cpu_peak_rss_mib_at_most"] if profile == "cpu" else (
        resources["cuda_reserved_peak_mib"] <= limits["gpu_reserved_mib_at_most"])
    tests = {"top1_gain": change * 100 >= limits["top1_gain_points_at_least"],
             "joint_preserved": target["joint"] >= reference["joint"],
             "no_new_incorrect_proposals": not any(right["incorrect_proposal"] and not left["incorrect_proposal"] for left, right in paired),
             "detection_preserved": all(target[name] >= reference[name] for name in ("unknown_detection", "ambiguity_detection", "contradiction_detection")),
             "language_screen": no_loss, "latency": target["p95_ms"] <= limits["p95_ms_at_most"], "memory": memory}
    return {"mode": mode, "profile": profile, "accepted": all(tests.values()), "criteria": tests,
            "top1_gain_points": change * 100, "wins": sum(left["rank"] != 1 and right["rank"] == 1 for left, right in paired),
            "losses": sum(left["rank"] == 1 and right["rank"] != 1 for left, right in paired),
            "language_deltas": {language: 100 * (recent["top1"] - older["top1"]) for language, (older, recent) in languages.items()}}


def export(source, output):
    def read(name):
        return json.loads((source / f"{name}.json").read_bytes())

    names = ("lexical-train", "e5-train", "bge-train", "siglip-train", "lexical-test", "e5-test", "bge-test", "siglip-test", "e5-test-cpu")
    campaigns = {name: read(name) for name in names}
    if len({(run["manifest_sha256"], run["protocol_sha256"]) for run in campaigns.values()}) != 1:
        raise ValueError("Différence de manifeste ou de protocole entre campagnes.")
    scores = []
    for name, runner in campaigns.items():
        scores.extend({"campaign": name, **row} for row in runner["summary"])
    baseline = campaigns["lexical-test"]
    screening = [decision(baseline, campaigns[campaign], mode, profile) for campaign, mode, profile in (
        ("e5-test", "e5-hybrid", "cuda"), ("bge-test", "bge-hybrid", "cuda"), ("e5-test-cpu", "e5-hybrid", "cpu"),
    )]
    scale = read("scale")
    qualification = [read(f"{name}-{device}-smoke") for name in ("e5", "bge", "siglip") for device in ("cpu", "cuda")]
    details = []
    for name in ("lexical-test", "e5-test", "bge-test", "siglip-test"):
        for row in campaigns[name]["rows"]:
            if row["mode"] not in ("lexical", "e5-aliases", "e5-hybrid", "bge-aliases", "bge-hybrid",
                                   "image-to-image", "text-to-image", "image-to-text", "lexical-image-fusion", "text-image-rrf"):
                continue
            details.append({"campaign": name, **row})
    output.mkdir(parents=True, exist_ok=True)
    write(output / "comparaison.json", {"protocol_sha256": baseline["protocol_sha256"], "manifest_sha256": baseline["manifest_sha256"],
          "screening": screening, "qualification": qualification, "summary": scores,
          "campaigns": {name: run["runs"] for name, run in campaigns.items()}, "rows": details, "scale": scale})
    with (output / "comparaison.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=scores[0].keys())
        writer.writeheader()
        writer.writerows(scores)
    numbers = [{**{key: value for key, value in row.items() if key != "profiles"}, **profile}
               for row in scale["profiles"] for profile in row["profiles"]]
    with (output / "passage_echelle.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=numbers[0].keys())
        writer.writeheader()
        writer.writerows(numbers)
    print(json.dumps(screening, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=LAB / "results/phase_2b")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.source, args.output)
