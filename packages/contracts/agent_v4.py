"""Private agent invocation and public conversation continuation contracts."""
from typing import Literal
from uuid import UUID

from pydantic import Field

from packages.contracts.answers_v2 import Question
from packages.contracts.conversation_v3 import ConversationAnswer
from packages.contracts.rag_v2 import DocumentScope
from packages.contracts.tools_v1 import Discover, Resolve, VisibleOption
from packages.contracts.v1 import Contract


class AgentQuestion(Contract):
    request_id: UUID
    conversation_id: UUID | None = None
    question: str = Field(min_length=1, max_length=1000)
    choice_id: UUID | None = None


class AgentRequest(AgentQuestion):
    scope: DocumentScope


class AgentAnswer(ConversationAnswer):
    conversation_id: UUID
    interrupted: bool
    stage: Literal["clarification", "complete"]
    steps: int = Field(ge=0, le=20)
    tool_calls: int = Field(ge=0, le=3)


class AgentDelivery(Contract):
    answer: AgentAnswer
    lookup: Resolve | None = None
    resolved_product: VisibleOption | None = None
    discovery: Discover | None = None
    structured: Question | None = None
