"""Deterministic, read-only extractive pipeline for the development recipe."""

from datetime import datetime, timedelta, timezone
from decimal import localcontext
from time import time
from urllib.error import HTTPError
from uuid import NAMESPACE_URL, uuid4, uuid5

import psycopg

from ai_service.retrieval.ledger import LedgerUnavailable
from ai_service.retrieval.service import Lookup, RetrievalForbidden
from ai_service.retrieval.store import Context
from packages.contracts.answers_v2 import Clarification
from packages.contracts.rag_v2 import (Conversion, ExtractiveAnswer, ExtractiveEvidence, ExtractivePart,
                                      ExtractivePassage, render)
from packages.contracts.tools_v1 import Offer


def unavailable(topic, reason, *, clarify=False):
    return ExtractivePart(topic=topic, status="needs_clarification" if clarify else "unavailable", reason=reason)


def failed(topic, reason):
    return ExtractivePart(topic=topic, status="failed", reason=reason)


def available(topic, evidence, *, mode=None):
    return ExtractivePart(topic=topic, status="available", evidence=evidence, text=render(topic, evidence), retrieval_mode=mode)


def answer(question, parts, product=None, clarification=None, conversion=None, *, degraded=False):
    ordered = tuple(parts[topic] for topic in question.topics)
    count = sum(part.status == "available" for part in ordered)
    degraded = degraded or any(part.status == "failed" for part in ordered)
    status = ("answered" if count == len(ordered) else "partial" if count else
              "needs_clarification" if clarification else "degraded" if degraded else "insufficient_evidence")
    return ExtractiveAnswer(request_id=question.request_id, fixture=True, status=status, parts=ordered,
                            product=product, clarification=clarification, conversion=conversion)


def empty(question, reason, *, degraded=False, discriminator=None, options=()):
    clarification = make_clarification(discriminator, options) if discriminator else None
    return answer(question, {topic: unavailable(topic, reason, clarify=bool(discriminator)) for topic in question.topics},
                  clarification=clarification, degraded=degraded)


def make_clarification(discriminator, options=()):
    return Clarification(turn_id=uuid4(), expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
                         discriminator=discriminator, options=options)


def scoped_context(scope, product_id, parent):
    family = scope.family(product_id)
    if family is None:
        return None
    return Context(scope.collection, scope.role, family, scope.channel, str(parent.session), parent.expires_at)


def document_part(question, product, parent, retrieval):
    context = scoped_context(question.scope, product.id, parent)
    if context is None:
        return unavailable("returns", "document_unavailable")
    # Route only the documentary intent, without passing arbitrary instructions or numerical claims.
    lookup = Lookup(request_id=question.request_id, collection=context.collection, role=context.role,
                    family=context.family, channel=context.channel, query="retour", strategy="structural",
                    mode="hybrid", k=60, reservation="none")
    try:
        dossier = retrieval.run(context, lookup, include_edition=True)
        if dossier["normative_status"] == "requires_clarification":
            return unavailable("returns", "conflicting_policies")
        if dossier["normative_status"] != "policy_candidate" or not dossier["edition"]:
            return unavailable("returns", "document_unavailable")
        references = [p for p in dossier["passages"] if p["evidence_role"] == "policy_reference"
                      and (p["section"] in {"regle", "preuve", "etat", "canal", "defaut"} or p["exception_of"])]
        passages = tuple(ExtractivePassage(evidence_id=uuid5(NAMESPACE_URL, p["evidence_id"]), fragment_id=p["evidence_id"],
                                          edition=dossier["edition"], source_id=p["source"], revision=p["revision"],
                                          section=p["section"], start=p["start"], end=p["end"], excerpt=p["excerpt"],
                                          locator=f"{p['section']}:{p['start']}-{p['end']}") for p in references)
        reason = retrieval.verify_policy(context, passages)
        if reason:
            return unavailable("returns", reason)
        # Render in canonical source order, with exact verbatim sections and no generated claims.
        evidence = ExtractiveEvidence(passages=tuple(sorted(passages, key=lambda p: p.start)))
        return available("returns", evidence, mode="lexical_fallback" if dossier["fallback"] else "hybrid")
    except (psycopg.Error, LedgerUnavailable):
        return failed("returns", "document_unavailable")
    except ValueError:
        return unavailable("returns", "document_unavailable")


