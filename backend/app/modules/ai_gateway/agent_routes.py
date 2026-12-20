"""Recipe-only agent gateway; Business owns all authority and verifies delivery."""
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from app.modules.ai_gateway.rag_routes import CONVERSATION_BINDINGS, DOCUMENT_ROLES, outgoing, revalidate_delivery
from app.modules.ai_gateway.tool_authorization import authorization_epoch, permitted
from app.modules.ai_gateway.tool_reads import discover_context, resolve_product
from app.modules.auth.permissions import Database, active_session_user, bearer, current_user
from app.modules.auth.security import decode_access_token
from packages.contracts.agent_v4 import AgentAnswer, AgentDelivery, AgentQuestion, AgentRequest
from packages.contracts.conversation_v3 import ConversationCheck
from packages.contracts.rag_v2 import CitationCheckResult, DocumentScope, ProductBinding
from packages.interservice.delegation import AGENT, CONVERSATION_CHECK


def agent_router():
    router = APIRouter()

    @router.post("/api/v1/ai/agent/answers", response_model=AgentAnswer, include_in_schema=False)
    def ask(data: AgentQuestion, request: Request, response: Response, session: Database,
            credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        actor = current_user(session, credentials)
        caps = permitted(actor)
        role = DOCUMENT_ROLES.get(actor.role)
        if not role or "catalog.resolve.read" not in caps:
            raise HTTPException(403, "tool_forbidden")
        assert credentials is not None
        subject, sid, epoch = actor.id, UUID(decode_access_token(credentials.credentials)["sid"]), authorization_epoch(actor)
        scope = DocumentScope(collection="technical-rag-phase3b", role=role, bindings=CONVERSATION_BINDINGS +
                              (ProductBinding(product_id=UUID(int=105), family="stylos-conflit"),))
        invocation = AgentRequest(**data.model_dump(), scope=scope)
        app = request.app
        session.rollback()
        delivery, error = app.state.conversation_transport.exchange(
            outgoing(app, invocation, subject, sid, AGENT, "/internal/v4/agent/answers", grant=(epoch, caps)),
            AgentDelivery, agent_errors=True)
        if error:
            raise HTTPException(int(error) if error in ("401", "403", "409") else 503, "agent_unavailable")
        answer = delivery.answer
        if answer.request_id != data.request_id or data.conversation_id and data.conversation_id != answer.conversation_id:
            raise HTTPException(503, "agent_response_mismatch")
        check = ConversationCheck(request_id=uuid4())
        verified, error = app.state.answer_transport.exchange(outgoing(
            app, check, subject, sid, CONVERSATION_CHECK, "/internal/v3/rag/session/recheck"), CitationCheckResult)
        if error or not verified.valid or verified.request_id != check.request_id:
            raise HTTPException(403, "authorization_changed")
        if answer.result:
            if not delivery.structured or not revalidate_delivery(app, session, scope, subject, sid, epoch,
                                                                   delivery.structured, answer.result):
                raise HTTPException(403, "evidence_unavailable")
        latest = active_session_user(session, subject, sid)
        if authorization_epoch(latest) != epoch:
            raise HTTPException(403, "authorization_changed")
        if answer.interrupted and answer.discriminator == "product":
            if not delivery.lookup or resolve_product(session, delivery.lookup).options != answer.choices:
                raise HTTPException(403, "authorization_changed")
        if answer.interrupted and answer.discriminator in ("packaging", "location"):
            if not delivery.discovery or not delivery.lookup or not delivery.resolved_product:
                raise HTTPException(403, "authorization_changed")
            resolved = resolve_product(session, delivery.lookup)
            if resolved.status != "unique" or resolved.options != (delivery.resolved_product,) or delivery.discovery.product_id != delivery.resolved_product.id:
                raise HTTPException(403, "authorization_changed")
            visible = discover_context(session, latest, permitted(latest), delivery.discovery)
            choices = visible.packagings if answer.discriminator == "packaging" else visible.locations
            if choices != answer.choices:
                raise HTTPException(403, "authorization_changed")
        if answer.status == "answered" and answer.result is None:
            if not delivery.lookup or not delivery.resolved_product:
                raise HTTPException(403, "authorization_changed")
            resolved = resolve_product(session, delivery.lookup)
            if resolved.status != "unique" or resolved.options != (delivery.resolved_product,):
                raise HTTPException(403, "authorization_changed")
        response.headers["Cache-Control"] = "private, no-store"
        return answer

    return router
