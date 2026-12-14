"""Version 1 of the StockPilot answer contract."""

from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


AnswerMode = Literal["auto", "extractive", "generative"]
AnswerState = Literal["answered", "needs_clarification", "insufficient_evidence", "degraded", "pending", "failed"]
Capability = Literal["catalog.packaging.read", "stock.available.read", "policy.returns.read"]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True, hide_input_in_errors=True)


class AnswerQuestion(Contract):
    request_id: UUID
    contract_version: Literal["v1"] = "v1"
    question: str = Field(min_length=1, max_length=2000)
    mode: AnswerMode = "auto"


class AnswerScope(Contract):
    corpus_id: str = Field(min_length=1, max_length=80)
    corpus_version: str = Field(min_length=1, max_length=80)
    capabilities: tuple[Capability, ...] = Field(max_length=3)


class AnswerRequest(AnswerQuestion):
    scope: AnswerScope


class BusinessFact(Contract):
    kind: Literal["packaging", "available_stock"]
    product_ref: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(ge=0, allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    origin: Literal["fixture", "business"]


class DocumentSource(Contract):
    source_id: str = Field(min_length=1, max_length=80)
    revision: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=160)


class Citation(Contract):
    source_id: str = Field(min_length=1, max_length=80)
    revision: str = Field(min_length=1, max_length=80)
    locator: str = Field(min_length=1, max_length=160)
    excerpt: str = Field(min_length=1, max_length=1000)


class Clarification(Contract):
    question: str = Field(min_length=1, max_length=400)
    field: Literal["product", "packaging", "quantity"]


class Reason(Contract):
    code: Literal["no_evidence", "scope_unavailable", "generation_unavailable", "timeout",
                  "overloaded", "service_unavailable", "invalid_response", "processing_failed"]


class Progress(Contract):
    job_id: UUID
    stage: Literal["queued", "retrieving", "generating", "completed", "failed"]
    percent: int | None = Field(default=None, ge=0, le=100)


class AnswerResponse(Contract):
    request_id: UUID
    contract_version: Literal["v1"] = "v1"
    status: AnswerState
    mode_used: Literal["fixture", "extractive", "generative"] | None = None
    fixture: bool
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    facts: tuple[BusinessFact, ...] = Field(default=(), max_length=20)
    sources: tuple[DocumentSource, ...] = Field(default=(), max_length=12)
    citations: tuple[Citation, ...] = Field(default=(), max_length=24)
    clarification: Clarification | None = None
    reason: Reason | None = None
    progress: Progress | None = None

    @model_validator(mode="after")
    def check_state(self):
        if (self.status == "answered") != bool(self.answer and self.mode_used and (self.citations or self.facts)):
            raise ValueError("L’état answered exige un mode et une réponse étayée.")
        if self.status != "answered" and (self.answer or self.mode_used or self.facts or self.sources or self.citations):
            raise ValueError("Les preuves de réponse sont réservées à answered.")
        if self.fixture and (self.mode_used not in (None, "fixture") or any(fact.origin != "fixture" for fact in self.facts)):
            raise ValueError("Une fixture doit être explicitement identifiée.")
        if not self.fixture and (self.mode_used == "fixture" or any(fact.origin == "fixture" for fact in self.facts)):
            raise ValueError("Une preuve fictive exige le marqueur fixture.")
        if (self.status == "needs_clarification") != bool(self.clarification):
            raise ValueError("Clarification incohérente avec l’état.")
        if (self.status in ("degraded", "failed", "insufficient_evidence")) != bool(self.reason):
            raise ValueError("Motif incohérent avec l’état.")
        if self.status == "pending" and (self.progress is None or self.progress.stage in ("completed", "failed")):
            raise ValueError("Une demande pending doit avoir un job actif.")
        if self.progress and self.status != "pending":
            expected = "failed" if self.status == "failed" else "completed"
            if self.progress.stage != expected:
                raise ValueError("Progression incohérente avec l’état.")
        keys = {(source.source_id, source.revision) for source in self.sources}
        if any((citation.source_id, citation.revision) not in keys for citation in self.citations):
            raise ValueError("Citation sans source et révision associées.")
        return self


class AnswerService(Protocol):
    def answer(self, request: AnswerRequest) -> AnswerResponse: ...
