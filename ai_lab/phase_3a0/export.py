"""Summarize the paired campaigns and export request-level evidence."""

from collections import Counter
from csv import DictWriter
import json
from math import ceil
from pathlib import Path
import sys


MILLION = 1_000_000
SECOND = 1_000_000_000
STAGES = ("before", "after", "deferred")
API_METRICS = ("pool_wait_ms", "held_ms", "tx_ms", "sql_ms", "e5_ms", "fusion_ms", "checkouts", "sql_count")


def json_lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()] if path.exists() else []


def quantiles(values):
    vals = sorted(values)
    return {f"p{p}": round(vals[ceil(len(vals) * p / 100) - 1], 4) if vals else None for p in (50, 95, 99)}


def overlap(row, other):
    return row["t"] < other["ended"] and row["ended"] > other["t"]


def metrics(rows, timing):
    successes = [row for row in rows if row["http"] == 200]
    observed = [timing[row["trace"]] for row in rows if row["trace"] in timing]
    encoder = [row for row in observed if "held_at_e5" in row]
    return {
        "n": len(rows),
        "latency_ms": quantiles([(row["ended"] - row["t"]) / MILLION for row in successes]),
        "scheduled_ms": quantiles([(row["ended"] - row["scheduled"]) / MILLION
                                   for row in successes if "scheduled" in row]),
        "dispatch_delay_ms": quantiles([(row["t"] - row["scheduled"]) / MILLION
                                        for row in successes if "scheduled" in row]),
        "http": dict(Counter(str(row["http"]) for row in rows)),
        "client_errors": dict(Counter(row["error"] for row in rows if "error" in row)),
        "proofs": sum(row.get("semantic", False) for row in rows),
        "fallbacks": dict(Counter(row["fallback"] for row in rows if row.get("fallback"))),
        "top1": sum(row.get("ranked", [])[:1] == [row["expected"]] for row in successes if "expected" in row),
        "top5": sum(row["expected"] in row.get("ranked", [])[:5] for row in successes if "expected" in row),
        "profiles_found": len(observed), "e5_calls": len(encoder),
        "with_sql_during_e5": sum(row["held_at_e5"] > 0 or row["held_after_e5"] > 0 for row in encoder),
        "held_at_request_end": sum(row["held"] != 0 for row in observed),
        "api": {key: quantiles([row[key] for row in observed]) for key in API_METRICS},
    }


def rate(groups):
    elapsed = sum(max(row["ended"] for row in rows) - min(row["t"] for row in rows) for rows in groups if rows)
    return round(sum(len(rows) for rows in groups) * SECOND / elapsed, 2) if elapsed else None


def kv(value):
    return {key: int(number) for key, number in (line.split() for line in value.splitlines())}


def features(resources, bounds):
    extra = []
    for start, end in bounds:
        samples = [row for row in resources if start <= row["t"] <= end and "cpu.stat" in row]
        if not samples:
            continue
        first, last = samples[0], samples[-1]
        span = (last["t"] - first["t"]) / SECOND
        first_cpu, last_cpu = kv(first["cpu.stat"]), kv(last["cpu.stat"])
        extra.append({
            "samples": len(samples), "sampled_seconds": round(span, 3),
            "avg_cores": round((last_cpu["usage_usec"] - first_cpu["usage_usec"]) / 1e6 / span, 3) if span else None,
            "throttled_periods": last_cpu.get("nr_throttled", 0) - first_cpu.get("nr_throttled", 0),
            "throttled_ms": round((last_cpu.get("throttled_usec", 0) - first_cpu.get("throttled_usec", 0)) / 1000, 2),
            "memory_mib_max": round(max(int(row.get("memory.current", 0)) for row in samples) / 2**20, 1),
            "threads_max": max(row["threads"] for row in samples),
            "pids_max": max(int(row.get("pids.current", 0)) for row in samples),
            "io_first": first.get("io.stat"), "io_last": last.get("io.stat"),
        })
    return extra


