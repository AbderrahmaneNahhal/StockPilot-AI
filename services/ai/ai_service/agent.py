"""Bounded LangGraph orchestration. Authority is provided only in runtime context."""
from dataclasses import dataclass
import re
from time import monotonic, time
from typing import Any, Callable, TypedDict
from urllib.error import HTTPError
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Command, interrupt

from ai_service.agent_storage import AgentRejected
from ai_service.conversation import generate
from ai_service.rag import answer, available, document_part, unavailable, verify_offer
from ai_service.retrieval.service import RetrievalForbidden
from packages.answer_service.conversation import PHRASES, calculation, classify, folded, render_plan
from packages.contracts.agent_v4 import AgentAnswer, AgentDelivery, AgentRequest
from packages.contracts.conversation_v3 import GenerationRequest, Intent, NaturalQuestion
from packages.contracts.rag_v2 import Conversion, ExtractiveAnswer, ExtractiveEvidence, ExtractivePart, ScopedQuestion
from packages.contracts.tools_v1 import Discover, Offer, Resolve, VisibleOption


def dump(model):
    return model.model_dump(mode="json") if model is not None else None


class State(TypedDict, total=False):
    question: str
    intent: dict
    reference: str | None
    last_reference: str | None
    last_product_id: str | None
    expected_product_id: str | None
    pack_id: str | None
    location_id: str | None
    lookup: dict | None
    product: dict | None
    discovery: dict | None
    offer: dict | None
    parts: dict
    conversion: dict | None
    missing: str | None
    choices: list[dict]
    attempts: int
    stage: str
    response: dict | None
    structured: dict | None
    result: dict | None
    evidence_status: str


@dataclass
class Invocation:
    request: AgentRequest
    parent: Any
    call: Callable
    retrieval: Any
    llm: Any
    thread: UUID
    deadline: float
    steps: int = 0
    calls: int = 0

    def check(self):
        with self.retrieval.ledger.read() as denial:
            if str(self.parent.session) in denial.sessions or time() >= self.parent.expires_at:
                raise RetrievalForbidden()
        if monotonic() >= self.deadline:
            raise AgentRejected(503)

    def step(self):
        self.steps += 1
        if self.steps > 20:
            raise AgentRejected(409)
        self.check()

    def tool(self, request):
        self.check()
        self.calls += 1
        if self.calls > 3:
            raise AgentRejected(409)
        try:
            return self.call(request)
        except HTTPError as error:
            with error:
                raise AgentRejected(error.code if error.code in (401, 403, 409) else 503) from None
        except (OSError, ValueError):
            raise AgentRejected(503) from None


