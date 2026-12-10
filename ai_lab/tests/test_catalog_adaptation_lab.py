from itertools import combinations
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ai_lab/scripts")]

from adaptation_attributes import improved_fields
from adaptation_data import CORPUS, read_split
from generate_adaptation_corpus import prepare
from app.modules.catalog.match_text import designation, fold


def test_generator_reproduces_every_frozen_file(tmp_path):
    prepare(tmp_path)
    for path in CORPUS.iterdir():
        assert path.read_bytes() == (tmp_path / path.name).read_bytes()


def test_partition_separation_and_heldout_families():
    names = ("train", "validation", "calibration", "test")
    splits = {name: read_split(name) for name in names}
    for a, b in combinations(names, 2):
        left, right = splits[a][1], splits[b][1]
        assert {row["source_group"] for row in left}.isdisjoint(row["source_group"] for row in right)
        assert {designation(row["description"]).normalized for row in left}.isdisjoint(
            designation(row["description"]).normalized for row in right)
        assert {fold(row["text"]) for row in left}.isdisjoint(fold(row["text"]) for row in right)

    catalogue, training, _ = splits["train"]
    trained = {product["id"] for product in catalogue["products"]}
    families = {product["family"] for product in catalogue["products"]}
    assert len(trained) == 24
    assert all(len(row["negative_near"]) == 2 and len(row["negative_easy"]) == 6 for row in training)
    assert all(row["expected"]["product_id"] in trained for row in training)
    reserved = [{product["id"] for product in splits[name][0]["products"]} - trained for name in names[1:]]
    assert [len(ids) for ids in reserved] == [4, 4, 16]
    assert all(a.isdisjoint(b) for a, b in combinations(reserved, 2))
    assert all(product["family"] not in families for product in splits["test"][0]["products"] if product["id"] in reserved[-1])


def test_manifest_refuses_modified_rows(tmp_path):
    prepare(tmp_path)
    path = tmp_path / "train.jsonl"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Empreinte invalide"):
        read_split("train", tmp_path)


def test_gold_spans_preserve_source_evidence():
    _, training, _ = read_split("train")
    for row in training:
        spans = row["spans"]
        start, end = spans["quantity"]
        assert fold(row["text"][start:end]) == row["expected"]["quantity"]
        start, end = spans["packaging"]
        assert row["text"][start:end].strip()


def test_extraction_preserves_arabic_spans_and_excludes_product_dimensions():
    text = "بغيت ٣ كراتين دفتر A4 ٩٦ صفحات"
    fields = improved_fields(text, "دفتر A4 ٩٦ صفحات")
    assert fields.quantity == "3" and fields.packaging == "CARTON"
    assert text[slice(*fields.quantity_span)] == "٣"
    assert text[slice(*fields.packaging_span)] == "كراتين"
    assert fields.attributes["format"] == "a4"
    assert fields.attributes["pages"] == "96"


def test_extraction_leaves_ambiguous_or_absent_quantity_empty():
    assert improved_fields("quantité 3 / 8 boîtes", "Cahier 96 pages").quantity is None
    field = improved_fields("Cahier 96 pages", "Cahier 96 pages")
    assert (field.quantity, field.packaging, field.quantity_span, field.packaging_span) == (None, None, None, None)


def test_extraction_uses_visible_ocr_unit_even_without_a_known_sku():
    text = "4 b0ites model inconnu"
    field = improved_fields(text, "model inconnu")
    assert field.quantity == "4" and field.packaging == "BOX"
    assert text[slice(*field.packaging_span)] == "b0ites"
