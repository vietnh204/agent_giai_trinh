"""Complete Two-Stage RAG Pipeline for Driver Chatbot with Session Memory.

Orchestrates:
  Session Context -> Query Decomposition & Coreference Rewriting (Multi-turn Memory)
                  -> Hybrid Retrieval (Top 20-30 Chunks)
                  -> Cross-Encoder Reranker & Confidence Threshold (Top 3-5 Chunks)
                  -> Grounded Response Generator with Article/Clause Citations
                  -> Automatic Session Persistence.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import Any, AsyncGenerator

from backend.config import Settings, get_settings
from backend.chatbot_rag.decomposer import QueryDecomposer
from backend.tracing import observe
from backend.chatbot_rag.deduplicator import deduplicate_chunks
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail, is_greeting
from backend.chatbot_rag.reranker import ChatbotReranker
from backend.chatbot_rag.retriever import ChatbotRetriever
from schemas.chatbot import (
    ChatMessage,
    ChatbotQueryRequest,
    ChatbotResponse,
    ChatbotStreamChunk,
    ChatbotStreamChunkType,
    MessageRole,
)
from schemas.rag import DocumentChunk, RetrievalFilter, ScoredChunk

logger = logging.getLogger(__name__)


FOLLOWUP_MARK = re.compile(r"(?<!\w)(đó|này|ấy|kia|vậy|thế|còn|nữa|trên)(?!\w)")
CASE_FOLLOWUP =re.compile(r"(lỗi|vi phạm|hồ sơ|cờ|sự cố|chuyến|cuốc|trường hợp)\s+(này|đó|ấy|kia)")

# Phản hồi xác nhận không phải câu hỏi ("thế à", "ok"): trả lời ngắn, không retrieval, tránh dump điều khoản.
ACK_PARTICLES = {"à", "ạ", "hả", "nhé", "nha", "nhỉ", "ha", "ơi"}
ACK_PHRASES = {
    "thế", "vậy", "ừ", "ừm", "ờ", "ồ", "ok", "oke", "okay", "vâng", "dạ", "được",
    "hiểu", "hiểu rồi", "rõ", "rõ rồi", "ra vậy", "ừ hiểu", "ừ vậy", "vậy thì", "thế thì", "thật",
}
ACK_REPLY = (
    "Em vẫn đang nghe ạ. Bác tài cần làm rõ thông tin gì nữa không ạ?"
)


def is_acknowledgement(message: str) -> bool:
    """Câu chỉ là phản hồi xác nhận, không có nội dung nghiệp vụ (khớp toàn bộ, không khớp một phần)."""
    words = re.sub(r"[?!.,~…]+", " ", message.casefold()).split()
    while words and words[-1] in ACK_PARTICLES:
        words.pop()
    return bool(words) and " ".join(words) in ACK_PHRASES


class ChatbotRAGPipeline:
    """Orchestrator for the two-stage driver policy & appeal chatbot RAG.

    Includes Query Decomposition for compound queries with Cosine Similarity
    filtering for duplicate context and spam, Multi-Retrieval,
    Pooled Cross-Encoder Reranking, Context Stitching, and Session Memory persistence.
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
        chat_repo: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or ChatbotEmbeddingAdapter(settings=self.settings)
        self.retriever = retriever or ChatbotRetriever(settings=self.settings)
        self.reranker = reranker or ChatbotReranker(settings=self.settings)
        self.generator = generator or ChatbotGenerator(settings=self.settings)
        self.guardrail = guardrail or (
            DomainRelevanceGuardrail(embed_ex_fn=self.embedder.embed_ex)
            if getattr(self.settings, "enable_nim_embeddings", False) and self.settings.nvidia_api_key
            else DomainRelevanceGuardrail()
        )
        self.decomposer = decomposer or QueryDecomposer(settings=self.settings, embedder=self.embedder)
        if chat_repo is not None:
            self.chat_repo = chat_repo
        else:
            try:
                from backend.db.repository import ChatRepository
                self.chat_repo = ChatRepository()
            except Exception:
                self.chat_repo = None

    async def _stream_fixed_response(
        self,
        message: str,
        resp: ChatbotResponse,
        session_id: str | None,
    ) -> AsyncGenerator[ChatbotStreamChunk, None]:
        """Stream một câu trả lời cố định (từ chối / xác nhận) và lưu phiên hội thoại."""
        resp.session_id = session_id
        for token in re.findall(r"\S+|\s+", resp.answer):
            yield ChatbotStreamChunk(type=ChatbotStreamChunkType.TOKEN, token=token)
        yield ChatbotStreamChunk(
            type=ChatbotStreamChunkType.DONE,
            response=resp,
            citations=[],
            suggested_actions=resp.suggested_actions,
            confidence_score=0.0,
            has_grounding=False,
        )
        if session_id and self.chat_repo:
            try:
                self.chat_repo.add_message(session_id, role="user", content=message)
                self.chat_repo.add_message(session_id, role="assistant", content=resp.answer)
            except Exception as exc:
                logger.warning("Failed to persist fixed session message: %s", exc)

    async def answer_query_stream(
        self,
        request: ChatbotQueryRequest,
        case_info: dict[str, Any] | None = None,
    ) -> AsyncGenerator[ChatbotStreamChunk, None]:
        """Run complete two-stage RAG flow and stream each token in real-time.

        Args:
            request: The driver's question with tenant, market, session_id, and history context.
            case_info: Optional metadata about the specific flagged case.

        Yields:
            ChatbotStreamChunk items: tokens as generated by LLM, followed by final done response.
        """
        session_id = request.session_id
        logger.info(
            "Chatbot query received (stream): %r (session: %s, tenant: %s, market: %s)",
            request.message,
            session_id,
            request.tenant_id,
            request.market,
        )

        # 0a. Resolve effective conversation history (Client history or Server Session Memory)
        effective_tenant = "DEMO_TENANT" if request.tenant_id in ("GSM_SMART_CAR", "GSM", "DEFAULT", None, "") else request.tenant_id
        effective_case_id = "DEMO_C001" if request.case_id == "VIO-2026-001" else (request.case_id or None)
        effective_history: list[ChatMessage] = list(request.history) if request.history else []
        if session_id and not effective_history and self.chat_repo:
            try:
                self.chat_repo.get_or_create_session(
                    session_id=session_id,
                    driver_ref=request.driver_ref,
                    case_id=effective_case_id,
                    tenant_id=effective_tenant,
                    market=request.market,
                )
                db_messages = self.chat_repo.get_session_messages(
                    session_id=session_id,
                    limit=getattr(self.settings, "chatbot_max_history_turns", 6) * 2,
                )
                for m in db_messages:
                    effective_history.append(
                        ChatMessage(
                            role=MessageRole(m["role"]),
                            content=m["content"],
                        )
                    )
            except Exception as exc:
                logger.warning("Could not auto-load session history for %s: %s", session_id, exc)

        # 0b. Conversational Greeting check -> bypass retrieval for immediate friendly response
        if is_greeting(request.message):
            final_greeting_resp: ChatbotResponse | None = None
            async for chunk in self.generator.generate_response_stream(
                query=request.message,
                scored_chunks=[],
                history=effective_history,
                case_info=case_info,
            ):
                if chunk.type == ChatbotStreamChunkType.DONE and chunk.response:
                    chunk.response.session_id = session_id
                    final_greeting_resp = chunk.response
                yield chunk

            if session_id and self.chat_repo and final_greeting_resp:
                try:
                    self.chat_repo.add_message(session_id, role="user", content=request.message)
                    self.chat_repo.add_message(session_id, role="assistant", content=final_greeting_resp.answer)
                except Exception as exc:
                    logger.warning("Failed to persist greeting session message: %s", exc)
            return

        # 0c. Phản hồi xác nhận ("thế à", "ok"): không phải câu hỏi, không retrieval để khỏi dump điều khoản
        if is_acknowledgement(request.message):
            ack_resp = ChatbotResponse(
                answer=ACK_REPLY,
                citations=[],
                confidence_score=0.0,
                has_grounding=False,
                suggested_actions=self.generator.suggester.get_top_frequent_questions(top_k=4),
            )
            async for chunk in self._stream_fixed_response(request.message, ack_resp, session_id):
                yield chunk
            return

        # 1. Strict Domain Guardrail: Block off-topic / out-of-domain queries immediately
        # Chỉ mượn ngữ cảnh khi câu có dấu hiệu tham chiếu ("đó", "vậy", "còn"...): tránh đề tài lạ lọt qua nhờ lượt trước.
        prior_user_turns = ""
        if FOLLOWUP_MARK.search(request.message.casefold()):
            prior_user_turns = " ".join(m.content for m in effective_history[-4:] if m.role == MessageRole.USER)
        is_relevant, refusal_reason = self.guardrail.check_domain_relevance(request.message, context=prior_user_turns)
        # Inside a case chat, "lỗi này / vi phạm này" points at the bound case, so it is in domain by context.
        if not is_relevant and case_info and CASE_FOLLOWUP.search(request.message.casefold()):
            is_relevant = True
        if not is_relevant:
            logger.info("Guardrail blocked out-of-domain query: %r (%s)", request.message, refusal_reason)
            top_questions = self.generator.suggester.get_top_frequent_questions(top_k=4)
            refusal_response = self.guardrail.build_refusal_response(
                reason=refusal_reason,
                top_questions=top_questions,
            )
            async for chunk in self._stream_fixed_response(request.message, refusal_response, session_id):
                yield chunk
            return

        # 2. Build mandatory pre-retrieval scope filter with timezone-aware UTC datetime
        if effective_tenant in ("GSM_SMART_CAR", "GSM", "DEFAULT", None, ""):
            effective_tenant = "DEMO_TENANT"

        filters = RetrievalFilter(
            tenant_id=effective_tenant,
            market=request.market or "VN",
            use_case_code=request.use_case_code or "DEMO_TRIP_ROUTE_REVIEW",
            target_time=datetime.now(timezone.utc),
            status="APPROVED",
        )

        # 3. Query Decomposition & Coreference Resolution using History
        sub_queries = await self.decomposer.decompose(request.message, history=effective_history)
        is_compound = len(sub_queries) > 1

        if is_compound:
            logger.info("Decomposed compound query into %d sub-questions: %s", len(sub_queries), sub_queries)
        else:
            logger.debug("Single intent query (contextualized): %r", sub_queries)

        # 4. Multi-Retrieval: Hybrid Search for each sub-question concurrently & deduplicate candidate chunks
        unique_candidates: dict[str, DocumentChunk] = {}
        k_per_query = max(15, self.settings.chatbot_retriever_candidates // max(1, len(sub_queries)))

        retrieval_tasks = [
            self.retriever.retrieve_candidates(
                query=sq,
                filters=filters,
                top_k=k_per_query,
            )
            for sq in sub_queries
        ]
        retrieval_results = await asyncio.gather(*retrieval_tasks)

        for chunks in retrieval_results:
            for chunk in chunks:
                if chunk.chunk_id not in unique_candidates:
                    unique_candidates[chunk.chunk_id] = chunk

        candidates = list(unique_candidates.values())
        logger.debug("Multi-retrieval gathered %d unique candidate chunks", len(candidates))

        # 5. Pooled Reranking & Chunk Stitching (Cross-Encoder rerank across sub-questions)
        if not is_compound:
            scored_chunks = await self.reranker.rerank(
                query=sub_queries[0] if sub_queries else request.message,
                candidates=candidates,
                top_k=self.settings.chatbot_reranker_top_k,
                threshold=self.settings.chatbot_reranker_threshold,
            )
            if scored_chunks and scored_chunks[0].score >= self.settings.chatbot_score_cutoff:
                scored_chunks = [
                    sc for sc in scored_chunks
                    if sc.score >= self.settings.chatbot_score_cutoff
                ]
        else:
            scored_chunks = await self._pooled_rerank_and_stitch(
                sub_queries=sub_queries,
                candidates=candidates,
            )

        # 5b. Deduplication Layer: filter chunks with text similarity > 85% and merge clause citations
        scored_chunks = deduplicate_chunks(
            scored_chunks,
            threshold=self.settings.chatbot_dedup_similarity_threshold,
        )

        logger.debug(
            "Stage 2 retained %d deduplicated chunks passing threshold %.2f",
            len(scored_chunks),
            self.settings.chatbot_reranker_threshold,
        )

        # 6. Stage 3: Grounded response streaming covering aggregated chunks & memory history
        final_answer_resp: ChatbotResponse | None = None
        async for chunk in self.generator.generate_response_stream(
            query=request.message,
            scored_chunks=scored_chunks,
            history=effective_history,
            case_info=case_info,
            sub_queries=sub_queries if is_compound else None,
        ):
            if chunk.type == ChatbotStreamChunkType.DONE and chunk.response:
                chunk.response.session_id = session_id
                final_answer_resp = chunk.response
            yield chunk

        # 7. Auto-persist conversation turn to Server-side Session Memory
        if session_id and self.chat_repo and final_answer_resp:
            try:
                self.chat_repo.add_message(session_id, role="user", content=request.message)
                citations_data = [c.model_dump() for c in final_answer_resp.citations] if final_answer_resp.citations else []
                self.chat_repo.add_message(
                    session_id,
                    role="assistant",
                    content=final_answer_resp.answer,
                    citations=citations_data,
                )
                logger.info("Persisted 2 turns to session %s in ChatRepository", session_id)
            except Exception as exc:
                logger.warning("Failed to auto-persist chat session message: %s", exc)

    @observe(name="chatbot.answer_query", as_type="span")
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
            ChatbotResponse with grounded answer, citations, confidence score, and session_id.
        """
        final_response: ChatbotResponse | None = None
        async for chunk in self.answer_query_stream(request, case_info=case_info):
            if chunk.type == ChatbotStreamChunkType.DONE and chunk.response:
                final_response = chunk.response

        if final_response:
            final_response.session_id = request.session_id
            return final_response

        refusal = self.guardrail.build_refusal_response(reason="Không thể hoàn tất phản hồi.")
        refusal.session_id = request.session_id
        return refusal

    async def _pooled_rerank_and_stitch(
        self,
        sub_queries: list[str],
        candidates: list[DocumentChunk],
    ) -> list[ScoredChunk]:
        """Rerank candidates for each sub-query in batch and stitch top chunks together with balanced coverage."""
        top_k_per_sub = max(3, self.settings.chatbot_reranker_top_k)

        raw_sub_rankings = await self.reranker.rerank_batch(
            queries=sub_queries,
            candidates=candidates,
            top_k=top_k_per_sub,
            threshold=self.settings.chatbot_reranker_threshold,
        )

        sub_rankings: list[list[ScoredChunk]] = []
        for sub_ranked in raw_sub_rankings:
            if sub_ranked:
                max_sub_score = sub_ranked[0].score
                if max_sub_score >= self.settings.chatbot_score_cutoff:
                    sub_ranked = [sc for sc in sub_ranked if sc.score >= self.settings.chatbot_score_cutoff]
                else:
                    sub_cutoff = max(self.settings.chatbot_reranker_threshold, max_sub_score - 0.15)
                    sub_ranked = [sc for sc in sub_ranked if sc.score >= sub_cutoff]

            sub_rankings.append(sub_ranked)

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
