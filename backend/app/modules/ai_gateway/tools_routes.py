"""Routes enabled only for the 3A.2.1 isolated fixture."""

from asyncio import timeout
from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Annotated
from urllib.request import Request as Outbound
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app.modules.ai_gateway.tool_authorization import authorize, authorization_epoch, consume, permitted
from app.modules.ai_gateway.tool_reads import run_read
from app.modules.auth.permissions import Database, active_session_user, bearer, current_user
from app.modules.auth.security import decode_access_token
from packages.answer_service.tools_probe import empty, exercise
from packages.contracts.answers_v2 import Answer, Question
from packages.contracts.tools_v1 import OfferResult, Resolution, TOOL_PATH, ToolCall
from packages.interservice.delegation import ANSWER, ForbiddenDelegation, InvalidToken, issue, load_verification_key, verify
from packages.interservice.tools import Budget, issue_grant, verify_call

CALL = TypeAdapter(ToolCall)
V2_PATH = "/internal/v2/rag/answers"


def snapshot_read(session, subject, session_id, epoch, capabilities, data):
    with session.begin():
        session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        session.execute(text("SET LOCAL statement_timeout = '650ms'"))
        actor, allowed = authorize(session, subject, session_id, epoch, capabilities, data)
        result = run_read(session, actor, allowed, data)
    with session.begin():
        authorize(session, subject, session_id, epoch, capabilities, data)
    return result


def tool_router(mode):
    @asynccontextmanager
    async def lifespan(app):
        if mode == "http":
            app.state.proof_public = load_verification_key(Path(os.environ["SPO_GATEWAY_TOOL_PUBLIC_KEY"]))
            app.state.tool_budget = TypeAdapter(Budget).validate_python(int(os.getenv("SPO_GATEWAY_TOOL_BUDGET", "6")))
        yield

    router = APIRouter(lifespan=lifespan)

    def serve_tool(request, data, session):
        app = request.app
        try:
            grant, proof = verify_call(request.headers.get("x-tool-grant", ""), request.headers.get("x-tool-proof", ""),
                                       app.state.answer_signing_key.public_key(), app.state.proof_public,
                                       data.request_id, data.model_dump(mode="json"))
        except InvalidToken:
            raise HTTPException(401, "invalid_tool_credentials") from None
        except ForbiddenDelegation:
            raise HTTPException(403, "tool_forbidden") from None
        try:
            with session.begin():
                session.execute(text("SET LOCAL lock_timeout = '350ms'"))
                session.execute(text("SET LOCAL statement_timeout = '650ms'"))
                authorize(session, grant.sub, grant.sid, grant.epoch, grant.capabilities, data)
                consume(session, grant, proof)
            return snapshot_read(session, grant.sub, grant.sid, grant.epoch, grant.capabilities, data)
        except SQLAlchemyError:
            raise HTTPException(503, "tool_unavailable") from None

    if mode == "http":
        from packages.contracts.tools_v1 import ContextOptions

        @router.post(TOOL_PATH, response_model=Resolution | OfferResult | ContextOptions, include_in_schema=False)
        async def tool(request: Request, response: Response, session: Database):
            if request.url.query or request.scope.get("raw_path") != TOOL_PATH.encode():
                raise HTTPException(403, "tool_forbidden")
            raw = bytearray()
            try:
                async with timeout(1):
                    async for chunk in request.stream():
                        if len(raw) + len(chunk) > 4096:
                            raise HTTPException(413, "body_too_large")
                        raw.extend(chunk)
                data = CALL.validate_json(raw)
            except TimeoutError:
                raise HTTPException(408, "body_timeout") from None
            except ValidationError:
                raise HTTPException(422, "invalid_tool_contract") from None
            response.headers["Cache-Control"] = "no-store"
            return await run_in_threadpool(serve_tool, request, data, session)

    @router.post("/api/v2/ai/answers", response_model=Answer)
    def answer(data: Question, request: Request, response: Response, session: Database,
               credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        actor = current_user(session, credentials)
        capabilities = tuple(c for c in permitted(actor) if
                             c == "catalog.resolve.read" or c == "catalog.packaging.read" and "packaging" in data.topics
                             or c == "stock.available.read" and "stock" in data.topics)
        if "catalog.resolve.read" not in capabilities:
            raise HTTPException(403, "tool_forbidden")
        if data.turn_id is not None:
            raise HTTPException(409, "clarification_resumption_unavailable")
        assert credentials is not None
        sid = UUID(decode_access_token(credentials.credentials)["sid"])
        epoch, subject = authorization_epoch(actor), actor.id
        session.rollback()
        response.headers["Cache-Control"] = "private, no-store"
        if mode == "in_process":
            try:
                return exercise(data, lambda call: snapshot_read(session, subject, sid, epoch, capabilities, call))
            except SQLAlchemyError:
                return empty(data, "degraded")

        app = request.app
        key, transport = app.state.answer_signing_key, app.state.answer_transport
        body = data.model_dump(mode="json")
        token = issue(key, ANSWER, subject, sid, data.request_id, body)
        parent = verify(token, key.public_key(), ANSWER, data.request_id, body)
        grant = issue_grant(key, app.state.proof_public, parent, data.request_id, epoch, capabilities, app.state.tool_budget)
        outbound = Outbound(transport.origin + V2_PATH, data=data.model_dump_json().encode(), method="POST", headers={
            "Authorization": "Bearer " + token, "X-Tool-Grant": grant, "Content-Type": "application/json",
            "X-Request-ID": str(data.request_id),
        })
        result, error = transport.exchange(outbound, Answer)
        if authorization_epoch(active_session_user(session, subject, sid)) != epoch:
            raise HTTPException(403, "authorization_changed")
        if (error or result.request_id != data.request_id or not result.fixture
                or tuple(part.topic for part in result.parts) != data.topics):
            return empty(data, "degraded")
        return result

    return router
