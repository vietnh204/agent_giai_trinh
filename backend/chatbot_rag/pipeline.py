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
from backend.chatbot_rag.decomposer import QueryDecomposer
from backend.chatbot_rag.deduplicator import deduplicate_chunks
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail
from backend.chatbot_rag.reranker import ChatbotReranker
from backend.chatbot_rag.retriever import ChatbotRetriever
from schemas.chatbot import ChatbotQueryRequest, ChatbotResponse
from schemas.rag import DocumentChunk, RetrievalFilter, ScoredChunk

logger = logging.getLogger(__name__)


class ChatbotRAGPipeline:
    """Orchestrator for the two-stage driver policy & appeal chatbot RAG.
    
    Includes Query Decomposition for compound queries with Cosine Similarity
    filtering for duplicate context and spam, Multi-Retrieval,
    Pooled Cross-Encoder Reranking, and Context Stitching.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        retriever: ChatbotRetriever | None = None,
        reranker: ChatbotReranker | None = None,
        generator: ChatbotGenerator | None = None,
        guardrail: DomainRelevanceGuardrail | None = None,
        decomposer: QueryDecomposer | None = None,
        embedder: ChatbotEmbeddingAdapter | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or ChatbotEmbeddingAdapter(settings=self.settings)
        self.retriever = retriever or ChatbotRetriever(settings=self.settings)
        self.reranker = reranker or ChatbotReranker(settings=self.settings)
        self.generator = generator or ChatbotGenerator(settings=self.settings)
        self.guardrail = guardrail or (
            DomainRelevanceGuardrail(embed_fn=self.embedder.embed)
            if self.settings.nvidia_api_key
            else DomainRelevanceGuardrail()
        )
        self.decomposer = decomposer or QueryDecomposer(settings=self.settings, embedder=self.embedder)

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

        # 2. Query Decomposition / Sub-Question Splitting (dùng LLM nhỏ hoặc regex rule fallback)
        sub_queries = await self.decomposer.decompose(request.message)
        is_compound = len(sub_queries) > 1

        if is_compound:
            logger.info("Decomposed compound query into %d sub-questions: %s", len(sub_queries), sub_queries)
        else:
            logger.debug("Single intent query: %r", request.message)

        # 3. Multi-Retrieval: Hybrid Search for each sub-question & deduplicate candidate chunks
        unique_candidates: dict[str, DocumentChunk] = {}
        # Allocate candidates per sub-query
        k_per_query = max(15, self.settings.chatbot_retriever_candidates // max(1, len(sub_queries)))

        for sq in sub_queries:
            chunks = await self.retriever.retrieve_candidates(
                query=sq,
                filters=filters,
                top_k=k_per_query,
            )
            for chunk in chunks:
                if chunk.chunk_id not in unique_candidates:
                    unique_candidates[chunk.chunk_id] = chunk

        candidates = list(unique_candidates.values())
        logger.debug("Multi-retrieval gathered %d unique candidate chunks", len(candidates))

        # 4. Pooled Reranking & Chunk Stitching (Cross-Encoder rerank across sub-questions)
        if not is_compound:
            # Single query: Standard Stage 2 Cross-Encoder rerank
            scored_chunks = await self.reranker.rerank(
                query=request.message,
                candidates=candidates,
                top_k=self.settings.chatbot_reranker_top_k,
                threshold=self.settings.chatbot_reranker_threshold,
            )
            # Apply score cutoff if high-confidence matches exist
            if scored_chunks and scored_chunks[0].score >= self.settings.chatbot_score_cutoff:
                scored_chunks = [
                    sc for sc in scored_chunks
                    if sc.score >= self.settings.chatbot_score_cutoff
                ]
        else:
            # Compound query: Pooled Multi-Rerank across each sub-question, then stitch top chunks
            scored_chunks = await self._pooled_rerank_and_stitch(
                sub_queries=sub_queries,
                candidates=candidates,
            )

        # 4b. Deduplication Layer: filter chunks with text similarity > 85% and merge clause citations
        scored_chunks = deduplicate_chunks(
            scored_chunks,
            threshold=self.settings.chatbot_dedup_similarity_threshold,
        )

        logger.debug(
            "Stage 2 retained %d deduplicated chunks passing threshold %.2f",
            len(scored_chunks),
            self.settings.chatbot_reranker_threshold,
        )

        # 5. Stage 3: Grounded response generation covering aggregated chunks
        response = await self.generator.generate_response(
            query=request.message,
            scored_chunks=scored_chunks,
            history=request.history,
            case_info=case_info,
            sub_queries=sub_queries if is_compound else None,
        )

        return response

    async def _pooled_rerank_and_stitch(
        self,
        sub_queries: list[str],
        candidates: list[DocumentChunk],
    ) -> list[ScoredChunk]:
        """Rerank candidates for each sub-query and stitch top chunks together with balanced coverage."""
        sub_rankings: list[list[ScoredChunk]] = []
        top_k_per_sub = max(3, self.settings.chatbot_reranker_top_k)

        for sq in sub_queries:
            sub_ranked = await self.reranker.rerank(
                query=sq,
                candidates=candidates,
                top_k=top_k_per_sub,
                threshold=self.settings.chatbot_reranker_threshold,
            )
            # Apply high-confidence score cutoff (e.g. cutoff < 0.85) to prune tangential/evidence râu ria rules
            if sub_ranked:
                max_sub_score = sub_ranked[0].score
                if max_sub_score >= self.settings.chatbot_score_cutoff:
                    sub_ranked = [sc for sc in sub_ranked if sc.score >= self.settings.chatbot_score_cutoff]
                else:
                    sub_cutoff = max(self.settings.chatbot_reranker_threshold, max_sub_score - 0.15)
                    sub_ranked = [sc for sc in sub_ranked if sc.score >= sub_cutoff]

            sub_rankings.append(sub_ranked)

        # Balanced round-robin stitching: guarantees every sub-question has representation
        stitched_map: dict[str, ScoredChunk] = {}
        for rank_idx in range(top_k_per_sub):
            for sub_list in sub_rankings:
                if rank_idx < len(sub_list):
                    sc = sub_list[rank_idx]
                    cid = sc.chunk.chunk_id
                    if cid not in stitched_map or sc.score > stitched_map[cid].score:
                        stitched_map[cid] = sc

        combined = list(stitched_map.values())
        combined.sort(key=lambda sc: sc.score, reverse=True)
        max_total = max(self.settings.chatbot_reranker_top_k + 2, len(sub_queries) * 3)
        return combined[:max_total]


__all__ = ["ChatbotRAGPipeline"]
