"""Read-only review of a raw synthetic order, and scoring against sealed annotations."""

from decimal import Decimal
import re
from time import perf_counter

from app.modules.catalog.match_text import designation, fold, packaging_unit
from app.modules.catalog.matching import IDENTIFIERS, MatchInput
from app.modules.catalog.order_text import LEADING_NUMBER, PACK_PATTERN, QUANTITY, START, parse_message


REFERENCE = re.compile(r"(?<!\w)P2D-\d{2,3}(?!\w)", re.IGNORECASE)
QTY_CONFLICT = re.compile(rf"(?<![\w.]){QUANTITY}\s*(?:/|ou\b|ولا\b|أو\b)\s*{QUANTITY}(?!\w)", re.I)
PACK_CONFLICT = re.compile(rf"(?<!\w)({PACK_PATTERN})\s*(?:/|ou\b|ولا\b|أو\b)\s*({PACK_PATTERN})(?!\w)", re.I)
ALIASES = {"validated_alias", "supplier_alias"}


def bounded(value):
    return max(0., min(1., value))


def package(candidate):
    return candidate.get("packaging") or {}


def signals(draft, picked, candidates, blockers, established):
    sources = picked.get("sources", {})
    dense = picked.get("retrieval", {}).get("dense", {})
    compatible = bool(package(picked))
    viable = [item for item in candidates if not item["conflicts"] and item["product_id"] != picked.get("product_id")]
    margin = 0.
    if picked and not picked["conflicts"]:
        if not viable or IDENTIFIERS.intersection(sources):
            margin = 1.
        elif "rrf" in picked:
            margin = bounded((picked["rrf"] - viable[0]["rrf"]) * 61)
        else:
            margin = bounded((picked["score"] - viable[0]["score"]) / 30)
    return [
        bounded(max(sources.values(), default=0.)),
        bounded(dense.get("similarity", 0.)),
        bounded(picked.get("rrf", 0.) * 30.5),
        margin,
        float(bool(ALIASES.intersection(sources))),
        float(bool(IDENTIFIERS.intersection(sources))),
        float(compatible),
        float(draft.quantity is not None and draft.quantity == draft.quantity.to_integral_value()),
        float(bool(draft.description and draft.quantity is not None and draft.packaging)),
        float(not any(code.startswith("conflicting_") or code == "product_conflict" for code in blockers)),
        float(bool(sources) and not picked.get("unverified")),
        float(bool(established)),
    ]


def evidence(draft, offset, reference):
    spans = {"line": [offset, offset + len(draft.original)]}
    quantity = START.match(draft.original) or LEADING_NUMBER.match(draft.original)
    if quantity:
        spans["quantity"] = [offset + index for index in quantity.span("amount")]
        if "unit" in quantity.groupdict():
            spans["packaging"] = [offset + index for index in quantity.span("unit")]
    if reference and (ref := REFERENCE.search(draft.original)):
        spans["reference"] = [offset + index for index in ref.span()]
    if draft.description and (where := draft.original.find(draft.description)) >= 0:
        spans["description"] = [offset + where, offset + where + len(draft.description)]
    return spans


def inspect_line(draft, offset, match_line, config):
    refs = list(dict.fromkeys(hit.upper() for hit in REFERENCE.findall(draft.description)))
    reference = next(iter(refs), None)
    partial = bool(reference and len(reference) == len("P2D-00"))
    description = REFERENCE.sub("", draft.description).strip(" ()[]:-")
    match = match_line(MatchInput(description, reference if not partial else None, draft.packaging))
    candidates = match["candidates"]
    established = next((item for item in candidates if item["product_id"] == match["proposed_product_id"]), {})
    picked = established or (candidates[0] if candidates else {})
    blockers = []
    if len(refs) > 1 or match["state"] == "CONTRADICTORY" or picked.get("conflicts"):
        blockers.append("product_conflict")
    if match.get("fallback"):
        blockers.append("encoder_unavailable")
    if not draft.description:
        blockers.append("missing_description")
    if draft.quantity is None:
        blockers.append("missing_quantity")
    elif draft.quantity != draft.quantity.to_integral_value():
        blockers.append("invalid_quantity")
    if not draft.packaging:
        blockers.append("missing_packaging")
    elif picked and not package(picked) and "packaging" not in picked["conflicts"]:
        blockers.append("ambiguous_packaging")
    if partial:
        blockers.append("partial_reference")
    elif match["state"] == "AMBIGUOUS":
        blockers.append("ambiguous_product")
    elif match["state"] == "UNKNOWN" and draft.description:
        blockers.append("unknown_product")
    if picked.get("unverified") and not IDENTIFIERS.intersection(picked["sources"]):
        blockers.append("unverified_attributes")
    used = signals(draft, picked, candidates, blockers, established)
    if len(used) != len(config["features"]):
        raise ValueError("La configuration de confiance ne correspond pas aux signaux.")
    return {"original": draft.original, "description": description, "reference": reference,
            "quantity": str(draft.quantity) if draft.quantity is not None else None,
            "extracted_packaging": draft.packaging, "packaging": package(picked).get("unit"),
            "sku": picked.get("sku"), "existing_sku": established.get("sku"),
            "existing_packaging": package(established).get("unit"), "state": match["state"],
            "candidates": candidates, "candidate_top1": candidates[0]["sku"] if candidates else None,
            "alerts": match["alerts"], "fallback": match.get("fallback"), "features": used,
            "blockers": blockers, "evidence": evidence(draft, offset, reference)}


