"""Natural-language entry point built on the already qualified extractive gateway."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select

from app.modules.ai_gateway.rag_routes import DOCUMENT_ROLES, degraded, outgoing, revalidate_delivery
from app.modules.ai_gateway.tool_authorization import authorization_epoch, permitted
from app.modules.ai_gateway.tool_reads import resolve_product
from app.modules.auth.permissions import Database, active_session_user, bearer, current_user
from app.modules.auth.security import decode_access_token
from app.modules.catalog.models import ProductPackaging
from app.modules.stocks.models import StockLocation
from app.modules.stocks.queries import scope as stock_scope
from packages.answer_service.conversation import PHRASES, calculation, classify, render_plan
from packages.contracts.answers_v2 import Question
from packages.contracts.conversation_v3 import ConversationAnswer, ConversationCheck, GenerationRequest, GenerationResult, NaturalQuestion, RouteResult
from packages.contracts.rag_v2 import CitationCheckResult, DocumentScope
from packages.contracts.tools_v1 import Resolve, VisibleOption
from packages.interservice.delegation import CONVERSATION_CHECK, CONVERSATION_GENERATE, CONVERSATION_ROUTE


def locations(session, actor):
    return session.execute(select(StockLocation.id, StockLocation.name, StockLocation.code).where(
        StockLocation.is_active, stock_scope(actor)).order_by(StockLocation.name, StockLocation.id).limit(16)).all()


def packagings(session, product_id, unit=None):
    query = select(ProductPackaging.id, ProductPackaging.name, ProductPackaging.unit).where(
        ProductPackaging.product_id == product_id, ProductPackaging.is_active, ProductPackaging.is_saleable)
    if unit:
        query = query.where(ProductPackaging.unit == unit)
    return session.execute(query.order_by(ProductPackaging.name, ProductPackaging.id).limit(16)).all()


def options(rows):
    return tuple(VisibleOption(id=row[0], label=row[1], reference=row[2]) for row in rows)


def selections(session, actor, intent, lookup, packaging_id, location_id):
    if "packaging" in intent.topics and "catalog.packaging.read" in permitted(actor):
        resolution = resolve_product(session, lookup)
        if resolution.status == "unique":
            rows = packagings(session, resolution.options[0].id, intent.pack_unit)
            if packaging_id and packaging_id not in {row[0] for row in rows}:
                packaging_id = None
            if packaging_id is None and len(rows) == 1:
                packaging_id = rows[0][0]
        else:
            packaging_id = None
    if "stock" in intent.topics and "stock.available.read" in permitted(actor):
        visible = locations(session, actor)
        if location_id is None:
            if intent.location_name:
                visible = [row for row in visible if row[1].casefold() == intent.location_name.casefold()]
            if len(visible) == 1:
                location_id = visible[0][0]
    return packaging_id, location_id


def register_conversation(router, turns, extractive, collection, bindings):
    @router.post("/api/v1/ai/conversation/answers", response_model=ConversationAnswer, include_in_schema=False)
    def ask(data: NaturalQuestion, request: Request, response: Response, session: Database,
            credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        actor = current_user(session, credentials)
        role = DOCUMENT_ROLES.get(actor.role)
        if not role or "catalog.resolve.read" not in permitted(actor):
            raise HTTPException(403, "tool_forbidden")
        assert credentials is not None
        subject, sid, epoch = actor.id, UUID(decode_access_token(credentials.credentials)["sid"]), authorization_epoch(actor)
        scope = DocumentScope(collection=collection, role=role, bindings=bindings)
        response.headers["Cache-Control"] = "private, no-store"
        app = request.app
        transport = app.state.conversation_transport
        def check_session():
            check = ConversationCheck(request_id=uuid4())
            verified, error = app.state.answer_transport.exchange(outgoing(app, check, subject, sid, CONVERSATION_CHECK, "/internal/v3/rag/session/recheck"), CitationCheckResult)
            return not error and verified.request_id == check.request_id and verified.valid
        previous, binding, route_mode = None, None, "rules"
        if data.turn_id:
            binding, previous = turns.prepare(data.turn_id, subject, sid, epoch)
            original = NaturalQuestion(request_id=data.request_id, question=previous.question,
                                       reference=data.reference if binding.discriminator == "product" else previous.lookup.reference)
            intent = classify(original)
            if intent.action != "answer" or set(intent.topics) != set(previous.topics):
                raise HTTPException(409, "clarification_mismatch")
        else:
            intent = classify(data)
            session.rollback()
            routed, error = transport.exchange(outgoing(app, data, subject, sid, CONVERSATION_ROUTE, "/internal/v3/rag/route"), RouteResult)
            if not error and routed.request_id == data.request_id and routed.intent == intent:
                route_mode = routed.route_mode
            actor = active_session_user(session, subject, sid)
            if authorization_epoch(actor) != epoch:
                raise HTTPException(403, "authorization_changed")

        phrases = PHRASES[intent.language]

        def simple(status, mode, text, *, choices=(), discriminator=None):
            return ConversationAnswer(request_id=data.request_id, intent=intent, route_mode=route_mode,
                                      mode_used=mode, status=status, text=text, choices=choices, discriminator=discriminator)

        if intent.action == "unsupported":
            return simple("insufficient_evidence", "abstention", phrases["unsupported"])
        if intent.action == "clarify":
            return simple("needs_clarification", "clarification", phrases["clarify"], discriminator="product")
        lookup = Resolve(request_id=data.request_id, reference=intent.reference, label="" if intent.reference else intent.label)
        if intent.action == "product":
            resolved = resolve_product(session, lookup)
            session.rollback()
            if not check_session():
                return simple("degraded", "abstention", phrases["missing"] + " " + phrases["product"])
            session.expire_all()
            latest = active_session_user(session, subject, sid)
            if authorization_epoch(latest) != epoch:
                raise HTTPException(403, "authorization_changed")
            # Re-resolve current options before returning labels or identifiers.
            if resolve_product(session, lookup) != resolved:
                raise HTTPException(403, "authorization_changed")
            if resolved.status == "unavailable":
                return simple("insufficient_evidence", "abstention", phrases["missing"] + " " + phrases["product"])
            text = phrases["product_only"] + "\n" + "\n".join(f"{item.label} ({item.reference or item.label})" for item in resolved.options)
            return simple("answered" if resolved.status == "unique" else "needs_clarification",
                          "extractive" if resolved.status == "unique" else "clarification", text, choices=resolved.options,
                          discriminator=None if resolved.status == "unique" else "product")

        packaging_id, location_id = data.packaging_id, data.location_id
        if previous:
            if binding.discriminator != "product":
                lookup = previous.lookup.model_copy(update={"request_id": data.request_id})
            elif not data.reference:
                raise HTTPException(409, "clarification_mismatch")
            packaging_id = previous.packaging_id or packaging_id
            location_id = previous.location_id or location_id
        packaging_id, location_id = selections(session, actor, intent, lookup, packaging_id, location_id)
        structured = Question(request_id=data.request_id, question=previous.question if previous else data.question,
                              mode="extractive", topics=previous.topics if previous else intent.topics, lookup=lookup,
                              packaging_id=packaging_id, location_id=location_id, turn_id=data.turn_id)
        # The established path performs delegation, tool reads, citation verification and continuation binding.
        result = extractive(structured, request, response, session, credentials)
        mode, fallback, plan = "extractive", None, None
        if any(part.status == "available" for part in result.parts):
            session.rollback()
            generation = GenerationRequest(request_id=uuid4(), intent=intent, result=result)
            reply, error = transport.exchange(outgoing(app, generation, subject, sid, CONVERSATION_GENERATE, "/internal/v3/rag/generate"), GenerationResult)
            if not error and reply.request_id == generation.request_id and reply.plan:
                try:
                    render_plan(intent, result, reply.plan)
                    plan, mode = reply.plan, "generative"
                except ValueError:
                    fallback = "invalid"
            else:
                fallback = reply.fallback_reason if not error and reply.request_id == generation.request_id else error or "invalid"
            # Permissions and documents can change while inference is running. Repeat the existing
            # delivery check after inference, with no database connection held across the call.
            if not check_session() or not revalidate_delivery(app, session, scope, subject, sid, epoch, structured, result):
                result, plan, mode, fallback = degraded(structured), None, "extractive", "revalidation_failed"
        elif result.clarification:
            mode = "clarification"
        else:
            mode = "abstention"

        actor = active_session_user(session, subject, sid)
        if authorization_epoch(actor) != epoch:
            raise HTTPException(403, "authorization_changed")
        choices, discriminator = (), None
        if result.clarification:
            discriminator = result.clarification.discriminator
            if discriminator == "product":
                choices = result.clarification.options
            elif discriminator == "packaging" and result.product and "catalog.packaging.read" in permitted(actor):
                choices = options(packagings(session, result.product.id, intent.pack_unit))
            elif discriminator == "location" and "stock.available.read" in permitted(actor):
                choices = options(locations(session, actor))
        elif any(part.reason == "conflicting_policies" for part in result.parts):
            discriminator = "policy"
        return ConversationAnswer(request_id=data.request_id, intent=intent, route_mode=route_mode, mode_used=mode,
                                  status=result.status, text=render_plan(intent, result, plan), result=result, choices=choices,
                                  discriminator=discriminator, calculation=calculation(intent, result), fallback_reason=fallback)
