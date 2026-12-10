"""Read-only attribution of Phase 2B and recorded OCR errors."""

import argparse
from collections import Counter
import json
from pathlib import Path

from adaptation_data import LAB, RUNS, save_json

DOCS = LAB.parent / "docs"


def read(name):
    return json.loads((DOCS / name).read_bytes())


def diagnose():
    result = read("phase_2b_results/comparaison.json")
    reports = {}
    for mode in ("lexical", "e5-hybrid", "bge-hybrid"):
        entries = [row for row in result["rows"] if row["corpus"] == "challenge" and row["mode"] == mode]
        known = [row for row in entries if row["expected"]["product_id"]]
        proposed = [row for row in entries if row["match"]["proposed_product_id"]]
        correct_top = [row for row in known if row["rank"] == 1]
        top_without_selection = [row for row in correct_top if row["match"]["proposed_product_id"] != row["expected"]["product_id"]]
        wrong = [row for row in proposed if row["incorrect_proposal"]]
        reports[mode] = {"queries": len(entries), "known": len(known), "proposals": len(proposed),
                         "wrong_proposals": len(wrong), "wrong_proposal_ids": [row["id"] for row in wrong],
                         "unknowns": sum(row["expected"]["state"] == "UNKNOWN" for row in entries),
                         "false_unknowns": sum(row["expected"]["state"] == "UNKNOWN" for row in wrong),
                         "not_in_top5": [row["id"] for row in known if row["rank"] is None or row["rank"] > 5],
                         "below_top1_in_top5": [row["id"] for row in known if 2 <= (row["rank"] or 0) <= 5],
                         "top1_without_selection": {"count": len(top_without_selection),
                            "causes": Counter(row["match"]["state"] for row in top_without_selection)},
                         "contradictory_reference": [row["id"] for row in entries if "identifier_conflict" in row["match"]["alerts"]],
                         "by_language": {language: {"known": sum(row["language"] == language for row in known),
                                          "top1": sum(row["language"] == language for row in correct_top)}
                                         for language in sorted({row["language"] for row in known})}}
    old_ocr = read("phase_2a_3_results/matching.json")
    rows = [row for row in old_ocr["rows"] if row["origin"] == "ocr" and row["mode"] == "full"]
    return {"phase2b": reports, "ocr_regression": {"rows": len(rows), "missing": sum(not row["line_extracted"] for row in rows),
            "field_errors": dict(Counter(field for row in rows for field, wrong in row["ocr_errors"].items() if wrong))}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RUNS / "diagnostic-phase2b.json")
    save_json(parser.parse_args().output, diagnose())
