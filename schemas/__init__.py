"""Unified Pydantic schemas for the agent_giai_trinh system."""
from __future__ import annotations

from schemas.assessment import (
    AssessmentOutcome,
    AssessmentSchema,
    ConflictItem,
    FactItem,
    PolicyRef,
    RecommendedAction,
    UnverifiedClaim,
)
from schemas.case import CaseSchema, CaseStatus, GPSAvailability
from schemas.chatbot import (
    ChatMessage,
    ChatbotQueryRequest,
    ChatbotResponse,
    CitationRef,
    MessageRole,
)
from schemas.event import EventSchema, VerificationType
from schemas.explanation import ExplanationCreateRequest, ExplanationSchema
from schemas.judge import (
    JudgeConflict,
    JudgeFact,
    JudgeImageObservation,
    JudgeOutcome,
    JudgePolicyRef,
    JudgeRequest,
    JudgeResponse,
    JudgeSuggestion,
    JudgeUnverifiedClaim,
)
from schemas.ocr import (
    EvidenceManifestItem,
    OCRFieldSchema,
    OCRResultSchema,
    OCRStatus,
)
from schemas.rag import (
    DocumentChunk,
    PolicyClauseMetadata,
    RetrievalFilter,
    ScoredChunk,
)
from schemas.trip import Coordinates, TripSchema

__all__ = [
    # Case
    "GPSAvailability",
    "CaseStatus",
    "CaseSchema",
    # Trip
    "Coordinates",
    "TripSchema",
    # Event
    "VerificationType",
    "EventSchema",
    # Explanation
    "ExplanationSchema",
    "ExplanationCreateRequest",
    # Assessment
    "AssessmentOutcome",
    "RecommendedAction",
    "FactItem",
    "UnverifiedClaim",
    "ConflictItem",
    "PolicyRef",
    "AssessmentSchema",
    # Chatbot RAG (CON RAG 1)
    "MessageRole",
    "ChatMessage",
    "CitationRef",
    "ChatbotQueryRequest",
    "ChatbotResponse",
    # General RAG
    "PolicyClauseMetadata",
    "DocumentChunk",
    "RetrievalFilter",
    "ScoredChunk",
    # OCR
    "OCRStatus",
    "OCRFieldSchema",
    "OCRResultSchema",
    "EvidenceManifestItem",
    # Judge (VLM advisory)
    "JudgeOutcome",
    "JudgeFact",
    "JudgeUnverifiedClaim",
    "JudgeConflict",
    "JudgePolicyRef",
    "JudgeImageObservation",
    "JudgeRequest",
    "JudgeResponse",
    "JudgeSuggestion",
]
