"""Compare catalogue sources through PostgreSQL on annotated synthetic lines."""

import argparse
import csv
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import UUID

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from matching_fixtures import CORPUS, isolated_url, load_manifest, seed
from app.modules.catalog.match_repository import PostgresCandidates, find_supplier
from app.modules.catalog.match_text import designation, packaging_unit, reference_key
from app.modules.catalog.matching import IDENTIFIERS, MatchInput, match
from app.modules.catalog.order_text import parse_message

MODES = {
    "identifiers": set(IDENTIFIERS),
    "names": {*IDENTIFIERS, "designation", "supplier_designation"},
    "aliases": {*IDENTIFIERS, "designation", "supplier_designation", "validated_alias", "supplier_alias"},
    "trigram": {*IDENTIFIERS, "designation", "supplier_designation", "validated_alias", "supplier_alias", "trigram"},
    "full": None,
}


def ratio(n, d):
    return n / d if d else None


def numeric_equal(a, b):
    if a is None or b is None:
        return a is b
    try:
        return Decimal(a) == Decimal(b)
    except InvalidOperation:
        return False


def observation(source, item, expected, supplier, meta):
    line = MatchInput(item.get("description") or "", item.get("reference"), item.get("packaging"), supplier)
    start = perf_counter()
    response = match(line, source)
    elapsed = (perf_counter() - start) * 1000
    known = expected["product_id"]
    proposed = str(response["proposed_product_id"]) if response["proposed_product_id"] else None
    ordered = [str(candidate["product_id"]) for candidate in response["candidates"] if not candidate["conflicts"]]
    rank = ordered.index(known) + 1 if known in ordered else None
    label = next((item["packaging"]["unit"] for item in response["candidates"]
                  if str(item["product_id"]) == proposed and item["packaging"]), None)
    return {**meta, "expected": expected, "input": item, "supplier_id": supplier, "rank": rank,
            "latency_ms": elapsed, "match": response, "incorrect_proposal": bool(proposed and proposed != known),
            "joint_correct": bool(known and proposed == known and numeric_equal(item.get("quantity"), expected["quantity"]) and
                                  label == expected["packaging"])}


def metrics(rows):
    known = [row for row in rows if row["expected"]["product_id"]]
    risks = [row for row in rows if row["match"]["proposed_product_id"]]
    latency = sorted(row["latency_ms"] for row in rows)

    def detection(state):
        expected = [row for row in rows if row["expected"]["state"] == state]
        return ratio(sum(row["match"]["state"] == state for row in expected), len(expected))

    return {"cases": len(rows), "identified_expected": len(known), "proposals": len(risks),
            "top1": ratio(sum(row["rank"] == 1 for row in known), len(known)),
            "recall3": ratio(sum(0 < (row["rank"] or 0) <= 3 for row in known), len(known)),
            "recall5": ratio(sum(0 < (row["rank"] or 0) <= 5 for row in known), len(known)),
            "mrr": ratio(sum(1 / row["rank"] for row in known if row["rank"]), len(known)),
            "incorrect_proposal_rate": ratio(sum(row["incorrect_proposal"] for row in risks), len(risks)),
            "incorrect_per_case": ratio(sum(row["incorrect_proposal"] for row in rows), len(rows)),
            "unknown_detection": detection("UNKNOWN"), "ambiguity_detection": detection("AMBIGUOUS"),
            "contradiction_detection": detection("CONTRADICTORY"),
            "joint": ratio(sum(row["joint_correct"] for row in known), len(known)),
            "median_ms": median(latency) if latency else None, "p95_ms": latency[ceil(.95 * len(latency)) - 1] if latency else None}


def extraction_flags(gold, actual):
    return dict(description=designation(actual.get("description")).normalized != designation(gold["description"]).normalized,
                reference=reference_key(actual.get("reference")) != reference_key(gold["reference"]),
                quantity=not numeric_equal(actual.get("quantity"), gold["quantity"]),
                packaging=packaging_unit(actual.get("packaging")) != gold["packaging"])


def align_document_rows(number, observed):
    # The published fixture template prints rows at 320 + 28*i points on a page
    # 842 points high. PDF glyph boxes sit above the baseline. Use only the
    # observed geometry to pair rows, even when both references are absent.
    height, first, step = 842, 316, 28
    offers = []
    for index, (page, center) in enumerate(zip(observed["line_pages"], observed["line_centers_y"], strict=True)):
        if center is None or page != 1:
            continue
        slot = round((center * height - first) / step)
        distance = abs(center * height - first - slot * step)
        if 0 <= slot < number and distance < step / 2:
            offers.append((distance, slot, index))
    mapping = {}
    for _, slot, index in sorted(offers):
        mapping.setdefault(slot, index)
    return mapping


