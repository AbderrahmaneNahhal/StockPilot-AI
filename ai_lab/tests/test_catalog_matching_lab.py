from decimal import Decimal
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ai_lab/scripts")]

from app.modules.catalog.match_text import designation, packaging_unit, reference_key
from app.modules.catalog.order_text import parse_message
from benchmark_catalog_matching import align_document_rows
from matching_fixtures import CORPUS, load_manifest


@pytest.mark.parametrize("raw", ["Cahier grands carreaux 96p A4", "دفتر مربعات كبيرة ٩٦ صفحة A4",
                                 "Daftar moraba3at kbir 96 saf7a A4"])
def test_distinguishing_attributes_survive_normalization(raw):
    result = designation(raw)
    assert result.original == raw
    assert result.normalized == "cahier damier grand 96 pages a4" or result.normalized == "cahier grand damier 96 pages a4"
    assert result.attributes["pages"] == {"96"}
    assert result.attributes["grid"] == {"grand"}
    assert result.attributes["format"] == {"a4"}


def test_reference_unit_and_physical_dimensions_are_distinct():
    assert reference_key(" QA-١/02 ") == "qa-1/02"
    assert reference_key("QA-1/02") != reference_key("QA-102")
    assert packaging_unit("علبة") == "BOX"
    assert packaging_unit("carton / boîte") is None
    assert designation("Papier blanc 21×29,7 cm").attributes["dimensions"] == {"210x297"}


@pytest.mark.parametrize("message", ["3 cartons de cahiers 96 pages et 2 boîtes de stylos bleus",
                                     "Bghit 3 karton cahier 96p o 2 boitat stylo bleu",
                                     "بغيت ٣ كراتن دفتر مربعات و٢ علب أقلام زرقاء"])
def test_multilingual_draft_requires_explicit_commercial_quantities(message):
    first, second = parse_message(message)
    assert (first.quantity, first.packaging) == (Decimal(3), "CARTON")
    assert (second.quantity, second.packaging) == (Decimal(2), "BOX")
    assert not first.issues and not second.issues


def test_missing_and_invalid_quantities_remain_missing():
    lines = parse_message("96 pages grand format; 0 boîtes; -3 cartons de cahiers")
    assert all(line.quantity is None for line in lines)
    assert lines[1].packaging == "BOX" and "missing_description" in lines[1].issues


def test_frozen_synthetic_corpus_has_no_description_leakage():
    manifest, catalogue, orders = load_manifest(CORPUS)
    train = {designation(row["input"]["description"]).normalized for doc in manifest["documents"]
             if doc["split"] == "train" for row in doc["lines"]}
    test = {designation(row["input"]["description"]).normalized for doc in manifest["documents"]
            if doc["split"] == "test" for row in doc["lines"]}
    known = {row["id"] for row in catalogue["products"]}
    assert not train & test and len(test) >= 30 and len(orders) == 5
    assert sum(len(doc["lines"]) for doc in manifest["documents"] if doc["split"] == "test") == 40
    assert all(not row["expected"]["product_id"] or row["expected"]["product_id"] in known
               for doc in manifest["documents"] for row in doc["lines"])


def test_ocr_alignment_preserves_blank_reference_rows_and_ignores_false_rows():
    source = {"line_pages": [1, 1, 1, 1, 1], "line_centers_y": [372 / 842, 316 / 842, None, 379 / 842, .9]}
    assert align_document_rows(4, source) == {0: 1, 2: 0}
