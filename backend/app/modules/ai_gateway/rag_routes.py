"""Authenticated extractive gateway enabled exclusively by the development recipe."""

from datetime import datetime, timezone
from contextlib import asynccontextmanager
from threading import Lock
from typing import Annotated
from urllib.request import Request as Outbound
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.modules.ai_gateway.tool_authorization import authorization_epoch, permitted
from app.modules.ai_gateway.tool_reads import resolve_product
from app.modules.auth.permissions import Database, active_session_user, bearer, current_user
from app.modules.auth.security import decode_access_token
from app.modules.catalog.models import ProductPackaging
from app.modules.stocks.models import StockLocation
from app.modules.stocks.queries import scope as stock_scope
from packages.answer_service.http import AnswerTransport
from packages.contracts.answers_v2 import Question
from packages.contracts.rag_v2 import (CitationCheck, CitationCheckResult, DocumentScope, ExtractiveAnswer,
                                      ExtractivePart, ProductBinding, ScopedQuestion)
from packages.interservice.delegation import CITATION_CHECK, EXTRACTIVE, issue, verify
from packages.interservice.tools import issue_grant


# Explicit development-fixture associations. No client-supplied family, collection or role.
COLLECTION = "technical-rag-phase3a23"
BINDINGS = (ProductBinding(product_id=UUID(int=101), family="cahiers-fictifs"),
            ProductBinding(product_id=UUID(int=102), family="cahiers-conflit"))
CONVERSATION_BINDINGS = BINDINGS + (ProductBinding(product_id=UUID(int=104), family="stylos-fictifs"),)
DOCUMENT_ROLES = {"ADMIN": "admin", "STOCK_MANAGER": "stock", "SALES_AGENT": "commercial"}


class Turns:
    """Bounded ephemeral clarification state, consumed once and never holding answers or evidence."""
    def __init__(self):
        self.entries = {}
        self.lock = Lock()

    def prune(self):
        now = datetime.now(timezone.utc)
        self.entries = {key: value for key, value in self.entries.items() if value[0].expires_at > now}

    def remember(self, binding, subject, sid, epoch, question):
        with self.lock:
            self.prune()
            if len(self.entries) >= 128:
                self.entries.pop(next(iter(self.entries)))
            self.entries[binding.turn_id] = (binding, subject, sid, epoch, question)

    def consume(self, question, subject, sid, epoch):
        with self.lock:
            self.prune()
            entry = self.entries.get(question.turn_id)
            if not entry or entry[1:4] != (subject, sid, epoch):
                raise HTTPException(409, "clarification_unavailable")
            clarification, _, _, _, previous = entry
            if (question.topics != previous.topics or question.mode != previous.mode
                    or question.request_id == previous.request_id
                    or previous.packaging_id is not None and question.packaging_id != previous.packaging_id
                    or previous.location_id is not None and question.location_id != previous.location_id):
                raise HTTPException(409, "clarification_mismatch")
            expected = None
            if clarification.discriminator == "product":
                expected = next((option.id for option in clarification.options if option.reference and option.reference == question.lookup.reference), None)
                if expected is None:
                    raise HTTPException(409, "clarification_mismatch")
            else:
                if (question.lookup.model_dump(exclude={"request_id"}) != previous.lookup.model_dump(exclude={"request_id"})
                        or clarification.discriminator == "packaging" and not question.packaging_id
                        or clarification.discriminator == "location" and not question.location_id):
                    raise HTTPException(409, "clarification_mismatch")
            del self.entries[question.turn_id]
            return expected

    def prepare(self, turn_id, subject, sid, epoch):
        """Resolve a conversation continuation without consuming it before the existing read path."""
        with self.lock:
            self.prune()
            entry = self.entries.get(turn_id)
            if not entry or entry[1:4] != (subject, sid, epoch):
                raise HTTPException(409, "clarification_unavailable")
            return entry[0], entry[4]


def degraded(data):
    return ExtractiveAnswer(request_id=data.request_id, fixture=True, status="degraded",
                            parts=tuple(ExtractivePart(topic=topic, status="unavailable", reason="tool_unavailable") for topic in data.topics))


def outgoing(app, data, subject, sid, profile, route, *, grant=None):
    key = app.state.answer_signing_key
    body = data.model_dump(mode="json")
    token = issue(key, profile, subject, sid, data.request_id, body)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json", "X-Request-ID": str(data.request_id)}
    if grant is not None:
        epoch, capabilities = grant
        parent = verify(token, key.public_key(), profile, data.request_id, body)
        headers["X-Tool-Grant"] = issue_grant(key, app.state.proof_public, parent, data.request_id, epoch, capabilities, app.state.tool_budget)
    return Outbound(app.state.answer_transport.origin + route, data=data.model_dump_json().encode(), method="POST", headers=headers)


