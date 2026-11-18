"""Schemas for Driver Chatbot RAG (backend/chatbot_rag/).

Covers conversation models, Q&A requests, citations, and grounded responses.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(BaseModel):
    """A single turn in the conversation."""

    role: MessageRole
    content: str = Field(..., min_length=1)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CitationRef(BaseModel):
    """Citation back to a specific policy clause or procedural guide."""

    model_config = ConfigDict(extra="ignore")

    policy_id: str = Field(..., description="Policy ID identifier")
    clause_id: str = Field(..., description="Specific clause ID (e.g. DEMO_R1)")
    section: str | None = Field(default=None, description="Section heading")
    title: str | None = Field(default=None, description="Policy title")
    text: str = Field(..., description="Clause excerpt / quotation")
    source_ref: str = Field(..., description="Format: policy:{policy_id}:{version}:{clause_id}")
    version: str | None = Field(default=None, description="Policy version the clause belongs to")
    effective_from: str | None = Field(default=None, description="Clause effective-from (ISO)")
    effective_to: str | None = Field(default=None, description="Clause effective-to (ISO), null = open-ended")
    score: float = Field(default=0.0, ge=0.0, description="Reranker relevance score")


class ChatbotQueryRequest(BaseModel):
    """Incoming query from a driver asking about flag reasons or appeal steps."""

    model_config = ConfigDict(extra="ignore")

    message: str = Field(..., min_length=1, max_length=2000, description="Driver's question")
    case_id: str | None = Field(default=None, description="Specific case context if available")
    driver_ref: str | None = Field(default=None, description="Driver identifier")
    tenant_id: str = Field(default="DEMO_TENANT", description="Tenant for policy isolation")
    market: str = Field(default="VN", description="Market isolation")
    use_case_code: str = Field(default="DEMO_TRIP_ROUTE_REVIEW", description="Use case scope")
    session_id: str | None = Field(default=None, description="Persistent conversation session ID")
    history: list[ChatMessage] = Field(default_factory=list, description="Recent conversation turns")


class ChatbotResponse(BaseModel):
    """Response returned to the driver."""

    model_config = ConfigDict(extra="ignore")

    answer: str = Field(..., description="Assistant answer grounded in regulations")
    citations: list[CitationRef] = Field(default_factory=list, description="Referenced policy clauses")
    confidence_score: float = Field(default=0.0, description="Maximum reranker score among retrieved chunks")
    has_grounding: bool = Field(default=True, description="False if no regulation exceeded confidence threshold")
    suggested_actions: list[str] = Field(
        default_factory=list,
        description="Next step recommendations for the driver (e.g. form submission guidance)",
    )
    session_id: str | None = Field(default=None, description="Active conversation session ID")


class ChatSessionInfo(BaseModel):
    """Metadata summary of a persistent chat session."""

    model_config = ConfigDict(extra="ignore")

    session_id: str
    driver_ref: str | None = None
    case_id: str | None = None
    tenant_id: str = "DEMO_TENANT"
    market: str = "VN"
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class ChatSessionHistoryResponse(BaseModel):
    """Complete history of messages for a chat session."""

    model_config = ConfigDict(extra="ignore")

    session_id: str
    driver_ref: str | None = None
    case_id: str | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    total_messages: int = 0


class ChatbotStreamChunkType(str, Enum):
    """Type identifier for chunks yielded during streaming generation."""

    TOKEN = "token"
    CITATIONS = "citations"
    SUGGESTIONS = "suggestions"
    DONE = "done"
    ERROR = "error"


class ChatbotStreamChunk(BaseModel):
    """Chunk yielded during streaming generation."""

    model_config = ConfigDict(extra="ignore")

    type: ChatbotStreamChunkType = Field(default=ChatbotStreamChunkType.TOKEN, description="Chunk type")
    token: str = Field(default="", description="Token string (for type='token')")
    response: ChatbotResponse | None = Field(default=None, description="Full response (for type='done')")
    citations: list[CitationRef] | None = Field(default=None, description="Referenced policy clauses")
    suggested_actions: list[str] | None = Field(default=None, description="Next step recommendations")
    confidence_score: float | None = Field(default=None, description="Confidence score")
    has_grounding: bool | None = Field(default=None, description="Grounding status")
    error: str | None = Field(default=None, description="Error details if any")


__all__ = [
    "MessageRole",
    "ChatMessage",
    "CitationRef",
    "ChatbotQueryRequest",
    "ChatbotResponse",
    "ChatSessionInfo",
    "ChatSessionHistoryResponse",
    "ChatbotStreamChunkType",
    "ChatbotStreamChunk",
]
