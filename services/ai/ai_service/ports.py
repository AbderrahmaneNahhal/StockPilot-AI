"""Future ports. The fixture controller makes no outbound model or tool calls."""

from typing import Protocol

from packages.contracts.v1 import AnswerScope, BusinessFact, Citation
from packages.interservice.delegation import Delegation


class Retriever(Protocol):
    def retrieve(self, question: str, scope: AnswerScope) -> tuple[Citation, ...]: ...


class BusinessTools(Protocol):
    def read(self, capability: str, product_ref: str, actor: Delegation) -> tuple[BusinessFact, ...]: ...


class InferenceClient(Protocol):
    def embed(self, values: tuple[str, ...], *, query: bool) -> tuple[tuple[float, ...], ...]: ...
    def generate(self, question: str, excerpts: tuple[str, ...]) -> str: ...
    def rerank(self, question: str, excerpts: tuple[str, ...]) -> tuple[int, ...]: ...
