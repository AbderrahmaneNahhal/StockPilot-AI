from decimal import Decimal
from typing import Callable

from evaluate_documents import align, equal

from ai_lab.document_experiments.contracts import LabExtraction, LabField
from ai_lab.document_experiments.structured import candidate_field


def trigger(result: LabExtraction) -> list[str]:
    view = result.values()
    header = view.header
    reasons = []
    names = ("document_type", "number", "date", "supplier")
    if header.document_type == "INVOICE":
        names += ("currency", "total_excl_tax", "tax", "total_incl_tax")
    if any(getattr(header, name) is None or not result.header[name].evidence for name in names):
        reasons.append("header_unconfirmed")
    if not view.lines or any(
        any(getattr(line, key) is None or not source[key].evidence for key in ("reference", "quantity", "packaging"))
        or line.quantity <= 0 or candidate_field("packaging", line.packaging).value is None
        for line, source in zip(view.lines, result.lines, strict=True)
    ):
        reasons.append("line_unconfirmed")
    if all(value is not None for value in (header.total_excl_tax, header.tax, header.total_incl_tax)) and abs(
        header.total_excl_tax + header.tax - header.total_incl_tax
    ) > Decimal("0.01"):
        reasons.append("total_conflict")
    if header.document_type == "INVOICE":
        for line in view.lines:
            if line.unit_price is None or line.amount is None or line.unit_price < 0 or line.amount < 0:
                reasons.append("line_price_unconfirmed")
                break
            if line.quantity is not None:
                net = line.quantity * line.unit_price * (1 - (line.discount or 0) / Decimal(100))
                if abs(net - line.amount) > Decimal("0.011"):
                    reasons.append("line_total_conflict")
                    break
    return reasons


def align_results(first, second, first_pages, second_pages):
    return align(first.values().model_dump(mode="json")["lines"], second.values().model_dump(mode="json")["lines"], first_pages, second_pages)


def combine(first: LabExtraction, second: LabExtraction, first_pages: list[int], second_pages: list[int]):
    result = first.model_copy(deep=True)
    signals = []

    def select(group, proposals, row=None):
        for name, offer in proposals.items():
            original = group[name]
            if offer.value is None:
                continue
            if original.value is None:
                if original.state == "MISSING" and offer.evidence and candidate_field(name, offer.value).value is not None:
                    group[name] = offer
                else:
                    signals.append({"line": row, "field": name, "kind": "unverified_suggestion", "proposal": offer.model_dump()})
            elif not equal(name, original.value, offer.value):
                signals.append({"line": row, "field": name, "kind": "conflict", "initial": original.model_dump(), "proposal": offer.model_dump()})
                group[name] = LabField(state="AMBIGUOUS", raw=original.raw, evidence=(original.evidence + offer.evidence)[:5])

    select(result.header, second.header)
    alignment = align_results(first, second, first_pages, second_pages)
    for row, other in alignment.items():
        select(result.lines[row], second.lines[other], row + 1)
    for extra in sorted(set(range(len(second.lines))) - set(alignment.values())):
        signals.append({"line": None, "page": second_pages[extra], "kind": "unmatched_line", "proposal": {
            key: field.model_dump() for key, field in second.lines[extra].items()
        }})
    return result, signals


def second_pass(first, first_pages, candidate: Callable, *, has_human_revision=False):
    if has_human_revision:
        return first, [], [], "human_review_preserved"
    reasons = trigger(first)
    if not reasons:
        return first, [], reasons, None
    from ai_lab.document_experiments.llama import InferenceError

    try:
        second, second_pages = candidate()
    except (InferenceError, TimeoutError) as error:
        return first, [], reasons, str(error).split(":", 1)[0]
    result, signals = combine(first, second, first_pages, second_pages)
    return result, signals, reasons, None
