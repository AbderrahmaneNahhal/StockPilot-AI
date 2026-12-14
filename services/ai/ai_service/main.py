from asyncio import timeout
from contextlib import asynccontextmanager
import json
import logging
from threading import BoundedSemaphore
from time import perf_counter
from urllib.error import HTTPError

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import ValidationError
import psycopg
from starlette.concurrency import run_in_threadpool

from ai_service.config import Settings
from ai_service.persistence import ReplayStore
from ai_service.tools import BusinessToolClient
from packages.answer_service.fixture import FIXTURE_SCOPE, FixtureAnswerService
from packages.answer_service.tools_probe import empty, exercise
from packages.contracts.answers_v2 import Answer, Question
from packages.contracts.v1 import AnswerRequest, AnswerResponse
from packages.interservice.delegation import ANSWER, ForbiddenDelegation, InvalidToken, load_signing_key, load_verification_key, verify


MAX_BODY_BYTES = 16384
logger = logging.getLogger("uvicorn.error")


async def read_request(request: Request, deadline: float, contract):
    body = bytearray()
    try:
        async with timeout(deadline):
            async for chunk in request.stream():
                if len(body) + len(chunk) > MAX_BODY_BYTES:
                    raise HTTPException(413, "body_too_large")
                body.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, "body_timeout") from None
    try:
        return contract.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "invalid_contract") from None


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config = settings or Settings()
        app.state.replays = ReplayStore(config)
        app.state.key = load_verification_key(config.answer_public_key)
        app.state.slots = BoundedSemaphore(config.max_inflight)
        app.state.deadline = config.body_timeout_seconds
        app.state.tools = None
        if config.tool_origin or config.tool_signing_key:
            origin = config.tool_origin
            if (not origin or not config.tool_signing_key or origin.username or origin.password or origin.query
                    or origin.fragment or origin.path not in ("", "/")):
                raise ValueError("Configuration de la recette outils invalide.")
            app.state.tools = BusinessToolClient(origin, load_signing_key(config.tool_signing_key))
        yield

    api = FastAPI(title="StockPilot AI Control", version="1.0.0", docs_url=None, redoc_url=None,
                  openapi_url=None, lifespan=lifespan)
    answers = FixtureAnswerService()

    @api.get("/health")
    def health():
        return {"status": "ok", "service": "stockpilot-ai-control"}

    @api.get("/ready")
    def ready(response: Response):
        try:
            available = api.state.replays.ready()
        except psycopg.Error:
            available = False
        if not available:
            response.status_code = 503
        return {"status": "ready" if available else "unavailable"}

    def authorize_and_consume(token, data):
        try:
            delegation = verify(token, api.state.key, ANSWER, data.request_id, data.model_dump(mode="json"))
        except InvalidToken:
            raise HTTPException(401, "invalid_delegation") from None
        except ForbiddenDelegation:
            raise HTTPException(403, "forbidden_delegation") from None
        if isinstance(data, AnswerRequest) and data.scope != FIXTURE_SCOPE:
            raise HTTPException(403, "scope_unavailable")
        try:
            first_use = api.state.replays.consume(delegation)
        except psycopg.Error:
            raise HTTPException(503, "replay_store_unavailable") from None
        if not first_use:
            raise HTTPException(409, "delegation_replayed_or_expired")
        return delegation

    def respond(token, data, grant):
        if isinstance(data, Question) and api.state.tools is None:
            raise HTTPException(404, "tools_disabled")
        parent = authorize_and_consume(token, data)
        if isinstance(data, AnswerRequest):
            return answers.answer(data)
        if data.turn_id is not None:
            raise HTTPException(409, "clarification_resumption_unavailable")
        try:
            call = api.state.tools.bind(grant, api.state.key, parent, data.request_id)
            return exercise(data, call)
        except InvalidToken:
            raise HTTPException(401, "invalid_tool_grant") from None
        except ForbiddenDelegation:
            raise HTTPException(403, "tool_grant_forbidden") from None
        except HTTPError as error:
            with error:
                if error.code in (401, 403):
                    raise HTTPException(error.code, "tool_forbidden") from None
                return empty(data, "degraded")
        except (OSError, ValueError):
            return empty(data, "degraded")

    async def handle(request: Request, response: Response, contract):
        started = perf_counter()
        request_id, status = None, 500
        admitted = api.state.slots.acquire(blocking=False)
        try:
            if not admitted:
                raise HTTPException(429, "overloaded", headers={"Retry-After": "1"})
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not 0 < len(token) <= 4096:
                raise HTTPException(401, "invalid_delegation")
            data = await read_request(request, api.state.deadline, contract)
            if request.headers.get("x-request-id") != str(data.request_id):
                raise HTTPException(403, "request_id_mismatch")
            request_id = str(data.request_id)
            result = await run_in_threadpool(respond, token, data, request.headers.get("x-tool-grant", ""))
            response.headers["X-Request-ID"] = request_id
            response.headers["Cache-Control"] = "no-store"
            status = 200
            return result
        except HTTPException as error:
            status = error.status_code
            raise
        finally:
            if admitted:
                api.state.slots.release()
            logger.info(json.dumps({"event": "answer_request", "request_id": request_id, "http": status,
                                    "duration_ms": round((perf_counter() - started) * 1000, 3)}))

    @api.post("/internal/v1/rag/answers", response_model=AnswerResponse)
    async def answer(request: Request, response: Response):
        return await handle(request, response, AnswerRequest)

    @api.post("/internal/v2/rag/answers", response_model=Answer)
    async def answer_v2(request: Request, response: Response):
        return await handle(request, response, Question)

    return api


app = create_app()
