"""Order-level selective risk and calibration metrics, including empty denominators."""

from collections import defaultdict
from itertools import groupby
from random import Random
from statistics import mean


def rate(numerator, denominator):
    return {"num": numerator, "den": denominator, "rate": numerator / denominator if denominator else None}


def percentile(values, fraction):
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    left = int(position)
    right = min(left + 1, len(ordered) - 1)
    return ordered[left] + (ordered[right] - ordered[left]) * (position - left)


def latency(values):
    return {"n": len(values), "median_ms": percentile(values, .5) if values else None,
            "p95_ms": percentile(values, .95) if values else None}


def baseline(rows):
    lines = [field for row in rows for field in row["fields"]]
    result = {}
    for field in ("sku", "quantity", "packaging", "extracted_packaging", "top1", "triplet", "existing_triplet"):
        present = [line[field] for line in lines if line[field] is not None]
        result[field] = rate(sum(present), len(present))
    resolved = [row for row in rows if not row["unresolvable"]]
    result.update({
        "orders_correct": rate(sum(row["correct"] for row in rows), len(rows)),
        "resolved_orders_correct": rate(sum(row["correct"] for row in resolved), len(resolved)),
        "orders_univocally_aligned": rate(sum(row["all_aligned"] for row in rows), len(rows)),
        "fallback_lines": rate(sum(bool(line["fallback"]) for row in rows for line in row["observed_lines"]),
                               sum(len(row["observed_lines"]) for row in rows)),
        "pipeline_latency": latency([row["pipeline_ms"] for row in rows]),
    })
    return result


def decisions(rows, answers, key="correct"):
    accepted = [row for row, answer in zip(rows, answers, strict=True) if answer["decision"] == "ACCEPT"]
    unresolved = [row for row in rows if row["unresolvable"]]
    abstained = sum(answer["decision"] == "ABSTAIN" for answer in answers)
    clarify = sum(answer["decision"] == "CLARIFY" for answer in answers)
    return {"coverage": rate(len(accepted), len(rows)),
            "nonacceptance": rate(abstained + clarify, len(rows)),
            "abstain": rate(abstained, len(rows)), "clarify": rate(clarify, len(rows)),
            "critical_risk": rate(sum(not row[key] for row in accepted), len(accepted)),
            "unresolvable_acceptance": rate(sum(row["unresolvable"] for row in accepted), len(unresolved))}


def reliability(rows, scores, bins):
    pairs = list(zip(rows, scores, strict=True))
    counts = [[] for _ in range(bins)]
    for row, score in pairs:
        counts[min(int(score * bins), bins - 1)].append((score, row["correct"]))
    table = []
    for index, members in enumerate(counts):
        successes = sum(correct for _, correct in members)
        avg = mean(score for score, _ in members) if members else None
        table.append({"lower": index / bins, "upper": (index + 1) / bins,
                      "observed": rate(successes, len(members)), "mean_score": avg})
    n = len(scores)
    squared_error = sum((score - row["correct"]) ** 2 for row, score in pairs)
    gaps = sum(abs(item["mean_score"] - item["observed"]["rate"]) * item["observed"]["den"]
               for item in table if item["observed"]["den"])
    return {"n": n, "squared_error_sum": squared_error, "weighted_gap_sum": gaps,
            "brier": squared_error / n if n else None, "ece": gaps / n if n else None, "bins": table}


def risk_curve(rows, scores, gated):
    eligible = sorted(((score, row["correct"]) for row, score in zip(rows, scores, strict=True)
                       if not gated or not row["blockers"]), reverse=True)
    covered, incorrect, area = 0, 0, 0.
    points = [{"threshold": None, "coverage": rate(0, len(rows)), "risk": rate(0, 0)}]
    for threshold, members in groupby(eligible, key=lambda item: item[0]):
        batch = list(members)
        covered += len(batch)
        incorrect += sum(not correct for _, correct in batch)
        risk = rate(incorrect, covered)
        area += risk["rate"] * len(batch) / len(rows)
        points.append({"threshold": threshold, "coverage": rate(covered, len(rows)), "risk": risk})
    return {"gated": gated, "coverage_max": rate(covered, len(rows)), "area": area if covered else None,
            "area_kind": "partial" if gated else "full", "points": points}


def intervals(rows, answers, config):
    strata = defaultdict(list)
    for row, answer in zip(rows, answers, strict=True):
        accept = answer["decision"] == "ACCEPT"
        strata[row[config["stratum"] if config["stratum"] != "generation_source" else "origin"]].append(
            (accept, accept and not row["correct"]))
    rng = Random(config["seed"])
    coverage, risks = [], []
    for _ in range(config["replications"]):
        sample = [pair for stratum in strata.values() for pair in rng.choices(stratum, k=len(stratum))]
        kept = sum(accept for accept, _ in sample)
        coverage.append(kept / len(rows))
        if kept:
            risks.append(sum(error for _, error in sample) / kept)
    tail = (1 - config["confidence"]) / 2

    def bounds(draws, empty_reason):
        if not draws:
            return {"interval": None, "reason": empty_reason, "defined_draws": 0}
        if min(draws) == max(draws):
            return {"interval": None, "reason": "degenerate_empirical_distribution", "defined_draws": len(draws)}
        return {"interval": [percentile(draws, tail), percentile(draws, 1 - tail)], "defined_draws": len(draws)}

    return {"coverage": bounds(coverage, "no_eligible_orders"), "critical_risk": bounds(risks, "no_acceptances"),
            "independence_scope": "conditional_on_frozen_generation_sources_and_catalogue"}