def review(raw, match_line, config, segments=None):
    """Supply segments only for the declared presegmented ablation."""
    started = perf_counter()
    lines, blockers = [], []
    if QTY_CONFLICT.search(raw):
        blockers.append((None, "conflicting_quantity"))
    for units in PACK_CONFLICT.finditer(fold(raw)):
        if packaging_unit(units[1]) != packaging_unit(units[2]):
            blockers.append((None, "conflicting_packaging"))
            break
    chunks = [(0, raw)] if segments is None else segments
    for start, chunk in chunks:
        try:
            parsed = parse_message(chunk)
        except (ValueError, ArithmeticError):
            blockers.append((None, "extraction_error"))
        else:
            cursor = 0
            for draft in parsed:
                position = chunk.find(draft.original, cursor)
                if position < 0:
                    blockers.append((None, "extraction_error"))
                    continue
                cursor = position + len(draft.original)
                observed = inspect_line(draft, start + position, match_line, config)
                lines.append(observed)
                blockers.extend((len(lines), code) for code in observed["blockers"])
    if not lines and not blockers:
        blockers.append((None, "extraction_error"))
    features = [min(values) for values in zip(*(line["features"] for line in lines), strict=True)] if lines else [
        0.] * len(config["features"])
    if any(code.startswith("conflicting_") for _, code in blockers):
        features[config["features"].index("consistent")] = 0.
    return {"text": raw, "observed_lines": lines, "blockers": blockers, "features": features,
            "pipeline_ms": (perf_counter() - started) * 1000}


def aligned(gold, observed):
    overlaps = []
    for wanted in gold:
        hits = []
        for index, actual in enumerate(observed):
            start, end = actual["evidence"]["line"]
            if max(start, wanted["start"]) < min(end, wanted["end"]):
                hits.append(index)
        overlaps.append(hits)
    assigned = [index for hits in overlaps for index in hits]
    return [observed[hits[0]] if len(hits) == 1 and assigned.count(hits[0]) == 1 else {} for hits in overlaps]


def grade(row, observed):
    expected = row["lines"]
    actual = observed["observed_lines"]
    fields = []
    for gold, prediction in zip(expected, aligned(expected, actual), strict=True):
        expected_quantity = gold["quantity"]
        got_quantity = prediction.get("quantity")
        sku_ok = prediction.get("sku") == gold["sku"] if gold["sku"] is not None else None
        qty_ok = (got_quantity is not None and Decimal(got_quantity) == Decimal(expected_quantity)
                  if expected_quantity is not None else None)
        pack_ok = prediction.get("packaging") == gold["packaging"] if gold["packaging"] is not None else None
        resolved = gold["status"] == "resolved"
        if pack_ok and gold["status"] == "incompatible_packaging":
            pack_ok = False
        fields.append({
            "aligned": bool(prediction), "sku": sku_ok, "quantity": qty_ok, "packaging": pack_ok,
            "extracted_packaging": (prediction.get("extracted_packaging") == gold["packaging"]
                                    if gold["packaging"] is not None else None),
            "top1": prediction.get("candidate_top1") == gold["sku"] if gold["sku"] is not None else None,
            "triplet": bool(sku_ok and qty_ok and pack_ok) if resolved else None,
            "existing_triplet": bool(prediction.get("existing_sku") == gold["sku"] and qty_ok
                                     and prediction.get("existing_packaging") == gold["packaging"]) if resolved else None,
        })
    unresolvable = any(line["status"] != "resolved" for line in expected)
    all_aligned = len(expected) == len(actual) and all(item["aligned"] for item in fields)
    return {**observed, "id": row["id"], "origin": row["origin"], "group": row["group"], "language": row["language"],
            "difficulty": row["difficulty"], "scenario": row["scenario"], "formulation_family": row["formulation_family"],
            "expected": expected, "fields": fields, "unresolvable": unresolvable,
            "all_aligned": all_aligned, "correct": all_aligned and all(item["triplet"] is True for item in fields),
            "existing_correct": all_aligned and all(item["existing_triplet"] is True for item in fields),
            "existing_accept": bool(actual) and all(line["existing_sku"] and line["quantity"] and
                                                    line["existing_packaging"] for line in actual)}
