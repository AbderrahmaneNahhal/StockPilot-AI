from asyncio import timeout
from contextlib import asynccontextmanager
import json
import logging
from threading import BoundedSemaphore
from time import perf_counter, time
from urllib.error import HTTPError

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import ValidationError
import psycopg
from starlette.concurrency import run_in_threadpool

from ai_service.config import Settings
from ai_service.conversation import generate, route
from ai_service.llm import LlamaClient
from ai_service.persistence import ReplayStore
from ai_service.rag import empty as empty_extractive, extract, scoped_context
from ai_service.retrieval.encoder import E5
from ai_service.retrieval.ledger import LedgerUnavailable, Revocations
from ai_service.retrieval.service import Lookup, RETRIEVAL, Retrieval, RetrievalForbidden
from ai_service.retrieval.store import Context, Store
from ai_service.tools import BusinessToolClient
from packages.answer_service.fixture import FIXTURE_SCOPE, FixtureAnswerService
from packages.answer_service.tools_probe import empty, exercise
from packages.contracts.answers_v2 import Answer, Question
from packages.contracts.agent_v4 import AgentDelivery, AgentRequest
from packages.contracts.conversation_v3 import ConversationCheck, GenerationRequest, GenerationResult, NaturalQuestion, RouteResult
from packages.contracts.rag_v2 import CitationCheck, CitationCheckResult, ExtractiveAnswer, ScopedQuestion
from packages.contracts.v1 import AnswerRequest, AnswerResponse
from packages.interservice.delegation import (AGENT, ANSWER, CITATION_CHECK, CONVERSATION_CHECK, CONVERSATION_GENERATE, CONVERSATION_ROUTE, EXTRACTIVE, ForbiddenDelegation, InvalidToken,
                                               load_signing_key, load_verification_key, verify)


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
        app.state.retrieval = None
        app.state.extractive_enabled = config.extractive_recipe_enabled
        app.state.conversation_enabled = config.conversation_recipe_enabled
        app.state.agent_enabled = config.agent_recipe_enabled
        app.state.llm = None
        if config.retrieval_ledger:
            if not config.retrieval_ledger_id or not config.e5_url:
                raise ValueError("Identité de registre et origine E5 requises.")
            app.state.retrieval = Retrieval(Store(**app.state.replays.connection_settings),
                                            E5(str(config.e5_url), timeout=.8),
                                            Revocations(config.retrieval_ledger, config.retrieval_ledger_id))
        if config.tool_origin or config.tool_signing_key:
            origin = config.tool_origin
            if (not origin or not config.tool_signing_key or origin.username or origin.password or origin.query
                    or origin.fragment or origin.path not in ("", "/")):
                raise ValueError("Configuration de la recette outils invalide.")
            app.state.tools = BusinessToolClient(origin, load_signing_key(config.tool_signing_key))
        if app.state.extractive_enabled and (app.state.retrieval is None or app.state.tools is None):
            raise ValueError("La recette extractive exige les outils et le retrieval privés.")
        if app.state.conversation_enabled:
            if not app.state.extractive_enabled:
                raise ValueError("La recette conversationnelle exige le pipeline extractif.")
            if config.llm_generation_enabled and config.llm_url:
                app.state.llm = LlamaClient(config.llm_url, timeout=config.llm_timeout_seconds)
        if app.state.agent_enabled:
            if not app.state.conversation_enabled:
                raise ValueError("Agent recipe requires conversation recipe.")
            from ai_service.agent_storage import AgentStorage
            app.state.agent_storage = AgentStorage(app.state.replays.connection_settings)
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
            if isinstance(data, Lookup):
                profile = RETRIEVAL
            elif isinstance(data, ScopedQuestion):
                profile = EXTRACTIVE
            elif isinstance(data, CitationCheck):
                profile = CITATION_CHECK
            elif isinstance(data, NaturalQuestion):
                profile = CONVERSATION_ROUTE
            elif isinstance(data, GenerationRequest):
                profile = CONVERSATION_GENERATE
            elif isinstance(data, ConversationCheck):
                profile = CONVERSATION_CHECK
            elif isinstance(data, AgentRequest):
                profile = AGENT
            else:
                profile = ANSWER
            delegation = verify(token, api.state.key, profile, data.request_id, data.model_dump(mode="json"))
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
        if isinstance(data, AgentRequest) and not api.state.agent_enabled:
            raise HTTPException(404, "agent_disabled")
        if isinstance(data, (NaturalQuestion, GenerationRequest, ConversationCheck)) and not api.state.conversation_enabled:
            raise HTTPException(404, "conversation_disabled")
        if isinstance(data, (ScopedQuestion, CitationCheck)) and not api.state.extractive_enabled:
            raise HTTPException(404, "extractive_disabled")
        if isinstance(data, Lookup) and api.state.retrieval is None:
            raise HTTPException(404, "retrieval_disabled")
        if isinstance(data, Question) and api.state.tools is None:
            raise HTTPException(404, "tools_disabled")
        parent = authorize_and_consume(token, data)
        if isinstance(data, AgentRequest):
            from ai_service.agent import run
            from ai_service.agent_storage import AgentRejected
            try:
                call = api.state.tools.bind(grant, api.state.key, parent, data.request_id)
                return run(api.state.agent_storage, data, parent, call, api.state.retrieval, api.state.llm)
            except AgentRejected as error:
                raise HTTPException(error.status, "agent_invocation_rejected") from None
            except InvalidToken:
                raise HTTPException(401, "invalid_tool_grant") from None
            except (ForbiddenDelegation, RetrievalForbidden):
                raise HTTPException(403, "agent_scope_unavailable") from None
            except (LedgerUnavailable, psycopg.Error, ValueError):
                raise HTTPException(503, "agent_unavailable") from None
        if isinstance(data, (NaturalQuestion, GenerationRequest, ConversationCheck)):
            def check_session():
                with api.state.retrieval.ledger.read() as denial:
                    if str(parent.session) in denial.sessions or time() >= parent.expires_at:
                        raise RetrievalForbidden()
            try:
                check_session()
                if isinstance(data, ConversationCheck):
                    return CitationCheckResult(request_id=data.request_id, valid=True)
                result = route(api.state.llm, data) if isinstance(data, NaturalQuestion) else generate(api.state.llm, data)
                check_session()
                return result
            except RetrievalForbidden:
                raise HTTPException(403, "conversation_scope_unavailable") from None
            except LedgerUnavailable:
                raise HTTPException(503, "retrieval_unavailable") from None
        if isinstance(data, CitationCheck):
            context = scoped_context(data.scope, data.product_id, parent)
            try:
                valid = bool(context and api.state.retrieval.verify_policy(context, data.passages) is None)
            except (RetrievalForbidden, psycopg.Error, LedgerUnavailable, ValueError):
                valid = False
            return CitationCheckResult(request_id=data.request_id, valid=valid)
        if isinstance(data, Lookup):
            try:
                context = Context(data.collection, data.role, data.family, data.channel, str(parent.session), parent.expires_at)
                return api.state.retrieval.run(context, data)
            except RetrievalForbidden:
                raise HTTPException(403, "retrieval_scope_unavailable") from None
            except (psycopg.Error, LedgerUnavailable):
                raise HTTPException(503, "retrieval_unavailable") from None
            except ValueError:
                raise HTTPException(422, "retrieval_input_bounds") from None
        if isinstance(data, AnswerRequest):
            return answers.answer(data)
        if data.turn_id is not None:
            raise HTTPException(409, "clarification_resumption_unavailable")
        try:
            call = api.state.tools.bind(grant, api.state.key, parent, data.request_id)
            if isinstance(data, ScopedQuestion):
                return extract(data, call, parent, api.state.retrieval)
            return exercise(data, call)
        except InvalidToken:
            raise HTTPException(401, "invalid_tool_grant") from None
        except ForbiddenDelegation:
            raise HTTPException(403, "tool_grant_forbidden") from None
        except RetrievalForbidden:
            raise HTTPException(403, "retrieval_scope_unavailable") from None
        except (LedgerUnavailable, psycopg.Error):
            if isinstance(data, ScopedQuestion):
                return empty_extractive(data, "document_unavailable", degraded=True)
            raise HTTPException(503, "retrieval_unavailable") from None
        except HTTPError as error:
            with error:
                if error.code in (401, 403):
                    raise HTTPException(error.code, "tool_forbidden") from None
                return empty_extractive(data, "tool_unavailable", degraded=True) if isinstance(data, ScopedQuestion) else empty(data, "degraded")
        except (OSError, ValueError):
            return empty_extractive(data, "tool_unavailable", degraded=True) if isinstance(data, ScopedQuestion) else empty(data, "degraded")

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

    @api.post("/internal/v1/retrieval", include_in_schema=False)
    async def retrieve(request: Request, response: Response):
        return await handle(request, response, Lookup)

    @api.post("/internal/v2/rag/extractive", response_model=ExtractiveAnswer, include_in_schema=False)
    async def extractive(request: Request, response: Response):
        return await handle(request, response, ScopedQuestion)

    @api.post("/internal/v2/rag/citations/recheck", response_model=CitationCheckResult, include_in_schema=False)
    async def citation_check(request: Request, response: Response):
        return await handle(request, response, CitationCheck)

    @api.post("/internal/v3/rag/route", response_model=RouteResult, include_in_schema=False)
    async def conversation_route(request: Request, response: Response):
        return await handle(request, response, NaturalQuestion)

    @api.post("/internal/v3/rag/generate", response_model=GenerationResult, include_in_schema=False)
    async def conversation_generate(request: Request, response: Response):
        return await handle(request, response, GenerationRequest)

    @api.post("/internal/v3/rag/session/recheck", response_model=CitationCheckResult, include_in_schema=False)
    async def conversation_check(request: Request, response: Response):
        return await handle(request, response, ConversationCheck)

    @api.post("/internal/v4/agent/answers", response_model=AgentDelivery, include_in_schema=False)
    async def agent_answer(request: Request, response: Response):
        return await handle(request, response, AgentRequest)

    return api


app = create_app()
