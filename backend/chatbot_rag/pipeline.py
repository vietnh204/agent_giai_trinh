"""Complete Two-Stage RAG Pipeline for Driver Chatbot.

Orchestrates:
  Query -> Hybrid Retrieval (Top 20-30 Chunks)
        -> Cross-Encoder Reranker & Confidence Threshold (Top 3-5 Chunks)
        -> Grounded Response Generator with Article/Clause Citations.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from backend.config import Settings, get_settings
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail
from backend.chatbot_rag.reranker import ChatbotReranker
from backend.chatbot_rag.retriever import ChatbotRetriever
from schemas.chatbot import ChatbotQueryRequest, ChatbotResponse
from schemas.rag import RetrievalFilter

logger = logging.getLogger(__name__)


class ChatbotRAGPipeline:
    """Orchestrator for the two-stage driver policy & appeal chatbot RAG."""

    def __init__(
        self,
        settings: Settings | None = None,
        retriever: ChatbotRetriever | None = None,
        reranker: ChatbotReranker | None = None,
        generator: ChatbotGenerator | None = None,
        guardrail: DomainRelevanceGuardrail | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or ChatbotRetriever(settings=self.settings)
        self.reranker = reranker or ChatbotReranker(settings=self.settings)
        self.generator = generator or ChatbotGenerator(settings=self.settings)
        self.guardrail = guardrail or DomainRelevanceGuardrail()

    async def answer_query(
        self,
        request: ChatbotQueryRequest,
        case_info: dict[str, Any] | None = None,
    ) -> ChatbotResponse:
        """Run complete two-stage RAG flow on driver query with strict guardrails.
        
        Args:
            request: The driver's question with tenant, market, and history context.
            case_info: Optional metadata about the specific flagged case.
            
        Returns:
            ChatbotResponse with grounded answer, citations, and confidence score.
        """
        logger.info(
            "Chatbot query received: %r (tenant: %s, market: %s)",
            request.message,
            request.tenant_id,
            request.market,
        )

        # 0. Strict Domain Guardrail: Block off-topic / out-of-domain queries immediately
        is_relevant, refusal_reason = self.guardrail.check_domain_relevance(request.message)
        if not is_relevant:
            logger.info("Guardrail blocked out-of-domain query: %r (%s)", request.message, refusal_reason)
            top_questions = self.generator.suggester.get_top_frequent_questions(top_k=4)
            return self.guardrail.build_refusal_response(
                reason=refusal_reason,
                top_questions=top_questions,
            )

        # 1. Build mandatory pre-retrieval scope filter
        filters = RetrievalFilter(
            tenant_id=request.tenant_id,
            market=request.market,
            use_case_code=request.use_case_code,
            target_time=datetime.now(),
            status="APPROVED",
        )

        # 2. Stage 1: Candidate retrieval (20-30 chunks via hybrid search)
        candidates = await self.retriever.retrieve_candidates(
            query=request.message,
            filters=filters,
            top_k=self.settings.chatbot_retriever_candidates,
        )
        logger.debug("Stage 1 retrieved %d candidate chunks", len(candidates))

        # 3. Stage 2: Cross-Encoder reranking & threshold filtering (Top 3-5 chunks)
        scored_chunks = await self.reranker.rerank(
            query=request.message,
            candidates=candidates,
            top_k=self.settings.chatbot_reranker_top_k,
            threshold=self.settings.chatbot_reranker_threshold,
        )
        logger.debug(
            "Stage 2 retained %d chunks passing threshold %.2f",
            len(scored_chunks),
            self.settings.chatbot_reranker_threshold,
        )

        # 4. Stage 3: Grounded response generation with citations
        response = await self.generator.generate_response(
            query=request.message,
            scored_chunks=scored_chunks,
            history=request.history,
            case_info=case_info,
        )

        return response


__all__ = ["ChatbotRAGPipeline"]
