"""Shared typed rehearsal of the v2 envelopes, without retrieval or text generation."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from packages.contracts.answers_v2 import Answer, Clarification, EvidenceBundle, Subanswer
from packages.contracts.tools_v1 import Offer


def empty(question, status="insufficient_evidence", discriminator=None, options=()):
    clarification = None
    part_status = "unavailable"
    if discriminator:
        part_status = "needs_clarification"
        clarification = Clarification(turn_id=uuid4(), expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
                                      discriminator=discriminator, options=options)
    return Answer(request_id=question.request_id, fixture=True, status=status, clarification=clarification,
                  parts=tuple(Subanswer(topic=topic, status=part_status) for topic in question.topics))


def exercise(question, call):
    if question.mode == "generative":
        return empty(question, "degraded")
    if set(question.topics) == {"returns"}:
        return empty(question)
    resolution = call(question.lookup)
    if resolution.status == "unavailable":
        return empty(question)
    if resolution.status == "ambiguous":
        return empty(question, "needs_clarification", "product", resolution.options)
    if "stock" in question.topics and question.location_id is None:
        return empty(question, "needs_clarification", "location")
    if "packaging" in question.topics and question.packaging_id is None:
        return empty(question, "needs_clarification", "packaging")
    offer = call(Offer(request_id=question.request_id, product_id=resolution.options[0].id,
                       packaging_id=question.packaging_id if "packaging" in question.topics else None,
                       location_id=question.location_id if "stock" in question.topics else None))
    facts = {"packaging": offer.packaging and offer.packaging.units_per_pack, "stock": offer.stock and offer.stock.quantity}
    parts = tuple(Subanswer(topic=topic, status="available", evidence=EvidenceBundle(facts=(facts[topic],)))
                  if facts.get(topic) else Subanswer(topic=topic, status="unavailable") for topic in question.topics)
    available = sum(part.status == "available" for part in parts)
    status = "answered" if available == len(parts) else "partial" if available else "insufficient_evidence"
    return Answer(request_id=question.request_id, fixture=True, status=status, parts=parts)
