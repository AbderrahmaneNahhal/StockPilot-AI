"""Bounded, read-only conversation contracts for the isolated 3A.3 recipe."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from packages.contracts.answers_v2 import Topic
from packages.contracts.rag_v2 import ExtractiveAnswer
from packages.contracts.tools_v1 import Quantity, VisibleOption
from packages.contracts.v1 import Contract

Language = Literal["fr", "ar", "darija", "mix"]
Action = Literal["answer", "product", "clarify", "unsupported"]


class NaturalQuestion(Contract):
    request_id: UUID
    question: str = Field(min_length=1, max_length=1000)
    reference: str | None = Field(default=None, min_length=1, max_length=80)
    packaging_id: UUID | None = None
    location_id: UUID | None = None
    turn_id: UUID | None = None


class Intent(Contract):
    language: Language
    action: Action
    topics: tuple[Topic, ...] = Field(default=(), max_length=3)
    reference: str | None = Field(default=None, max_length=80)
    label: str = Field(default="", max_length=200)
    pack_unit: Literal["CARTON", "BOX", "PACK", "REAM", "OTHER"] | None = None
    requested_count: int | None = Field(default=None, gt=0, le=1000)
    location_name: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def consistency(self):
        if len(set(self.topics)) != len(self.topics):
            raise ValueError("Sujets dupliqués.")
        if self.action == "answer" and (not self.topics or not (self.reference or self.label)):
            raise ValueError("Intention sans produit ou sujet.")
        if self.action == "product" and (self.topics or not (self.reference or self.label)):
            raise ValueError("Recherche produit incohérente.")
        if self.requested_count is not None and (self.pack_unit is None or "packaging" not in self.topics):
            raise ValueError("Conversion sans conditionnement.")
        return self


class RouteResult(Contract):
    request_id: UUID
    intent: Intent
    route_mode: Literal["rules", "llm_validated"]


class ConversationCheck(Contract):
    request_id: UUID


class ModelIntent(Contract):
    language: Language
    action: Literal["answer", "product", "clarify", "unsupported"]
    topics: tuple[Topic, ...] = Field(max_length=3)
    mention: str = Field(max_length=120)

    @model_validator(mode="after")
    def unique_topics(self):
        if len(set(self.topics)) != len(self.topics):
            raise ValueError("Sujets dupliqués.")
        return self


class QuantityCalculation(Contract):
    count: int = Field(gt=0, le=1000)
    amount: Quantity
    unit: str = Field(min_length=1, max_length=80)
    snapshot_id: UUID


class GenerationRequest(Contract):
    request_id: UUID
    intent: Intent
    result: ExtractiveAnswer


class GenerationPlan(Contract):
    language: Language
    opening: Literal["direct", "sources"]
    presentation: Literal["concise", "explained"]
    order: tuple[str, ...] = Field(min_length=1, max_length=8)


class GenerationResult(Contract):
    request_id: UUID
    plan: GenerationPlan | None = None
    fallback_reason: Literal["unavailable", "timeout", "invalid", "disabled", "no_evidence"] | None = None

    @model_validator(mode="after")
    def consistency(self):
        if (self.plan is None) == (self.fallback_reason is None):
            raise ValueError("Plan ou motif de repli requis.")
        return self


class ConversationAnswer(Contract):
    request_id: UUID
    fixture: Literal[True] = True
    intent: Intent
    route_mode: Literal["rules", "llm_validated"]
    mode_used: Literal["generative", "extractive", "clarification", "abstention"]
    status: Literal["answered", "partial", "needs_clarification", "insufficient_evidence", "degraded"]
    text: str = Field(min_length=1, max_length=12000)
    result: ExtractiveAnswer | None = None
    choices: tuple[VisibleOption, ...] = Field(default=(), max_length=16)
    discriminator: Literal["product", "packaging", "location", "policy", "question"] | None = None
    calculation: QuantityCalculation | None = None
    fallback_reason: str | None = Field(default=None, max_length=80)
