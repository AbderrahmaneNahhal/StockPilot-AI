"""The same contract probes for in-process and on-wire adapters."""

from uuid import uuid4

from packages.answer_service.fixture import FIXTURE_AMBIGUOUS, FIXTURE_QUESTION, FIXTURE_SCOPE
from packages.contracts.v1 import AnswerRequest, AnswerResponse, AnswerService


def cases():
    for name, question, mode, expected in (
        ("answer_with_facts_and_citation", FIXTURE_QUESTION, "auto", "answered"),
        ("clarification", FIXTURE_AMBIGUOUS, "extractive", "needs_clarification"),
        ("abstention", "Question fictive hors scénario", "auto", "insufficient_evidence"),
        ("generation_unavailable", FIXTURE_QUESTION, "generative", "degraded"),
    ):
        yield name, AnswerRequest(request_id=uuid4(), scope=FIXTURE_SCOPE, question=question, mode=mode), expected


def check_contract(adapter: AnswerService, examples):
    results = {}
    for name, request, status in examples:
        response = adapter.answer(request)
        assert AnswerResponse.model_validate_json(response.model_dump_json()) == response
        assert response.request_id == request.request_id and response.fixture and response.status == status
        if status == "answered":
            assert response.mode_used == "fixture" and len(response.facts) == 2 and len(response.citations) == 1
        results[name] = response
    return results
