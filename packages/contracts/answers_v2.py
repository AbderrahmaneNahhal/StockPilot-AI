"""Strictly separate answer contract for explicit partial responses."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from packages.contracts.tools_v1 import FactEvidence, Resolve, VisibleOption
from packages.contracts.v1 import AnswerMode, Contract, Progress

Topic = Literal["packaging", "stock", "returns"]


class Question(Contract):
    request_id: UUID
    contract_version: Literal["v2"] = "v2"
    question: str = Field(min_length=1, max_length=2000)
    mode: AnswerMode = "auto"
    topics: tuple[Topic, ...] = Field(min_length=1, max_length=3)
    lookup: Resolve
    packaging_id: UUID | None = None
    location_id: UUID | None = None
    turn_id: UUID | None = None

    @model_validator(mode="after")
    def check_selection(self):
        if self.lookup.request_id != self.request_id or len(set(self.topics)) != len(self.topics):
            raise ValueError("Périmètre de question incohérent.")
        return self


class PassageEvidence(Contract):
    evidence_id: UUID
    source_id: str = Field(min_length=1, max_length=80)
    revision: str = Field(min_length=1, max_length=80)
    locator: str = Field(min_length=1, max_length=160)
    excerpt: str = Field(min_length=1, max_length=1000)


class EvidenceBundle(Contract):
    facts: tuple[FactEvidence, ...] = Field(default=(), max_length=20)
    passages: tuple[PassageEvidence, ...] = Field(default=(), max_length=24)


class Subanswer(Contract):
    topic: Topic
    status: Literal["available", "unavailable", "needs_clarification", "pending", "failed"]
    evidence: EvidenceBundle = EvidenceBundle()

    @model_validator(mode="after")
    def check_evidence(self):
        expected = self.evidence.passages if self.topic == "returns" else self.evidence.facts
        forbidden = self.evidence.facts if self.topic == "returns" else self.evidence.passages
        if forbidden or (self.status == "available") != bool(expected):
            raise ValueError("Preuves incohérentes avec la sous-question.")
        return self


class TurnBinding(Contract):
    """Server-side state shape for future resumption, never a public answer field."""
    turn_id: UUID
    subject: UUID
    session: UUID
    expires_at: AwareDatetime


class Clarification(Contract):
    turn_id: UUID
    expires_at: AwareDatetime
    discriminator: Literal["product", "location", "packaging"]
    options: tuple[VisibleOption, ...] = Field(default=(), max_length=8)


class Answer(Contract):
    request_id: UUID
    contract_version: Literal["v2"] = "v2"
    fixture: bool
    status: Literal["answered", "partial", "needs_clarification", "insufficient_evidence", "degraded", "pending", "failed"]
    parts: tuple[Subanswer, ...] = Field(min_length=1, max_length=3)
    clarification: Clarification | None = None
    progress: Progress | None = None

    @model_validator(mode="after")
    def check_status(self):
        states = [part.status for part in self.parts]
        if len({part.topic for part in self.parts}) != len(states):
            raise ValueError("Sous-question dupliquée.")
        if (self.status == "answered") != all(state == "available" for state in states):
            raise ValueError("Une réponse complète exige toutes les preuves.")
        if (self.status == "partial") != ("available" in states and any(state != "available" for state in states)):
            raise ValueError("Une réponse partielle exige une preuve et un champ indisponible.")
        if bool(self.clarification) != ("needs_clarification" in states):
            raise ValueError("Clarification incohérente.")
        if self.status == "needs_clarification" and not self.clarification:
            raise ValueError("Tour de clarification requis.")
        if self.status == "pending" and (
            not self.progress or self.progress.stage in {"failed", "completed"} or "pending" not in states
        ):
            raise ValueError("Un travail actif est requis.")
        if self.status != "pending" and ("pending" in states or self.progress):
            raise ValueError("Progression réservée au travail actif.")
        if self.status not in {"partial", "needs_clarification"} and self.clarification:
            raise ValueError("Clarification réservée au parcours correspondant.")
        return self