def report(work, destination):
    destination.mkdir(parents=True, exist_ok=True)
    timing = {}
    for name in STAGES:
        timing.update((row["trace"], row) for row in json_lines(work / f"{name}.api.jsonl"))
    db_trace = json_lines(work / "postgres.activity.jsonl")
    compute = json_lines(work / "encoder.compute.jsonl")
    encoder_http = json_lines(work / "encoder.http.jsonl")
    service_samples = {service: json_lines(work / f"{service}.resources.jsonl") for service in ("api", "ocr", "encoder")}
    result = {}
    entries = []
    for stage in STAGES:
        path = work / f"{stage}.campaign.json"
        if not path.exists():
            continue
        campaign = json.loads(path.read_bytes())
        study = result[stage] = {"mixed": {}, "hot": {}, "blocks": []}

        def measure(scope, name, groups):
            rows = [row for group in groups for row in group]
            summary = {**metrics(rows, timing), "rps": rate(groups)}
            for row in rows:
                observed = timing.get(row["trace"], {})
                entries.append({"stage": stage, "scope": scope, "profile": name, **row,
                                "latency_ms": round((row["ended"] - row["t"]) / MILLION, 4),
                                **{key: observed.get(key) for key in (*API_METRICS, "held_at_e5", "held_after_e5", "held")}})
            return summary

        for mode in "ABCD":
            blocks = [block for block in campaign["mixed"] if block["mode"] == mode]
            if not blocks:
                continue
            stock = measure("stock", mode, [block["stock"] for block in blocks])
            searches = measure("mixed_search", mode, [block["search"] for block in blocks])
            study["mixed"][mode] = {"stock": stock, "search": searches}
        for name, blocks in campaign["hot"].items():
            study["hot"][name] = measure("hot", name, blocks)

        a95 = study["mixed"]["A"]["stock"]["latency_ms"]["p95"]
        for mode, entry in study["mixed"].items():
            entry["stock_p95_ratio"] = round(entry["stock"]["latency_ms"]["p95"] / a95, 4)

        for block in campaign["mixed"]:
            rows = block["stock"]
            start, end = min(row["t"] for row in rows), max(row["ended"] for row in rows)
            actual_encode = [row for row in compute if row["query"] and overlap(row, {"t": start, "ended": end})]
            actual_ocr = [item for item in block["ocr"] if item["t"] is not None and item["ended"] is not None]
            db_samples = [row for row in db_trace if row["block"] == block["block"] and start <= row["t"] <= end]
            acquired = [row for row in encoder_http if row["t"] >= start and row["ended"] <= end]
            both_intervals = [{"t": max(ocr["t"], enc["t"]), "ended": min(ocr["ended"], enc["ended"])}
                              for ocr in actual_ocr for enc in actual_encode if overlap(ocr, enc)]
            study["blocks"].append({
                "block": block["block"], "mode": block["mode"], "window_ns": [start, end],
                "stock_p95_ms": quantiles([(row["ended"] - row["t"]) / MILLION for row in rows if row["http"] == 200])["p95"],
                "n_stock": len(rows), "ocr_finished": len(actual_ocr),
                "stock_overlaps_ocr": sum(any(overlap(row, item) for item in actual_ocr) for row in rows),
                "stock_overlaps_compute": sum(any(overlap(row, item) for item in actual_encode) for row in rows),
                "stock_overlaps_both": sum(any(overlap(row, item) for item in both_intervals) for row in rows),
                "e5_compute_ms": quantiles([(row["ended"] - row["t"]) / MILLION for row in actual_encode]),
                "e5_http_ms": quantiles([(row["ended"] - row["t"]) / MILLION for row in acquired if row["status"] == 200]),
                "e5_http_status": dict(Counter(str(row["status"]) for row in acquired)),
                "postgres": db_samples, "resources": {name: features(data, [(start, end)]) for name, data in service_samples.items()},
            })
        e5 = [row for row in entries if row["stage"] == stage and row["scope"] == "hot"]
        stage_start, stage_end = min(row["t"] for row in e5), max(row["ended"] for row in e5)
        study["hot_resources"] = {name: features(data, [(stage_start, stage_end)]) for name, data in service_samples.items()}
        q = study["hot"]["4"]
        q_mixed = study["mixed"]["D"]["search"]
        study["criteria"] = {
            "catalogue_hot4_p95_le_250ms": q["latency_ms"]["p95"] <= 250,
            "proofs_ge_95_percent": q["proofs"] / q["n"] >= .95,
            "catalogue_mixed4_p95_le_250ms": q_mixed["latency_ms"]["p95"] <= 250,
            "mixed4_proofs_ge_95_percent": q_mixed["proofs"] / q_mixed["n"] >= .95,
            "stock_mixed_p95_le_110_percent": all(
                entry["stock_p95_ratio"] <= 1.1 for mode, entry in study["mixed"].items() if mode != "A"),
            "observed_http_errors": sum(row["http"] != 200 for row in entries if row["stage"] == stage),
            "observed_timeout_fallbacks": sum(row.get("fallback") == "timeout" for row in entries if row["stage"] == stage),
        }
    hot = {stage: {row["trace"].split(".", 1)[1]: row for row in entries
                   if row["stage"] == stage and row["scope"] == "hot"} for stage in result}
    for stage, study in result.items():
        common = hot.get("before", {}).keys() & hot[stage].keys()
        study["paired_quality"] = {
            "pairs": len(common),
            "identical_candidates_in_rank_order": sum(hot["before"][key]["ranked"] == hot[stage][key]["ranked"]
                                                      for key in common),
            "identical_state": sum(hot["before"][key]["state"] == hot[stage][key]["state"] for key in common),
        }
    (destination / "summary.json").write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    if entries:
        columns = list(dict.fromkeys(key for row in entries for key in row))
        with (destination / "requests.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = DictWriter(stream, fieldnames=columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(entries)
    for stage, study in result.items():
        print(stage, {mode: (entry["stock"]["latency_ms"], entry["stock_p95_ratio"])
                      for mode, entry in study["mixed"].items()},
              {name: (entry["latency_ms"], entry["proofs"], entry["with_sql_during_e5"]) for name, entry in study["hot"].items()},
              study["criteria"])


if __name__ == "__main__":
    report(Path(sys.argv[1]), Path(sys.argv[2]))
