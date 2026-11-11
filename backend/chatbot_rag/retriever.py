"""Stage 1 of Chatbot RAG: Candidate Retrieval with Hybrid Search.

Performs Hybrid Search (Dense Vector Cosine Similarity + Sparse Lexical Scoring)
with mandatory scope pre-filtering (tenant, market, use-case, validity).
Retrieves Top 20-30 candidate chunks.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from backend.config import Settings, get_settings
from schemas.rag import DocumentChunk, RetrievalFilter, ScoredChunk

if TYPE_CHECKING:
    from backend.db.vector_store import PolicyVectorRepository

logger = logging.getLogger(__name__)


class ChatbotRetriever:
    """Retrieves initial candidate chunks for the driver chatbot using Hybrid Search."""

    def __init__(
        self,
        settings: Settings | None = None,
        vector_repo: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        if vector_repo is None:
            from backend.db.vector_store import PolicyVectorRepository
            self.vector_repo = PolicyVectorRepository(settings=self.settings)
        else:
            self.vector_repo = vector_repo

    async def retrieve_candidates(
        self,
        query: str,
        filters: RetrievalFilter,
        top_k: int | None = None,
    ) -> list[DocumentChunk]:
        """Retrieve initial candidate chunks (default 20-30) for Cross-Encoder reranking.
        
        Args:
            query: The user/driver query text.
            filters: Mandatory scope filters (tenant, market, use_case, timestamp).
            top_k: Number of candidates to return (defaults to settings.chatbot_retriever_candidates).
            
        Returns:
            List of candidate DocumentChunk objects.
        """
        k = top_k or self.settings.chatbot_retriever_candidates
        logger.debug("Retrieving top %d candidates for query: %r", k, query)

        scored_chunks: list[ScoredChunk] = await self.vector_repo.search_hybrid(
            query=query,
            filters=filters,
            top_k=k,
            dense_weight=0.6,
        )

        return [sc.chunk for sc in scored_chunks]


__all__ = ["ChatbotRetriever"]
