"""Authenticated, fixture-only gateway registered by the isolated test profile."""

from contextlib import asynccontextmanager
import os
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from app.modules.auth.permissions import Database, bearer, current_user, require
from app.modules.auth.security import decode_access_token
from packages.answer_service.fixture import FIXTURE_SCOPE, FixtureAnswerService
from packages.contracts.v1 import AnswerQuestion, AnswerRequest, AnswerResponse


catalog_read = require("catalog.read")
stock_read = require("stocks.read")


def answer_router(mode: Literal["http", "in_process"]) -> APIRouter:
    @asynccontextmanager
    async def lifespan(app):
        if mode == "in_process":
            yield
            return
        from packages.answer_service.http import AnswerTransport
        from packages.interservice.delegation import load_signing_key

        key = load_signing_key(Path(os.environ["SPO_GATEWAY_SIGNING_KEY_FILE"]))
        transport = AnswerTransport(os.environ["SPO_GATEWAY_AI_ORIGIN"],
                                    float(os.getenv("SPO_GATEWAY_TIMEOUT", "1.5")),
                                    int(os.getenv("SPO_GATEWAY_CONCURRENCY", "2")))
        app.state.answer_signing_key = key
        app.state.answer_transport = transport
        try:
            yield
        finally:
            transport.close()

    router = APIRouter(lifespan=lifespan)
    fixture = FixtureAnswerService()

    @router.post("/ai/answers", response_model=AnswerResponse)
    def answer(data: AnswerQuestion, request: Request, response: Response, session: Database,
               credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        def authorize():
            actor = current_user(session, credentials)
            catalog_read(actor)
            stock_read(actor)
            return actor.id

        subject = authorize()
        payload = AnswerRequest(**data.model_dump(), scope=FIXTURE_SCOPE)
        response.headers["Cache-Control"] = "private, no-store"
        if mode == "in_process":
            return fixture.answer(payload)

        from packages.answer_service.http import HttpAnswerService

        assert credentials is not None  # authorize() has already validated this bearer.
        session_id = UUID(decode_access_token(credentials.credentials)["sid"])
        adapter = HttpAnswerService(request.app.state.answer_transport, request.app.state.answer_signing_key,
                                    subject, session_id)
        # Only identity and permission reads have run in this request's transaction.
        session.rollback()
        result = adapter.answer(payload)
        authorize()
        return result

    return router
