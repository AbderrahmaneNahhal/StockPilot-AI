import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai_lab/scripts"))

from evaluate_documents import align, edit_distance, equal


def test_metrics_preserve_decimal_value_and_unicode_marks():
    assert edit_distance("مورد", "ورد") == 1
    assert equal("quantity", "1.200", "1.2")
    assert equal("description", "  Cafe\u0301 ", "Café")
    assert not equal("reference", "O01", "001")


def test_line_alignment_is_page_local_and_one_to_one():
    truth = [{"reference": "A", "description": "Cahier A4"}, {"reference": "A", "description": "Cahier A5"}]
    guesses = [{"reference": "A", "description": "Cahier A5"}, {"reference": "4", "description": "Cahier A4"}]
    assert align(truth, guesses, [1, 2], [2, 1]) == {1: 0, 0: 1}
    assert align(truth, guesses[:1], [1, 2], [1]) == {0: 0}
