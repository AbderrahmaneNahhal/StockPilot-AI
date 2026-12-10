"""Check the real authenticated retrieval route in the isolated recipe."""

import argparse
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "http://127.0.0.1:58081/api/v1"
QUERY = "مقص مكتب 21 cm"


def run(config, output, fallback):
    settings = json.loads(config.read_bytes())
    if settings["database"] != "stockpilot_e2e_documents_demo_test":
        raise ValueError("Recette documentaire isolée requise.")
    request = Request(BASE + "/auth/login", data=json.dumps(settings["accounts"]["STOCK_MANAGER"]).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=5) as reply:
        login = json.load(reply)
    headers = {"Authorization": "Bearer " + login["access_token"]}
    elapsed = []
    for position in range((3 if fallback else 20) + 2):
        started = perf_counter()
        with urlopen(Request(BASE + "/products/intelligent-search?" + urlencode({"q": QUERY}), headers=headers), timeout=3) as reply:
            result = json.load(reply)
        duration = (perf_counter() - started) * 1000
        if position >= 2:
            elapsed.append(duration)
        if fallback:
            assert result["fallback"] in {"encoder_unavailable", "timeout"}
        else:
            assert any(row["sku"] == "QA2B-SCISL" and row.get("retrieval", {}).get("dense") for row in result["candidates"])
        assert result["proposed_product_id"] is None
    with urlopen(BASE + "/ready", timeout=3) as reply:
        assert reply.status == 200
    with urlopen(Request(BASE + "/products/intelligent-search?" + urlencode({"q": "QA2B-FOLDER"}), headers=headers), timeout=3) as reply:
        assert json.load(reply)["state"] == "EXACT"
    if fallback:
        query = urlencode({"q": "Cahier 96p grands carreaux A4 Alméa"})
        with urlopen(Request(BASE + "/products/intelligent-search?" + query, headers=headers), timeout=3) as reply:
            baseline = json.load(reply)
        assert baseline["fallback"] in {"encoder_unavailable", "timeout"}
        assert any(row["sku"] == "QA23-N96G" for row in baseline["candidates"])
    report = {"fallback": fallback, "samples": len(elapsed), "p50_ms": median(elapsed),
              "p95_ms": sorted(elapsed)[ceil(len(elapsed) * .95) - 1], "backend_ready": True, "exact_sku_preserved": True}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fallback", action="store_true")
    args = parser.parse_args()
    run(args.config, args.output, args.fallback)