def verify_objects(session, actor, data, result, expected_product):
    """Re-evaluate current object visibility. Historical quantities retain their as-of snapshot."""
    if result.product:
        resolution = resolve_product(session, data.lookup)
        if resolution.status != "unique" or result.product != resolution.options[0] or expected_product and result.product.id != expected_product:
            raise HTTPException(403, "authorization_changed")
    if result.clarification and result.clarification.discriminator == "product":
        resolution = resolve_product(session, data.lookup)
        if resolution.status != "ambiguous" or resolution.options != result.clarification.options:
            raise HTTPException(403, "authorization_changed")
    if result.clarification and result.clarification.discriminator != "product" and result.clarification.options:
        raise HTTPException(403, "authorization_changed")
    allowed = set(permitted(actor))
    for part in result.parts:
        if part.status != "available":
            continue
        if part.topic == "packaging":
            if "catalog.packaging.read" not in allowed or not session.scalar(select(ProductPackaging.id).where(
                ProductPackaging.id == data.packaging_id, ProductPackaging.product_id == result.product.id,
                ProductPackaging.is_active, ProductPackaging.is_saleable)):
                raise HTTPException(403, "authorization_changed")
        elif part.topic == "stock":
            if "stock.available.read" not in allowed or not session.scalar(select(StockLocation.id).where(
                StockLocation.id == data.location_id, StockLocation.is_active, stock_scope(actor))):
                raise HTTPException(403, "authorization_changed")
    if result.conversion and (result.conversion.packaging_id != data.packaging_id or result.conversion.location_id != data.location_id):
        raise HTTPException(403, "authorization_changed")


def revalidate_delivery(app, session, scope, subject, sid, epoch, data, result, expected_product=None):
    passages = tuple(p for part in result.parts for p in part.evidence.passages)
    if passages:
        if not result.product or not scope.family(result.product.id):
            return False
        check = CitationCheck(request_id=uuid4(), scope=scope, product_id=result.product.id, passages=passages)
        verified, error = app.state.answer_transport.exchange(outgoing(app, check, subject, sid, CITATION_CHECK, "/internal/v2/rag/citations/recheck"), CitationCheckResult)
        if error or verified.request_id != check.request_id or not verified.valid:
            return False
    try:
        latest = active_session_user(session, subject, sid)
        if authorization_epoch(latest) != epoch:
            raise HTTPException(403, "authorization_changed")
        verify_objects(session, latest, data, result, expected_product)
    except SQLAlchemyError:
        return False
    return True


def rag_router(*, conversation_enabled=False):
    @asynccontextmanager
    async def lifespan(app):
        if not conversation_enabled:
            yield
            return
        app.state.conversation_transport = AnswerTransport(app.state.answer_transport.origin, 14, 2, max_timeout=15)
        try:
            yield
        finally:
            app.state.conversation_transport.close()

    router = APIRouter(lifespan=lifespan)
    turns = Turns()
    collection = "technical-rag-phase3a3" if conversation_enabled else COLLECTION
    bindings = CONVERSATION_BINDINGS if conversation_enabled else BINDINGS

    @router.post("/api/v2/ai/rag/answers", response_model=ExtractiveAnswer, include_in_schema=False)
    def answer(data: Question, request: Request, response: Response, session: Database,
               credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        actor = current_user(session, credentials)
        role = DOCUMENT_ROLES.get(actor.role)
        capabilities = tuple(c for c in permitted(actor) if c == "catalog.resolve.read"
                             or c == "catalog.packaging.read" and "packaging" in data.topics
                             or c == "stock.available.read" and "stock" in data.topics)
        if not role or "catalog.resolve.read" not in capabilities:
            raise HTTPException(403, "tool_forbidden")
        assert credentials is not None
        subject, sid, epoch = actor.id, UUID(decode_access_token(credentials.credentials)["sid"]), authorization_epoch(actor)
        expected = turns.consume(data, subject, sid, epoch) if data.turn_id else None
        session.rollback()
        scope = DocumentScope(collection=collection, role=role, bindings=bindings)
        scoped = ScopedQuestion.model_validate({**data.model_dump(mode="json"), "turn_id": None, "scope": scope.model_dump(mode="json")})
        response.headers["Cache-Control"] = "private, no-store"
        app = request.app
        transport = app.state.answer_transport
        outbound = outgoing(app, scoped, subject, sid, EXTRACTIVE, "/internal/v2/rag/extractive", grant=(epoch, capabilities))
        result, error = transport.exchange(outbound, ExtractiveAnswer)
        if error or result.request_id != data.request_id or tuple(part.topic for part in result.parts) != data.topics:
            return degraded(data)
        if not revalidate_delivery(app, session, scope, subject, sid, epoch, data, result, expected):
            return degraded(data)
        if result.clarification:
            turns.remember(result.clarification, subject, sid, epoch, data)
        return result

    if conversation_enabled:
        from app.modules.ai_gateway.conversation_routes import register_conversation
        register_conversation(router, turns, answer, collection, bindings)

    return router
