"""Fixture-only extractive extension of answers.v2, with signed documentary scope."""

from decimal import Decimal, localcontext
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field, model_validator

from packages.contracts.answers_v2 import Answer, EvidenceBundle, PassageEvidence, Question, Subanswer
from packages.contracts.tools_v1 import Quantity, VisibleOption
from packages.contracts.v1 import Contract


class ProductBinding(Contract):
    product_id: UUID
    family: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")


class DocumentScope(Contract):
    collection: str = Field(pattern=r"^technical-[a-z0-9-]{1,38}$")
    role: Literal["admin", "stock", "commercial"]
    channel: Literal["all"] = "all"
    bindings: tuple[ProductBinding, ...] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.bindings}) != len(self.bindings):
            raise ValueError("Périmètre documentaire ambigu.")
        return self

    def family(self, product_id):
        return next((item.family for item in self.bindings if item.product_id == product_id), None)


class ScopedQuestion(Question):
    scope: DocumentScope


class ExtractivePassage(PassageEvidence):
    fragment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    edition: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")
    section: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,47}$")
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def exact_interval(self):
        if (self.end - self.start != len(self.excerpt) or self.locator != f"{self.section}:{self.start}-{self.end}"
                or self.evidence_id != uuid5(NAMESPACE_URL, self.fragment_id)):
            raise ValueError("Citation incohérente avec les offsets canoniques.")
        return self


class ExtractiveEvidence(EvidenceBundle):
    passages: tuple[ExtractivePassage, ...] = Field(default=(), max_length=6)


def render(topic, evidence):
    if topic == "returns":
        return "\n".join(passage.excerpt for passage in evidence.passages)
    label = "Conditionnement" if topic == "packaging" else "Stock disponible"
    fact = evidence.facts[0]
    return f"{label} : {format(fact.amount, 'f')} {fact.unit}."


class ExtractivePart(Subanswer):
    evidence: ExtractiveEvidence = ExtractiveEvidence()
    text: str | None = Field(default=None, max_length=6000)
    retrieval_mode: Literal["hybrid", "lexical_fallback"] | None = None
    reason: Literal["product_unavailable", "location_required", "packaging_required", "product_ambiguous",
                    "tool_unavailable", "document_unavailable", "conflicting_policies", "generation_unavailable"] | None = None

    @model_validator(mode="after")
    def grounded_text(self):
        if self.status == "available":
            if self.reason or (self.topic != "returns" and len(self.evidence.facts) != 1) or self.text != render(self.topic, self.evidence):
                raise ValueError("Restitution extractive incohérente avec les preuves.")
        elif self.text is not None or self.reason is None:
            raise ValueError("Une sous-réponse indisponible exige un motif et aucune affirmation.")
        if bool(self.retrieval_mode) != (self.topic == "returns" and self.status == "available"):
            raise ValueError("Mode documentaire incohérent.")
        return self


class Conversion(Contract):
    packaging_id: UUID
    location_id: UUID
    snapshot_id: UUID
    pack_unit: str = Field(min_length=1, max_length=20)
    whole_packs: int = Field(ge=0)
    remainder: Quantity


class ExtractiveAnswer(Answer):
    parts: tuple[ExtractivePart, ...] = Field(min_length=1, max_length=3)
    product: VisibleOption | None = None
    conversion: Conversion | None = None

    @model_validator(mode="after")
    def grounded_product_and_conversion(self):
        if not self.fixture or (any(part.status == "available" for part in self.parts) and not self.product):
            raise ValueError("Les preuves exigent un produit résolu dans la recette.")
        if self.conversion:
            facts = {part.topic: part.evidence.facts[0] for part in self.parts if part.evidence.facts}
            pack, stock = facts.get("packaging"), facts.get("stock")
            if not pack or not stock or pack.amount <= 0 or pack.unit != stock.unit:
                raise ValueError("Conversion sans preuves compatibles.")
            if (pack.snapshot_id != stock.snapshot_id or pack.snapshot_id != self.conversion.snapshot_id
                    or pack.observed_at != stock.observed_at):
                raise ValueError("Conversion hors snapshot.")
            with localcontext() as ctx:
                ctx.prec = 64
                count, remainder = divmod(stock.amount, pack.amount)
            if Decimal(self.conversion.whole_packs) != count or self.conversion.remainder != remainder:
                raise ValueError("Conversion numérique incorrecte.")
        return self


class CitationCheck(Contract):
    request_id: UUID
    scope: DocumentScope
    product_id: UUID
    passages: tuple[ExtractivePassage, ...] = Field(min_length=1, max_length=6)


class CitationCheckResult(Contract):
    request_id: UUID
    valid: bool
