"""Two-Stage RAG Chatbot package for Driver Inquiries and Appeals."""
from __future__ import annotations

from backend.chatbot_rag.decomposer import QueryDecomposer
from backend.chatbot_rag.deduplicator import compute_text_similarity, deduplicate_chunks
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail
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
]
