"""Vector store and metadata-filtered policy repository for RAG.

Provides hybrid retrieval (Dense Vector Cosine Similarity + Sparse Lexical Scoring)
with strict pre-filtering by tenant, market, use_case, and validity timestamp.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import Settings, get_settings
from backend.loaders.common import DATA_DIR, read_jsonl
from backend.loaders.policy_loader import select_versions
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter as EmbeddingAdapter, compute_cosine_similarity
from schemas.rag import DocumentChunk, PolicyClauseMetadata, RetrievalFilter, ScoredChunk

logger = logging.getLogger(__name__)


def _tokenize(text: str) -> set[str]:
    """Tokenize text into lowercase words/terms for lexical matching."""
    cleaned = re.sub(r"[^\w\s]", " ", text.casefold())
    return {w for w in cleaned.split() if len(w) > 1}


_cosine_similarity = compute_cosine_similarity


def _to_utc(dt: datetime) -> datetime:
    """Normalize datetime to UTC for safe comparisons."""
    if dt.tzinfo is None:
        # Default to UTC if naive
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class PolicyVectorRepository:
    """Repository managing policy embeddings with strict metadata pre-filtering."""

    def __init__(
        self,
        settings: Settings | None = None,
        data_dir: Path | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.data_dir = data_dir or self.settings.data_dir
        self.embedder = EmbeddingAdapter(settings=self.settings)
        self._chunks: list[DocumentChunk] = []
        self._indexed: bool = False
        self._lock: asyncio.Lock | None = None

    def _load_and_index_sync(self) -> None:
        """Synchronously load policy clauses and calculate embeddings if needed."""
        if self._indexed and self._chunks:
            return

        policies_path = Path(self.data_dir) / "policies" / "metadata.jsonl"
        if not policies_path.exists():
            return

        raw_policies = read_jsonl(policies_path)
        chunks: list[DocumentChunk] = []
        texts_to_embed: list[str] = []

        for p in raw_policies:
            chunk = DocumentChunk(
                chunk_id=f"{p['policy_id']}#{p['clause_id']}",
                text=p.get("text", ""),
                source_ref=p.get("source_ref", f"policy:{p['policy_id']}:{p.get('version', '1.0')}:{p['clause_id']}"),
                metadata=p,
                vector=None,
            )
            chunks.append(chunk)
            texts_to_embed.append(chunk.text)

        # Batch embed: use NIM API if enabled, otherwise use deterministic fallback for true hybrid retrieval
        if texts_to_embed:
            try:
                vectors = self.embedder.embed(texts_to_embed, input_type="passage")
                for chunk, vec in zip(chunks, vectors):
                    chunk.vector = vec
                logger.debug("Successfully indexed %d policy clauses with embedding vectors", len(chunks))
            except Exception as exc:
                logger.warning("Policy embedding indexing encountered exception: %s", exc)

        self._chunks = chunks
        self._indexed = True

    async def ensure_indexed(self) -> None:
        """Asynchronously ensure policies are loaded and indexed without blocking the event loop."""
        if self._indexed:
            return
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            if not self._indexed:
                self._load_and_index_sync()

    def filter_clauses(
        self,
        filters: RetrievalFilter,
    ) -> list[DocumentChunk]:
        """Apply strict scope filtering before similarity search.

        Rules:
          1. status == 'APPROVED'
          2. tenant_id matches
          3. market matches
          4. use_case_code matches
          5. effective_from <= target_time < (effective_to or inf)
        """
        raw_target = filters.target_time or datetime.now(timezone.utc)
        target_utc = _to_utc(raw_target)
        candidates: list[DocumentChunk] = []

        for chunk in self._chunks:
            meta = chunk.metadata
            if meta.get("status") != filters.status:
                continue
            if meta.get("tenant_id") != filters.tenant_id:
                continue
            if meta.get("market") != filters.market:
                continue
            if filters.use_case_code not in meta.get("use_case_codes", []):
                continue

            try:
                eff_from = _to_utc(datetime.fromisoformat(meta["effective_from"]))
                if eff_from > target_utc:
                    continue
                eff_to_str = meta.get("effective_to")
                if eff_to_str:
                    eff_to = _to_utc(datetime.fromisoformat(eff_to_str))
                    if target_utc >= eff_to:
                        continue
            except (ValueError, KeyError):
                continue

            candidates.append(chunk)

        return select_versions(candidates, lambda c: c.metadata, filters.policy_version)

    async def search_hybrid(
        self,
        query: str,
        filters: RetrievalFilter,
        top_k: int = 25,
        dense_weight: float = 0.6,
    ) -> list[ScoredChunk]:
        """Perform hybrid search (Dense Vector + Lexical Overlap) on filtered chunks."""
        await self.ensure_indexed()

        # 1. Mandatory metadata filtering
        candidates = self.filter_clauses(filters)
        if not candidates:
            return []

        # 2. Dense retrieval (vector similarity)
        query_vector: list[float] | None = None
        try:
            query_vector = await self.embedder.aembed_one(query, "query")
        except Exception as exc:
            logger.debug("Query embedding failed (%s), falling back to lexical search", exc)
            query_vector = None

        # 3. Score candidate chunks
        query_tokens = _tokenize(query)
        scored_candidates: list[ScoredChunk] = []
        has_dense = False

        for chunk in candidates:
            # Lexical score (Jaccard-like keyword overlap)
            chunk_tokens = _tokenize(chunk.text)
            lexical_score = 0.0
            if query_tokens and chunk_tokens:
                intersection = query_tokens.intersection(chunk_tokens)
                lexical_score = len(intersection) / len(query_tokens)

            # Dense score
            vector_score = 0.0
            if query_vector is not None and chunk.vector is not None and any(chunk.vector):
                vector_score = _cosine_similarity(query_vector, chunk.vector)
                # Map [-1, 1] cosine to [0, 1]
                vector_score = max(0.0, (vector_score + 1.0) / 2.0)
                has_dense = True

            # Hybrid score
            if query_vector is not None and chunk.vector is not None and any(chunk.vector):
                final_score = (dense_weight * vector_score) + ((1.0 - dense_weight) * lexical_score)
            else:
                final_score = lexical_score

            scored_candidates.append(
                ScoredChunk(chunk=chunk, score=final_score, stage="retrieval")
            )

        if not has_dense:
            logger.info("Hybrid search running in lexical-only mode for query: %r", query)

        # 4. Sort descending by score and pick top_k
        scored_candidates.sort(key=lambda x: x.score, reverse=True)
        return scored_candidates[:top_k]


__all__ = ["PolicyVectorRepository"]