def analyse(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    return {"stage": "analysis", "question": ctx.request.question, "reference": None, "expected_product_id": None, "pack_id": None,
            "location_id": None, "attempts": 0, "intent": {}, "lookup": None, "product": None,
            "discovery": None, "offer": None, "parts": {}, "conversion": None, "missing": None,
            "choices": [], "response": None, "structured": None, "result": None, "evidence_status": "pending"}


def identify(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    # Expand the observed Darija plural object suffix before deterministic classification.
    pronoun = bool(re.search(r"\bnrje3hom\b", state["question"], flags=re.I))
    normalized = re.sub(r"\bnrje3hom\b", "nrje3", state["question"], flags=re.I)
    question = NaturalQuestion(request_id=ctx.request.request_id, question=normalized, reference=state.get("reference"))
    intent = classify(question)
    expected_product_id = state.get("expected_product_id")
    # Only an unambiguous referential follow-up may inherit a previous product.
    if intent.action == "clarify" and intent.topics and state.get("last_reference") and not state.get("reference"):
        from packages.answer_service.conversation import PRODUCTS, contains
        value = folded(state["question"])
        if not any(contains(value, pattern) for pattern in PRODUCTS.values()) and pronoun:
            intent = classify(question.model_copy(update={"reference": state["last_reference"]}))
            expected_product_id = state.get("last_product_id")
    if intent.action == "answer" and intent.requested_count and "stock" not in intent.topics:
        if any(token in folded(state["question"]).split() for token in ("bghit", "acheter", "souhaite")):
            intent = intent.model_copy(update={"topics": (*intent.topics, "stock")})
    return {"stage": "intent", "intent": dump(intent), "expected_product_id": expected_product_id}


def resolve(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    intent = Intent.model_validate(state["intent"])
    if intent.action in ("unsupported", "clarify"):
        return {"stage": "resolution", "missing": "question" if intent.action == "clarify" else None}
    lookup = Resolve(request_id=ctx.request.request_id, reference=intent.reference,
                     label="" if intent.reference else intent.label)
    resolution = ctx.tool(lookup)
    expected = state.get("expected_product_id")
    if expected and (resolution.status != "unique" or str(resolution.options[0].id) != expected):
        return {"stage": "resolution", "lookup": dump(lookup), "product": None}
    if resolution.status == "unique":
        return {"stage": "resolution", "lookup": dump(lookup), "product": dump(resolution.options[0])}
    return {"stage": "resolution", "lookup": dump(lookup),
            "missing": "product" if resolution.status == "ambiguous" else None,
            "choices": [dump(option) for option in resolution.options]}


def structured(state, ctx):
    intent = Intent.model_validate(state["intent"])
    return ScopedQuestion(request_id=ctx.request.request_id, scope=ctx.request.scope, question=state["question"],
                          mode="extractive", topics=intent.topics, lookup=Resolve.model_validate(state["lookup"]),
                          packaging_id=state.get("pack_id"), location_id=state.get("location_id"))


def retrieve(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    intent = Intent.model_validate(state["intent"])
    parts = {}
    if state.get("product") and "returns" in intent.topics:
        part = document_part(structured(state, ctx), VisibleOption.model_validate(state["product"]), ctx.parent, ctx.retrieval)
        parts["returns"] = dump(part)
    return {"stage": "retrieval", "parts": parts}


def tools(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    intent = Intent.model_validate(state["intent"])
    if not state.get("product") or not {"stock", "packaging"}.intersection(intent.topics):
        return {"stage": "tools"}
    product = VisibleOption.model_validate(state["product"])
    discovery = Discover(request_id=ctx.request.request_id, product_id=product.id,
                         packaging="packaging" in intent.topics, stock="stock" in intent.topics, pack_unit=intent.pack_unit)
    visible = ctx.tool(discovery)
    selections = {}
    for requested, field, choices, missing in (
        (discovery.packaging, "pack_id", visible.packagings, "packaging"),
        (discovery.stock, "location_id", visible.locations, "location"),
    ):
        if not requested:
            continue
        selection = next((option for option in choices if str(option.id) == state.get(field)), None)
        if missing == "location" and intent.location_name and not selection:
            selection = next((option for option in choices if folded(option.label) == folded(intent.location_name)), None)
        if not selection and not state.get(field) and len(choices) == 1 and not (missing == "location" and intent.location_name):
            selection = choices[0]
        if not selection:
            return {"stage": "tools", "discovery": dump(discovery), **selections, "missing": missing,
                    "choices": [dump(option) for option in choices]}
        selections[field] = str(selection.id)
    offer = ctx.tool(Offer(request_id=ctx.request.request_id, product_id=product.id,
                           packaging_id=selections.get("pack_id"), location_id=selections.get("location_id")))
    pack_id = UUID(selections["pack_id"]) if selections.get("pack_id") else None
    location_id = UUID(selections["location_id"]) if selections.get("location_id") else None
    conversion = verify_offer(pack_id, location_id, offer)
    parts = dict(state["parts"])
    for topic, fact in (("packaging", offer.packaging and offer.packaging.units_per_pack),
                        ("stock", offer.stock and offer.stock.quantity)):
        if topic in intent.topics:
            parts[topic] = dump(available(topic, ExtractiveEvidence(facts=(fact,))) if fact else unavailable(topic, "tool_unavailable"))
    return {"stage": "tools", **selections, "discovery": dump(discovery), "offer": dump(offer),
            "parts": parts, "conversion": dump(conversion)}


def sufficiency(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    intent = Intent.model_validate(state["intent"])
    if state.get("missing"):
        return {"stage": "sufficiency", "evidence_status": "clarification", "result": None}
    if not state.get("product"):
        return {"stage": "sufficiency", "evidence_status": "insufficient", "result": None}
    if intent.action == "product":
        return {"stage": "sufficiency", "evidence_status": "product", "result": None}
    question = structured(state, ctx)
    product = VisibleOption.model_validate(state["product"])
    parts = {topic: ExtractivePart.model_validate(state["parts"][topic]) for topic in intent.topics}
    conversion = Conversion.model_validate(state["conversion"]) if state.get("conversion") else None
    result = answer(question, parts, product, conversion=conversion)
    return {"stage": "sufficiency", "evidence_status": result.status, "result": dump(result),
            "structured": dump(question)}


def next_stage(state):
    if state.get("missing") and state.get("attempts", 0) < 3 and (state.get("choices") or state["missing"] == "question"):
        return "clarify"
    return "generate"


def match_choice(state, data):
    choices = tuple(VisibleOption.model_validate(option) for option in state["choices"])
    if data.choice_id:
        return next((option for option in choices if option.id == data.choice_id), None)
    tokens = set(re.findall(r"\w+", folded(data.question)))
    # Accept exact visible reference/label, or a unique explicit colour token.
    candidates = [option for option in choices if folded(data.question).rstrip(".?!") in (folded(option.label), folded(option.reference or ""))]
    if not candidates:
        colors = {"bleu", "bleus", "bleue", "bleues", "noir", "noirs", "noire", "noires"}
        wanted = {token.rstrip("s").rstrip("e") for token in tokens & colors}
        candidates = [option for option in choices if wanted and wanted.intersection(
            {token.rstrip("s").rstrip("e") for token in folded(option.label).split()})]
    return candidates[0] if len(candidates) == 1 else None


def clarify(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    # Only a request-local counter and an authorization read precede the native interrupt.
    # The node starts again with a newly signed invocation on resume.
    ctx.step()
    clarification = interrupt({"discriminator": state["missing"], "choices": state["choices"]})
    if clarification != resume_input(ctx.request):
        raise AgentRejected(409)
    selected = match_choice(state, ctx.request)
    previous = Intent.model_validate(state["intent"])
    updates = {"attempts": state.get("attempts", 0) + 1, "stage": "resumed", "product": None, "lookup": None,
               "parts": {}, "offer": None, "conversion": None, "response": None, "structured": None, "result": None, "missing": None,
               "discovery": None, "choices": [], "reference": previous.reference}
    if selected:
        if state["missing"] == "product":
            updates["reference"] = selected.reference
            updates["expected_product_id"] = str(selected.id)
        else:
            updates["reference"] = state["product"]["reference"]
            updates["expected_product_id"] = state["product"]["id"]
            updates["pack_id" if state["missing"] == "packaging" else "location_id"] = str(selected.id)
    elif state["missing"] == "question":
        updates["question"] = ctx.request.question
        updates["reference"] = None
        updates["expected_product_id"] = None
    return updates


def generate_response(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    intent = Intent.model_validate(state["intent"])
    phrases = PHRASES[intent.language]
    result, question, calculation_result = None, None, None
    mode, status, text, fallback = "abstention", "insufficient_evidence", phrases["unsupported"], None
    if state.get("product") and not state.get("missing"):
        product = VisibleOption.model_validate(state["product"])
        if intent.action == "product":
            mode, status, text = "extractive", "answered", f"{product.label} ({product.reference})"
        else:
            question = ScopedQuestion.model_validate(state["structured"])
            result = ExtractiveAnswer.model_validate(state["result"])
            status = result.status
            if any(part.status == "available" for part in result.parts):
                reply = generate(ctx.llm, GenerationRequest(request_id=ctx.request.request_id, intent=intent, result=result))
                mode, fallback = ("generative" if reply.plan else "extractive"), reply.fallback_reason
                text = render_plan(intent, result, reply.plan)
                calculation_result = calculation(intent, result)
            else:
                text = render_plan(intent, result)
    elif state.get("missing") or intent.action != "unsupported":
        text = phrases["clarify"] if state.get("missing") else phrases["missing"] + " " + phrases["product"]
    response = AgentAnswer(request_id=ctx.request.request_id, conversation_id=ctx.thread, stage="complete",
                           interrupted=False, steps=ctx.steps, tool_calls=ctx.calls, intent=intent,
                           mode_used=mode, route_mode="rules", status=status, text=text, result=result,
                           calculation=calculation_result, fallback_reason=fallback)
    return {"stage": "generation", "response": dump(response), "structured": dump(question)}


def deliver(state: State, runtime: Runtime[Invocation]):
    ctx = runtime.context
    ctx.step()
    response = AgentAnswer.model_validate(state["response"]).model_copy(update={"steps": ctx.steps})
    return {"stage": "complete", "response": dump(response),
            "last_reference": state["product"]["reference"] if state.get("product") and not state.get("missing") else None,
            "last_product_id": state["product"]["id"] if state.get("product") and not state.get("missing") else None}


def graph(checkpointer=None):
    builder = StateGraph(State, context_schema=Invocation)
    for name, node in (("analyse", analyse), ("identify", identify), ("resolve", resolve), ("retrieve", retrieve),
                       ("tools", tools), ("sufficiency", sufficiency), ("clarify", clarify),
                       ("generate", generate_response), ("deliver", deliver)):
        builder.add_node(name, node)
    builder.add_edge(START, "analyse")
    builder.add_edge("analyse", "identify")
    builder.add_edge("identify", "resolve")
    builder.add_edge("resolve", "retrieve")
    builder.add_edge("retrieve", "tools")
    builder.add_edge("tools", "sufficiency")
    builder.add_conditional_edges("sufficiency", next_stage, {"clarify": "clarify", "generate": "generate"})
    builder.add_edge("clarify", "identify")
    builder.add_edge("generate", "deliver")
    builder.add_edge("deliver", END)
    return builder.compile(checkpointer=checkpointer)


def resume_input(data):
    return {"question": data.question, "choice_id": str(data.choice_id) if data.choice_id else None}


def run(storage, data, parent, call, retrieval, llm):
    with storage.checkpoint(data, parent.subject) as (thread, saver):
        agent = graph(saver)
        config = {"configurable": {"thread_id": str(thread)}, "recursion_limit": 20}
        ctx = Invocation(data, parent, call, retrieval, llm, thread, monotonic() + 13)
        ctx.check()
        snapshot = agent.get_state(config)
        pending = bool(snapshot.next)
        if pending and snapshot.next != ("clarify",):
            # A partially executed non-interrupt turn is never silently replayed.
            raise AgentRejected(409)
        if data.choice_id and not pending:
            raise AgentRejected(409)
        value = agent.invoke(Command(resume=resume_input(data)) if pending else {"question": data.question},
                             config=config, context=ctx, durability="sync")
        ctx.check()
        if value.get("__interrupt__"):
            intent = Intent.model_validate(value["intent"])
            response = AgentAnswer(request_id=data.request_id, conversation_id=thread, stage="clarification",
                                   interrupted=True, steps=ctx.steps, tool_calls=ctx.calls, intent=intent,
                                   route_mode="rules", mode_used="clarification", status="needs_clarification",
                                   text=PHRASES[intent.language]["clarify"], choices=value["choices"],
                                   discriminator=value["missing"])
        else:
            response = AgentAnswer.model_validate(value["response"])
        question = value.get("structured")
        if question:
            question = {key: val for key, val in question.items() if key != "scope"}
        return AgentDelivery(answer=response, lookup=value.get("lookup"), resolved_product=value.get("product"), discovery=value.get("discovery"),
                             structured=question)
