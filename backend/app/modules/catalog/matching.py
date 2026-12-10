from dataclasses import dataclass, field
from typing import Literal, Protocol
from uuid import UUID

from app.modules.catalog.match_text import designation, packaging_unit, product_attributes

MatchState = Literal["EXACT", "PROPOSED", "AMBIGUOUS", "UNKNOWN", "CONTRADICTORY"]
IDENTIFIERS = frozenset({"sku", "barcode", "supplier_reference"})
WEIGHTS = {"sku": 100, "barcode": 100, "supplier_reference": 100, "supplier_alias": 85,
           "validated_alias": 80, "supplier_designation": 72, "designation": 70,
           "trigram": 45, "terms": 48, "manual": 0}


@dataclass(frozen=True)
class MatchInput:
    description: str = ""
    reference: str | None = None
    packaging: str | None = None
    supplier_id: UUID | None = None


@dataclass(frozen=True)
class MatchPackaging:
    id: UUID
    name: str
    unit: str


@dataclass
class Candidate:
    id: UUID
    sku: str
    name: str
    brand: str | None = None
    facts: dict[str, str] = field(default_factory=dict)
    packs: tuple[MatchPackaging, ...] = ()
    sources: dict[str, float] = field(default_factory=dict)
    packaging_hints: dict[str, set[UUID]] = field(default_factory=dict)


class CandidateSource(Protocol):
    def candidates(self, line: MatchInput) -> list[Candidate]: ...
    def brands(self, description: str) -> set[str]: ...


def rank_candidate(candidate: Candidate, line: MatchInput, query, brands: set[str]) -> dict:
    attributes = product_attributes(candidate.name, candidate.facts, candidate.brand)
    expected = {**query.attributes, **({"brand": brands} if brands else {})}
    conflicts, compatible, unverified = [], [], []
    for key, values in expected.items():
        actual = attributes.get(key)
        if len(values) > 1 or (actual and values.isdisjoint(actual)):
            conflicts.append(key)
        elif actual and len(actual) == 1:
            compatible.append(key)
        else:
            unverified.append(key)

    source = candidate.sources
    hint_sets = [ids for method, ids in candidate.packaging_hints.items() if method in source and ids]
    label = designation(line.packaging).normalized
    unit = packaging_unit(line.packaging)
    packs = [pack for pack in candidate.packs if all(pack.id in ids for ids in hint_sets)]
    if label:
        named = [pack for pack in packs if designation(pack.name).normalized == label]
        packs = named or [pack for pack in packs if unit and (unit == pack.unit or unit == packaging_unit(pack.name))]
    if not packs and (label or hint_sets):
        conflicts.append("packaging")
    if not label and not hint_sets:
        packs = []
    packaging = packs[0] if len(packs) == 1 else None

    weight = max((WEIGHTS[method] + strength * (10 if method in {"trigram", "terms"} else 0)
                  for method, strength in source.items()), default=0)
    score = round(weight + 2 * len(compatible) + bool(packaging), 3)
    return {"product_id": candidate.id, "sku": candidate.sku, "name": candidate.name,
            "score": score, "sources": source, "compatible": compatible, "unverified": unverified,
            "conflicts": conflicts, "packaging": {"id": packaging.id, "label": packaging.name,
                                                 "unit": unit or packaging_unit(packaging.name) or packaging.unit}
            if packaging else None}


def match(line: MatchInput, source: CandidateSource) -> dict:
    query = designation(line.description)
    brands = source.brands(line.description) if query.normalized else set()
    return classify(line, query, [rank_candidate(item, line, query, brands) for item in source.candidates(line)])


def classify(line: MatchInput, query, ranked: list[dict]) -> dict:
    explicit = [item for item in ranked if IDENTIFIERS.intersection(item["sources"])]
    viable = sorted((item for item in ranked if not item["conflicts"]),
                    key=lambda item: (-item["score"], item["sku"]))
    blocked = sorted((item for item in ranked if item["conflicts"]), key=lambda item: (-item["score"], item["sku"]))
    selected, alerts = None, []
    state: MatchState = "UNKNOWN"
    if explicit:
        ids = {item["product_id"] for item in explicit}
        independent = {item["product_id"] for item in viable if not item["unverified"] and
                       ({"designation", "supplier_alias", "validated_alias", "supplier_designation"} & item["sources"].keys())}
        if len(ids) > 1 or explicit[0]["conflicts"] or (independent and not ids.intersection(independent)):
            state = "CONTRADICTORY"
            alerts.append("identifier_conflict")
        else:
            state, selected = "EXACT", explicit[0]["product_id"]
    elif line.reference and ranked:
        state = "CONTRADICTORY"
        alerts.append("unknown_reference")
    elif viable:
        first = viable[0]
        if len(viable) > 1 and (first["score"] - viable[1]["score"] < 9 or
                                not (query.attributes.keys() - {"family", "ruling"}) and
                                "terms" in first["sources"] and "terms" in viable[1]["sources"]):
            state = "AMBIGUOUS"
        else:
            state, selected = "PROPOSED", first["product_id"]
    elif blocked:
        state = "CONTRADICTORY"
        alerts.append("incompatible_attributes")
    if line.reference and not explicit and "unknown_reference" not in alerts:
        alerts.append("unknown_reference")
    if not line.packaging:
        alerts.append("missing_packaging")
    # Explicit evidence remains visible even when a conflict blocks the proposal.
    candidates = sorted(viable + blocked, key=lambda item: (item not in explicit, bool(item["conflicts"]), -item["score"], item["sku"]))
    return {"state": state, "original": query.original, "normalized": query.normalized, "language": query.language,
            "proposed_product_id": selected, "candidates": candidates[:8], "alerts": alerts}
