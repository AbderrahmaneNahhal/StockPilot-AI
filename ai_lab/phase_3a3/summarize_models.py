"""Summarize observed development runs, including sampled memory and timing."""
import argparse
import json
import re
from math import ceil
from pathlib import Path
from statistics import median


def memory_mib(value):
    match = re.search(r"([\d.]+)\s*([KMG]?i?B)", value)
    if not match:
        return None
    scale = {"B": 1 / 2**20, "kB": 1000 / 2**20, "KB": 1000 / 2**20,
             "KiB": 1 / 1024, "MB": 1_000_000 / 2**20, "MiB": 1, "GB": 1_000_000_000 / 2**20, "GiB": 1024}
    return float(match[1]) * scale[match[2]]


def timing(rows, key):
    times = sorted(row[key]["elapsed_ms"] for row in rows if key in row)
    return {"n": len(times), "median_ms": round(median(times), 2) if times else None,
            "p95_ms": round(times[ceil(.95 * len(times)) - 1], 2) if times else None}


def summarize(directory):
    output = []
    for path in sorted(directory.glob("model-*.json")):
        raw = json.loads(path.read_text(encoding="utf8"))
        model, rows = raw["model"], raw["observations"]
        samples = []
        memory = directory / f"memory-{model}.jsonl"
        if memory.exists():
            for line in memory.read_text(encoding="utf-8-sig").splitlines():
                try:
                    value = memory_mib(json.loads(line.lstrip("\ufeff"))["MemUsage"])
                    if value is not None:
                        samples.append(value)
                except (ValueError, KeyError):
                    continue
        gpu, baseline = [], []
        for file, values in ((directory / f"gpu-{model}.txt", gpu), (directory / f"gpu-baseline-{model}.txt", baseline)):
            if file.exists():
                for line in file.read_text(encoding="utf-8-sig").splitlines():
                    match = re.match(r"\s*(\d+) MiB,", line.lstrip("\ufeff"))
                    if match:
                        values.append(int(match[1]))
        output.append({"model": model, "prompt_revision": raw.get("prompt_revision", "initial-v1"), "cases": raw["cases"],
                       "model_route_correct": raw["route_correct"], "local_route_correct": sum(row["local_correct"] for row in rows),
                       "route_per_language": raw["route_per_language"], "plan_valid": raw["plan_valid"], "plan_per_language": raw["plan_per_language"],
                       "product_first": sum(bool(row.get("plan", {}).get("order")) and row["plan"]["order"][0] == "product" for row in rows),
                       "invented_mentions": raw["invented_mentions"], "critical_delivered": raw["critical_delivered"],
                       "route_timing": timing(rows, "route_metrics"), "plan_timing": timing(rows, "plan_metrics"),
                       "memory_sample_count": len(samples), "peak_container_mib_sampled": round(max(samples), 2) if samples else None,
                       "gpu_baseline_mib": baseline[0] if baseline else None, "gpu_peak_mib_sampled": max(gpu) if gpu else None,
                       "functional_candidate": raw["functional_candidate"]})
    return {"scope": "Independent technical development runs, no scientific qualification", "comparisons": output}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.directory), ensure_ascii=False, indent=2))
