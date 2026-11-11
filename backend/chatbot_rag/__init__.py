"""Two-Stage RAG Chatbot package for Driver Inquiries and Appeals."""
from __future__ import annotations

from backend.chatbot_rag.decomposer import QueryDecomposer
from backend.chatbot_rag.deduplicator import compute_text_similarity, deduplicate_chunks
from backend.chatbot_rag.embedding import (
    CHATBOT_DOMAIN_ANCHORS,
    ChatbotEmbeddingAdapter,
    compute_cosine_similarity,
    compute_cosine_similarity_matrix,
    deterministic_fallback_embed,
    filter_sub_queries_by_similarity,
)
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail, is_greeting
from backend.chatbot_rag.llm_common import (
    IMMEDIATE_FALLBACK_HTTP_STATUS_CODES,
    call_chat_with_fallback,
    stream_chat_with_fallback,
)
from backend.chatbot_rag.pipeline import ChatbotRAGPipeline
from backend.chatbot_rag.prompts import CHATBOT_SYNTHESIS_SYSTEM_PROMPT
from backend.chatbot_rag.reranker import ChatbotReranker
from backend.chatbot_rag.retriever import ChatbotRetriever
from backend.chatbot_rag.suggester import CaseFAQEngine

__all__ = [
    "ChatbotRetriever",
    "ChatbotReranker",
    "ChatbotGenerator",
    "ChatbotRAGPipeline",
    "CaseFAQEngine",
    "DomainRelevanceGuardrail",
    "QueryDecomposer",
    "deduplicate_chunks",
    "compute_text_similarity",
    "CHATBOT_SYNTHESIS_SYSTEM_PROMPT",
    "ChatbotEmbeddingAdapter",
    "compute_cosine_similarity",
    "compute_cosine_similarity_matrix",
    "filter_sub_queries_by_similarity",
    "deterministic_fallback_embed",
    "CHATBOT_DOMAIN_ANCHORS",
    "is_greeting",
    "call_chat_with_fallback",
    "stream_chat_with_fallback",
    "IMMEDIATE_FALLBACK_HTTP_STATUS_CODES",
]
