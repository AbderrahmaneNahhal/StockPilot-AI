from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ai_lab/scripts")]

from benchmark_retrieval import CORPUS, read_corpus
from app.modules.catalog.hybrid_rank import EncoderUnavailable, merge_candidates, reciprocal_ranks, with_lexical_fallback
from app.modules.catalog.matching import Candidate, MatchInput


def test_sources_fuse_by_rank_without_duplicate_or_cross_model_score_addition():
    a, b = uuid4(), uuid4()
    scores, evidence = reciprocal_ranks({"lexical": [{"product_id": a, "score": 5000}, {"product_id": b}],
                                        "semantic": [{"product_id": b, "cosine": .8}, {"product_id": b}]}, k=60)
    assert scores[b] == 1 / 62 + 1 / 61 and scores[b] > scores[a]
    assert evidence[b]["semantic"] == {"cosine": .8, "rank": 1}


def test_wrong_pages_never_gain_a_compatible_rank_and_visual_alone_returns_suggestions():
    key = uuid4()
    lexical = {"state": "UNKNOWN", "candidates": [], "proposed_product_id": None, "alerts": []}
    wrong = Candidate(key, "P48", "Cahier 48 pages")
    result = merge_candidates(MatchInput("Cahier 96 pages"), lexical, {"vision": [{"product_id": key, "similarity": .999}]},
                              lambda ids: [wrong], set())
    assert result["candidates"][0]["conflicts"] == ["pages"]
    assert result["state"] == "UNKNOWN" and result["proposed_product_id"] is None


def test_encoder_unavailable_and_timeout_preserve_baseline():
    baseline = {"state": "AMBIGUOUS", "candidates": ["untouched"]}

    def error(exc):
        raise exc

    assert with_lexical_fallback(baseline, lambda: error(TimeoutError())) == {**baseline, "fallback": "timeout"}
    assert with_lexical_fallback(baseline, lambda: error(EncoderUnavailable())) == {**baseline, "fallback": "encoder_unavailable"}


def test_visible_candidates_keep_the_lexical_proposal():
    original, rival = uuid4(), uuid4()
    candidate = {"product_id": original, "sku": "Z", "score": 80, "sources": {"validated_alias": 1}, "conflicts": []}
    baseline = {"state": "PROPOSED", "candidates": [candidate], "proposed_product_id": original, "alerts": []}
    channels = {"vision": [{"product_id": rival}], "semantic": [{"product_id": rival}]}
    result = merge_candidates(MatchInput(""), baseline, channels, lambda ids: [Candidate(rival, "A", "Autre")], set(), depth=1)
    assert result["candidates"][0]["product_id"] == original


def test_manifest_splits_and_reference_image_separation():
    products, queries, images = read_corpus(CORPUS)
    assert len(products["products"]) == 24
    assert {item["split"] for item in queries} == {"train", "validation", "calibration", "test"}
    assert {item["generalization"] for item in queries if item["generalization"]} == {"seen_product", "new_product", "heldout_family"}
    assert all(item["origin"] == "synthetic_render" for item in images)
