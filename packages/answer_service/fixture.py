"""Deterministic fake output shared by the two 3A.1 adapters."""

from decimal import Decimal

from packages.contracts.v1 import (AnswerRequest, AnswerResponse, AnswerScope, BusinessFact,
                                   Citation, Clarification, DocumentSource, Reason)


FIXTURE_SCOPE = AnswerScope(corpus_id="fixture-returns", corpus_version="1", capabilities=(
    "catalog.packaging.read", "stock.available.read", "policy.returns.read",
))
FIXTURE_QUESTION = "Quel est le conditionnement du produit FICTIF-01, son stock et les règles de retour ?"
FIXTURE_AMBIGUOUS = "Quel stylo est disponible et quelles sont les règles de retour ?"


class FixtureAnswerService:
    def answer(self, request: AnswerRequest) -> AnswerResponse:
        common = {"request_id": request.request_id, "fixture": True}
        if request.scope != FIXTURE_SCOPE:
            return AnswerResponse(**common, status="insufficient_evidence", reason=Reason(code="scope_unavailable"))
        if request.mode == "generative":
            return AnswerResponse(**common, status="degraded", reason=Reason(code="generation_unavailable"))
        if request.question == FIXTURE_AMBIGUOUS:
            return AnswerResponse(**common, status="needs_clarification",
                                  clarification=Clarification(field="product", question="Quelle est la référence du stylo ?"))
        if request.question != FIXTURE_QUESTION:
            return AnswerResponse(**common, status="insufficient_evidence", reason=Reason(code="no_evidence"))
        source = DocumentSource(source_id="fixture-policy", revision="1", title="Conditions de retour fictives")
        return AnswerResponse(
            **common, status="answered", mode_used="fixture",
            answer="Simulation. FICTIF-01 se vend par boîte de 12. Il reste 8 boîtes. "
                   "La règle fictive accepte les retours sous 10 jours.",
            facts=(
                BusinessFact(kind="packaging", product_ref="FICTIF-01", amount=Decimal(12), unit="piece/box", origin="fixture"),
                BusinessFact(kind="available_stock", product_ref="FICTIF-01", amount=Decimal(8), unit="box", origin="fixture"),
            ),
            sources=(source,),
            citations=(Citation(source_id=source.source_id, revision=source.revision, locator="§ 1",
                                excerpt="La règle fictive accepte les retours sous 10 jours."),),
        )