def verify_offer(pack_id, location_id, offer):
    if offer.packaging and (offer.packaging.packaging_id != pack_id or offer.packaging.units_per_pack.amount <= 0):
        raise ValueError("Conditionnement incohérent.")
    if offer.stock and offer.stock.location_id != location_id:
        raise ValueError("Dépôt incohérent.")
    if not offer.packaging or not offer.stock or offer.stock.whole_packs is None:
        return None
    pack, stock = offer.packaging.units_per_pack, offer.stock.quantity
    if pack.unit != stock.unit:
        raise ValueError("Unités de base incohérentes.")
    with localcontext() as ctx:
        ctx.prec = 64
        count, remainder = divmod(stock.amount, pack.amount)
    if count != offer.stock.whole_packs or remainder != offer.stock.remainder:
        raise ValueError("Conversion numérique invalide.")
    return Conversion(packaging_id=offer.packaging.packaging_id, location_id=offer.stock.location_id,
                      snapshot_id=offer.snapshot_id, pack_unit=offer.packaging.unit,
                      whole_packs=offer.stock.whole_packs, remainder=remainder)


def extract(question, call, parent, retrieval):
    def check_session():
        with retrieval.ledger.read() as denials:
            if str(parent.session) in denials.sessions or time() >= parent.expires_at:
                raise RetrievalForbidden()

    check_session()
    if question.mode == "generative":
        return empty(question, "generation_unavailable", degraded=True)
    try:
        resolution = call(question.lookup)
    except HTTPError as error:
        if error.code in (401, 403):
            raise
        error.close()
        return empty(question, "tool_unavailable", degraded=True)
    except (OSError, ValueError):
        return empty(question, "tool_unavailable", degraded=True)
    check_session()
    if resolution.status == "unavailable":
        return empty(question, "product_unavailable")
    if resolution.status == "ambiguous":
        return empty(question, "product_ambiguous", discriminator="product", options=resolution.options)
    product = resolution.options[0]
    parts, clarification, conversion, offer_error = {}, None, None, False
    for topic, field, discriminator in (("stock", question.location_id, "location"), ("packaging", question.packaging_id, "packaging")):
        if topic in question.topics and field is None:
            parts[topic] = unavailable(topic, f"{discriminator}_required", clarify=True)
            clarification = clarification or make_clarification(discriminator)
    pack_id = question.packaging_id if "packaging" in question.topics else None
    location_id = question.location_id if "stock" in question.topics else None
    if pack_id or location_id:
        try:
            offer = call(Offer(request_id=question.request_id, product_id=product.id, packaging_id=pack_id, location_id=location_id))
            conversion = verify_offer(pack_id, location_id, offer)
            for topic, fact, requested in (("packaging", offer.packaging and offer.packaging.units_per_pack, pack_id),
                                           ("stock", offer.stock and offer.stock.quantity, location_id)):
                if requested:
                    parts[topic] = available(topic, ExtractiveEvidence(facts=(fact,))) if fact else unavailable(topic, "tool_unavailable")
        except HTTPError as error:
            if error.code in (401, 403):
                raise
            error.close()
            offer_error = True
        except (OSError, ValueError):
            offer_error = True
    for topic in ("packaging", "stock"):
        if topic in question.topics and topic not in parts:
            parts[topic] = failed(topic, "tool_unavailable") if offer_error else unavailable(topic, "tool_unavailable")
    if "returns" in question.topics:
        parts["returns"] = document_part(question, product, parent, retrieval)
    check_session()
    # Clear conversion if an offer failed or either fact was not returned.
    if not all(topic in parts and parts[topic].status == "available" for topic in ("packaging", "stock")):
        conversion = None
    return answer(question, parts, product, clarification, conversion, degraded=offer_error)