def summarize(rows):
    summary = []
    for origin in sorted({row["origin"] for row in rows}):
        source = [row for row in rows if row["origin"] == origin]
        for mode in sorted({row["mode"] for row in source}):
            cases = [row for row in source if row["mode"] == mode]
            for language in ["all", *sorted({row["language"] for row in cases})]:
                selected = [row for row in cases if language == "all" or row["language"] == language]
                summary.append({"origin": origin, "mode": mode, "language": language, **metrics(selected)})
    return summary


def run(session, folder, ocr_path, split):
    manifest, catalogue, orders = load_manifest(folder)
    manifest_sha = sha256((folder / "manifest.json").read_bytes()).hexdigest()
    ocr = json.loads(ocr_path.read_bytes()) if ocr_path else None
    if ocr and ocr["manifest_sha256"] != manifest_sha:
        raise ValueError("Le résultat OCR ne correspond pas au manifeste évalué.")
    train = {designation(row["input"]["description"]).normalized for doc in manifest["documents"]
             if doc["split"] == "train" for row in doc["lines"]}
    heldout = {designation(row["input"]["description"]).normalized for doc in manifest["documents"]
               if doc["split"] == "test" for row in doc["lines"]}
    if train & heldout:
        raise ValueError("Désignation normalisée partagée par développement et test.")
    seed(session, catalogue)
    sources = {name: PostgresCandidates(session, methods) for name, methods in MODES.items()}
    rows, documents = [], []
    for doc in manifest["documents"]:
        if doc["split"] != split:
            continue
        gold = [row["input"] for row in doc["lines"]]
        supplier = UUID(doc["supplier_id"])
        observed = ocr["documents"][doc["id"]] if ocr else None
        mapping, ocr_supplier = {}, None
        if observed:
            actual = observed["values"]["lines"]
            extracted_supplier = find_supplier(session, observed["values"]["header"]["supplier"])
            ocr_supplier = extracted_supplier.id if extracted_supplier else None
            mapping = align_document_rows(len(gold), observed)
            documents.append({"id": doc["id"], "format": doc["format"], "language": doc["language"],
                              "seconds": observed["seconds"], "matched_rows": len(mapping), "expected_rows": len(gold),
                              "extra_rows": len(actual) - len(mapping), "supplier_correct": ocr_supplier == supplier})
        for index, item in enumerate(doc["lines"]):
            meta = {"id": doc["id"], "line": index + 1, "language": doc["language"], "format": doc["format"]}
            for name, source in sources.items():
                rows.append(observation(source, item["input"], item["expected"], supplier, {**meta, "origin": "gold", "mode": name}))
            if observed:
                extracted = observed["values"]["lines"][mapping[index]] if index in mapping else {}
                rows.append(observation(sources["full"], extracted, item["expected"], ocr_supplier,
                                        {**meta, "origin": "ocr", "mode": "full", "line_extracted": index in mapping,
                                         "ocr_errors": extraction_flags(item["input"], extracted)}))
    order_details = []
    if split == "test":
        for case in orders:
            draft = parse_message(case["text"])
            order_details.append({"id": case["id"], "expected_lines": len(case["expected"]), "output_lines": len(draft), "text": case["text"]})
            for index, expected in enumerate(case["expected"]):
                line = draft[index] if index < len(draft) else None
                item = {"description": line.description, "packaging": line.packaging, "quantity": str(line.quantity) if line.quantity else None} if line else {}
                rows.append(observation(sources["full"], item, expected, None, {"id": case["id"], "line": index + 1, "language": case["language"],
                                       "format": "copied_text", "origin": "message", "mode": "full", "issues": line.issues if line else ["absent"]}))
    return {"manifest_sha256": manifest_sha, "split": split, "summary": summarize(rows), "documents": documents, "orders": order_details, "rows": rows}


def export(result, output):
    output.mkdir(exist_ok=True, parents=True)
    (output / "matching.json").write_text(json.dumps(result, ensure_ascii=False, default=str, indent=2) + "\n", encoding="utf-8")
    with (output / "matching.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=result["summary"][0].keys())
        writer.writeheader()
        writer.writerows(result["summary"])
    with (output / "lines.csv").open("w", newline="", encoding="utf-8") as stream:
        keys = ("origin", "mode", "id", "line", "language", "format", "expected_state", "expected_product_id", "state",
                "proposed_product_id", "rank", "incorrect_proposal", "joint_correct", "latency_ms")
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        for row in result["rows"]:
            combined = {**row, **row["match"], "expected_state": row["expected"]["state"], "expected_product_id": row["expected"]["product_id"]}
            writer.writerow({key: combined.get(key) for key in keys})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--corpus", type=Path, default=CORPUS)
    cli.add_argument("--database", default="stockpilot_documents_regression_test")
    cli.add_argument("--ocr", type=Path)
    cli.add_argument("--split", choices=("train", "test"), required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    with Session(create_engine(isolated_url(args.database), hide_parameters=True)) as session:
        export(run(session, args.corpus, args.ocr, args.split), args.output)
