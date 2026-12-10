import json
from pathlib import Path
import sys

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "backend"), str(ROOT / "ai_lab/scripts")]

from app.modules.documents.engines import TextPage, Token
from app.modules.documents.schemas import HeaderValues, LineValues
from ai_lab.document_experiments.contracts import LabEvidence, LabExtraction, LabField
from ai_lab.document_experiments.fusion import combine, second_pass, trigger
from ai_lab.document_experiments.improve import order_word, perspective_coefficients
from ai_lab.document_experiments.llama import InferenceError, LlamaServer
from ai_lab.document_experiments.multimodal import table_fields, table_rows
from ai_lab.document_experiments.ppocr import choose_reading
from ai_lab.document_experiments.provenance import verify_cell
from ai_lab.document_experiments.structured import candidate_field, empty_group, follow_source, parse_response


def field(value, engine="tesseract", with_evidence=True):
    evidence = [LabEvidence(page=1, text=value, engine=engine, box=(.1, .2, .2, .3))] if with_evidence else []
    return LabField(value=value, raw=value, state="FOUND", evidence=evidence)


def sample(quantity="4"):
    header = empty_group(HeaderValues.model_fields)
    header.update(document_type=field("DELIVERY_NOTE"), supplier=field("Maison fictive"), number=field("D0009"), date=field("2026-10-01"))
    line = empty_group(LineValues.model_fields)
    line.update(reference=field("SKU-R451"), description=field("Porte-mines"), packaging=field("BOX"))
    if quantity is not None:
        line["quantity"] = field(quantity)
    return LabExtraction(header=header, lines=[line], pages=[])


def test_strict_vlm_json_rejects_duplicates_extra_and_numbers():
    payload = {"header": dict.fromkeys(HeaderValues.model_fields), "lines": []}
    assert parse_response(json.dumps(payload)).header.date is None
    with pytest.raises(ValueError):
        parse_response('{"header": {}, "lines": [], "lines": []}')
    with pytest.raises(ValueError):
        parse_response(json.dumps({**payload, "stock_change": 1}))
    payload["lines"].append({**dict.fromkeys(LineValues.model_fields), "quantity": 3})
    with pytest.raises(ValueError):
        parse_response(json.dumps(payload))


@pytest.mark.parametrize(("key", "text"), [("quantity", "-3"), ("quantity", "4 / 8"), ("discount", "125%"), ("packaging", "بوîte / carton")])
def test_invalid_values_abstain(key, text):
    claim = candidate_field(key, text)
    assert claim.state == "AMBIGUOUS" and claim.value is None and not claim.evidence


def test_bidirectional_spelling_follows_positions_and_does_not_guess():
    parts = [Token(char, (left, 0.2, left + .01, .22)) for char, left in zip("21-AZ", (.50, .47, .43, .36, .39), strict=True)]
    assert order_word(parts).text == "AZ-12"
    assert order_word([Token("X", (.3, .1, .32, .2)), Token("7", (.1, .5, .2, .6))]).text == "X7"


def test_geometry_inverse_maps_the_rectangle_corners():
    destination = [(0, 0), (200, 0), (200, 300), (0, 300)]
    source = [(12, 3), (219, 19), (209, 299), (4, 319)]
    a, b, c, d, e, f, g, h = perspective_coefficients(source, destination)
    for (x, y), actual in zip(destination, source, strict=True):
        assert ((a*x+b*y+c)/(g*x+h*y+1), (d*x+e*y+f)/(g*x+h*y+1)) == pytest.approx(actual)


def test_mixed_ocr_uses_the_latin_hypothesis_for_alphanumeric_codes():
    assert choose_reading(("XG-176B", .91), ("176", .98))[0] == "XG-176B"
    assert choose_reading(("Sana", .79), ("صندوق", .91))[0] == "صندوق"


def test_paddle_table_transcription_does_not_invent_geometry_or_fill_empty_cell():
    raw = "<fcel>Code<fcel>Quantité<fcel>Unité<nl><fcel>AB-33<ecel><fcel>Carton<nl>"
    row, = list(table_fields(table_rows(raw)))
    assert row["reference"].value == "AB-33" and row["quantity"].state == "MISSING"
    assert row["packaging"].value == "CARTON" and not row["packaging"].evidence


def test_unsupported_model_values_and_conflicts_are_review_proposals():
    original, alternative = sample(), sample("8")
    alternative.lines[0]["quantity"] = field("8", "qwen-vl", with_evidence=False)
    alternative.lines[0]["amount"] = field("999", "qwen-vl", with_evidence=False)
    alternative.lines.append({**alternative.lines[0], "reference": field("INVENTED", "qwen-vl", with_evidence=False),
                              "description": field("Valeur fantôme", "qwen-vl", with_evidence=False)})
    combined, signals = combine(original, alternative, [1], [1, 1])
    assert combined.lines[0]["quantity"].state == "AMBIGUOUS"
    assert combined.lines[0]["amount"].value is None and len(combined.lines) == 1
    assert [event["kind"] for event in signals] == ["conflict", "unverified_suggestion", "unmatched_line"]
    assert original.lines[0]["quantity"].value == "4"


def test_text_from_another_engine_only_corroborates_equal_values():
    assert not follow_source(field("9", with_evidence=False), field("3"), "qwen-vl").evidence
    assert follow_source(field("3", with_evidence=False), field("3"), "qwen-vl").evidence[0].engine == "tesseract"


def test_conditional_timeout_and_human_revision_keep_classic_reading():
    draft = sample(None)

    def timeout():
        raise InferenceError("MODEL_TIMEOUT")

    result, signals, reasons, failure = second_pass(draft, [1], timeout)
    assert result is draft and not signals and reasons == ["line_unconfirmed"] and failure == "MODEL_TIMEOUT"
    assert second_pass(draft, [1], timeout, has_human_revision=True)[-1] == "human_review_preserved"
    assert trigger(sample()) == []


def test_gpu_fallback_is_not_reported_as_a_gpu_run(tmp_path):
    root = tmp_path / "runtime"
    root.write_text("ggml backend: CPU only", encoding="utf-8")
    server = LlamaServer("qwen-vl", tmp_path, tmp_path, 2, 30, gpu_layers=99)
    server.log = root
    with pytest.raises(InferenceError, match="GPU_UNAVAILABLE"):
        server.effective_device()


def test_review_fills_only_a_missing_cell_corroborated_by_the_observed_column():
    page = TextPage(1, "tesseract", [
        Token("Réf", (.05, .2, .12, .22)), Token("Quantité", (.3, .2, .42, .22)), Token("Unité", (.70, .2, .78, .22)),
        Token("SKU-R451", (.05, .3, .16, .32)), Token("7", (.34, .3, .36, .32)), Token("Boîte", (.70, .3, .79, .32)),
    ], Image.new("RGB", (200, 280), "white"))
    anchor = LabEvidence(page=1, engine="tesseract", box=(.05, .3, .16, .32), text="SKU-R451")
    verified = verify_cell(page, anchor, "quantity", field("7", with_evidence=False))
    assert verified.evidence[0].box == (.34, .3, .36, .32)
    assert not verify_cell(page, anchor, "quantity", field("451", with_evidence=False)).evidence
    first, second = sample(None), sample(None)
    second.lines[0]["quantity"] = verified
    assert combine(first, second, [1], [1])[0].lines[0]["quantity"].value == "7"
    first.lines[0]["quantity"] = LabField(state="AMBIGUOUS", raw="4 / 8")
    assert combine(first, second, [1], [1])[0].lines[0]["quantity"].value is None
