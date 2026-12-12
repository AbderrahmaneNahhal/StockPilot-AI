import json
from pathlib import Path
import sys
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from ai_lab.phase_2d.corpus import CORPUS, build
from ai_lab.phase_2d.metrics import decisions, reliability, risk_curve
from ai_lab.phase_2d.pipeline import grade, review
from ai_lab.phase_2d.policy import decide, fit_isotonic, fit_logistic, isotonic, sigmoid, tune
from app.modules.catalog.matching import Candidate, MatchPackaging, match


CONFIG = json.loads((ROOT / "ai_lab/configs/phase_2d/protocol.json").read_bytes())
SKU = "P2D-011"
PRODUCT = UUID(int=1)


class Catalogue:
    def brands(self, description):
        return set()

    def candidates(self, line):
        if "exotique" in line.description:
            return []
        carton = MatchPackaging(UUID(int=2), "Carton", "CARTON")
        box = MatchPackaging(UUID(int=3), "Boîte", "BOX")
        sources = {"sku": 1.} if line.reference == SKU else {"designation": 1.}
        candidate = Candidate(PRODUCT, SKU, "Stylo gel bleu", packs=(carton, box), sources=sources)
        if line.description == "stylo gel":
            candidate.sources = {"terms": .6}
            other = Candidate(UUID(int=4), "P2D-012", "Stylo gel rouge", packs=(carton, box), sources={"terms": .6})
            return [candidate, other]
        return [candidate]


def preview(value):
    return review(value, lambda line: match(line, Catalogue()), CONFIG)


def test_corpus_rebuild_matches_frozen_bytes(tmp_path):
    manifest = build(tmp_path)
    assert {name: part["orders"] for name, part in manifest["partitions"].items()} == {
        "development": 112, "calibration": 144, "test": 176,
    }
    assert (CORPUS / "manifest.json").read_bytes() == (tmp_path / "manifest.json").read_bytes()
    assert all((CORPUS / name).read_bytes() == (tmp_path / name).read_bytes() for name in manifest["sha256"])
    (tmp_path / "test.jsonl").write_bytes(b"modified")
    with pytest.raises(ValueError, match="Utiliser une nouvelle version"):
        build(tmp_path)


def test_calibration_functions_and_tie_aware_curves():
    knots = fit_isotonic([.1, .2, .2, .4, .8], [0, 1, 1, 0, 1])
    assert isotonic(knots, 0.) == 0.
    assert isotonic(knots, .3) == pytest.approx(2 / 3)
    assert isotonic(knots, 1.) == 1.
    intercept, weight = fit_logistic([(0.,), (0.,), (1.,), (1.,)], [0, 0, 1, 1], CONFIG["logistic"])
    assert sigmoid(intercept) < .25 and sigmoid(intercept + weight) > .75
    rows = [{"correct": True, "blockers": []}, {"correct": False, "blockers": [(1, "unknown_product")]}]
    table = reliability(rows, [.5, .5], 10)
    assert table["brier"] == .25 and table["ece"] == 0.
    assert table["bins"][5]["observed"] == {"num": 1, "den": 2, "rate": .5}
    assert risk_curve(rows, [.5, .5], False)["area"] == .5
    gated = risk_curve(rows, [.5, .5], True)
    assert gated["area"] == 0. and gated["coverage_max"]["rate"] == .5


def test_threshold_is_inclusive_and_empty_risk_is_undefined():
    rows = [{"correct": True, "unresolvable": False, "blockers": []},
            {"correct": False, "unresolvable": True, "blockers": [(1, "unknown_product")]}]
    assert tune(rows, [.8, .8], False, CONFIG)["threshold"] is None
    assert tune(rows, [.8, .8], True, CONFIG)["threshold"] == .8
    assert decide([], .8, .8)["decision"] == "ACCEPT"
    assert decide([], .799, .8)["decision"] == "ABSTAIN"
    assert decisions(rows, [decide([], .8, None)] * 2)["critical_risk"] == {"num": 0, "den": 0, "rate": None}
    assert decide([], float("nan"), .8)["reasons"][0]["code"] == "policy_unavailable"


@pytest.mark.parametrize(("raw", "state", "code"), [
    ("2 boîtes stylo gel", "CLARIFY", "ambiguous_product"),
    ("2 boîtes produit exotique", "ABSTAIN", "unknown_product"),
    ("stylo gel bleu", "CLARIFY", "missing_quantity"),
    ("2 stylo gel bleu", "CLARIFY", "missing_packaging"),
    ("2,5 boîtes stylo gel bleu", "CLARIFY", "invalid_quantity"),
    ("2 boîtes/cartons stylo gel bleu", "ABSTAIN", "conflicting_packaging"),
    ("2/3 boîtes stylo gel bleu", "ABSTAIN", "conflicting_quantity"),
    ("2 paquets P2D-011", "ABSTAIN", "product_conflict"),
    ("2 boîtes P2D-01", "CLARIFY", "partial_reference"),
    ("x" * 4001, "ABSTAIN", "extraction_error"),
])
def test_high_confidence_cannot_override_blockers(raw, state, code):
    predicted = preview(raw)
    answer = decide(predicted["blockers"], 1., .8)
    assert answer["decision"] == state
    assert code in {reason["code"] for reason in answer["reasons"]}
    assert answer["human_validation_required"] is True


def test_acceptance_preserves_raw_evidence_and_requires_human_review():
    raw = "Bonjour, ٤ علب P2D-011 ; 2 cartons stylo gel bleu"
    predicted = preview(raw)
    answer = decide(predicted["blockers"], 1., .8)
    assert answer["decision"] == "ACCEPT" and answer["human_validation_required"] is True
    assert predicted["text"] == raw
    assert [line["quantity"] for line in predicted["observed_lines"]] == ["4", "2"]
    for line in predicted["observed_lines"]:
        start, end = line["evidence"]["line"]
        assert raw[start:end] == line["original"]


def test_multiple_predictions_over_one_gold_anchor_are_extraction_errors():
    raw = "stylo gel bleu x 2 boîtes"
    expected = {"id": "unit", "origin": "unit", "group": "unit", "language": "fr", "difficulty": "hard",
                "scenario": "quantity_last", "formulation_family": "unit", "lines": [{
                    "start": 0, "end": len(raw), "sku": SKU, "quantity": "2", "packaging": "BOX", "status": "resolved",
                }]}
    scored = grade(expected, preview(raw))
    assert not scored["all_aligned"] and not scored["correct"]
