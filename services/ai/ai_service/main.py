from asyncio import timeout
from contextlib import asynccontextmanager
import json
import logging
from threading import BoundedSemaphore
from time import perf_counter

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import ValidationError
import psycopg
from starlette.concurrency import run_in_threadpool

from ai_service.config import Settings
from ai_service.persistence import ReplayStore
from packages.answer_service.fixture import FIXTURE_SCOPE, FixtureAnswerService
from packages.contracts.v1 import AnswerRequest, AnswerResponse
from packages.interservice.delegation import ANSWER, ForbiddenDelegation, InvalidToken, load_verification_key, verify


MAX_BODY_BYTES = 16384
logger = logging.getLogger("uvicorn.error")


async def read_request(request: Request, deadline: float) -> AnswerRequest:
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
        return AnswerRequest.model_validate_json(body)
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

    def authorize_and_answer(token: str, data: AnswerRequest) -> AnswerResponse:
        try:
            delegation = verify(token, api.state.key, ANSWER, data.request_id, data.model_dump(mode="json"))
        except InvalidToken:
            raise HTTPException(401, "invalid_delegation") from None
        except ForbiddenDelegation:
            raise HTTPException(403, "forbidden_delegation") from None
        if data.scope != FIXTURE_SCOPE:
            raise HTTPException(403, "scope_unavailable")
        try:
            first_use = api.state.replays.consume(delegation)
        except psycopg.Error:
            raise HTTPException(503, "replay_store_unavailable") from None
        if not first_use:
            raise HTTPException(409, "delegation_replayed_or_expired")
        return answers.answer(data)

    @api.post("/internal/v1/rag/answers", response_model=AnswerResponse)
    async def answer(request: Request, response: Response):
        started = perf_counter()
        request_id, status = None, 500
        admitted = api.state.slots.acquire(blocking=False)
        try:
            if not admitted:
                raise HTTPException(429, "overloaded", headers={"Retry-After": "1"})
            scheme, _, token = request.headers.get("authorization", "").partition(" ")
            if scheme.lower() != "bearer" or not 0 < len(token) <= 4096:
                raise HTTPException(401, "invalid_delegation")
            data = await read_request(request, api.state.deadline)
            if request.headers.get("x-request-id") != str(data.request_id):
                raise HTTPException(403, "request_id_mismatch")
            request_id = str(data.request_id)
            result = await run_in_threadpool(authorize_and_answer, token, data)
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

    return api


app = create_app()
