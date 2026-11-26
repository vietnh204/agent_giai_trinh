"""Vector store and metadata-filtered policy repository for RAG.

Provides hybrid retrieval (Dense Vector Cosine Similarity + Sparse Lexical Scoring)
with strict pre-filtering by tenant, market, use_case, and validity timestamp.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import Settings, get_settings
from backend.loaders.common import DATA_DIR, read_jsonl
from backend.loaders.policy_loader import select_versions
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter as EmbeddingAdapter, compute_cosine_similarity
from schemas.rag import DocumentChunk, PolicyClauseMetadata, RetrievalFilter, ScoredChunk

logger = logging.getLogger(__name__)


def _tokens(text: str) -> list[str]:
    """Từ viết thường (giữ tần suất) cho BM25."""
    cleaned = re.sub(r"[^\w\s]", " ", text.casefold())
    return [w for w in cleaned.split() if len(w) > 1]


def _tokenize(text: str) -> set[str]:
    """Tokenize text into lowercase words/terms for lexical matching."""
    return set(_tokens(text))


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
        # Nguồn vector của index ("nim" | "hash"). Câu hỏi chỉ so cosine được khi cùng nguồn.
        self._index_source: str = "hash"
        # Thống kê BM25 theo tập candidate (khóa = các chunk_id); xóa khi nạp lại index.
        self._bm25_stats: dict[tuple[str, ...], tuple] = {}

    def _load_and_index_sync(self, force: bool = False) -> None:
        """Synchronously load policy clauses and calculate embeddings if needed."""
        if self._indexed and self._chunks and not force:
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
        self._index_source = "hash"
        if texts_to_embed:
            try:
                vectors, self._index_source = self.embedder.embed_ex(texts_to_embed, input_type="passage")
                for chunk, vec in zip(chunks, vectors):
                    chunk.vector = vec
                logger.debug(
                    "Successfully indexed %d policy clauses with embedding vectors (source=%s)",
                    len(chunks),
                    self._index_source,
                )
            except Exception as exc:
                logger.warning("Policy embedding indexing encountered exception: %s", exc)

        self._chunks = chunks
        self._bm25_stats = {}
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

    async def _reindex_with_nim(self) -> None:
        """Dựng lại index bằng NIM nếu index hiện đang là vector hash."""
        if self._lock is None:
            self._lock = asyncio.Lock()
        async with self._lock:
            if self._index_source != "nim":
                self._load_and_index_sync(force=True)

    def _bm25(
        self, query: str, candidates: list[DocumentChunk], k1: float = 1.5, b: float = 0.75
    ) -> list[float]:
        """BM25 chuẩn hóa về [0, 1] (chia cho điểm cao nhất); IDF tính trên chính tập candidate đã lọc phạm vi."""
        key = tuple(c.chunk_id for c in candidates)
        stats = self._bm25_stats.get(key)
        if stats is None:
            tfs = [Counter(_tokens(c.text)) for c in candidates]
            df = Counter(w for tf in tfs for w in tf)
            n = len(tfs)
            idf = {w: math.log((n - d + 0.5) / (d + 0.5) + 1) for w, d in df.items()}
            lens = [sum(tf.values()) for tf in tfs]
            stats = (tfs, idf, lens, max(sum(lens) / max(n, 1), 1.0))
            self._bm25_stats[key] = stats
        tfs, idf, lens, avgdl = stats
        qt = set(_tokens(query))
        scores = [
            sum(idf[w] * tf[w] * (k1 + 1) / (tf[w] + k1 * (1 - b + b * ln / avgdl)) for w in qt if w in tf)
            for tf, ln in zip(tfs, lens)
        ]
        top = max(scores, default=0.0)
        return [s / top for s in scores] if top > 0 else scores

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
        dense_weight: float | None = None,
    ) -> list[ScoredChunk]:
        """Perform hybrid search (Dense Vector + BM25) on filtered chunks."""
        await self.ensure_indexed()

        # 1. Mandatory metadata filtering
        candidates = self.filter_clauses(filters)
        if not candidates:
            return []

        # 2. Dense retrieval (vector similarity)
        query_vector: list[float] | None = None
        query_source: str | None = None
        try:
            query_vector, query_source = await self.embedder.aembed_one_ex(query, "query")
            if query_source != self._index_source:
                if query_source == "nim":
                    # Index dựng lúc NIM lỗi (vector hash) mà NIM đã hoạt động lại: dựng lại cho cùng không gian.
                    await self._reindex_with_nim()
                    candidates = self.filter_clauses(filters)
                if query_source != self._index_source:
                    # Hash và NIM là hai không gian khác nhau: cosine giữa chúng vô nghĩa, bỏ nhánh dense.
                    logger.warning(
                        "Câu hỏi embed bằng %s nhưng index là %s; dùng tìm kiếm lexical cho câu này.",
                        query_source,
                        self._index_source,
                    )
                    query_vector = None
        except Exception as exc:
            logger.debug("Query embedding failed (%s), falling back to lexical search", exc)
            query_vector = None

        # Trọng số dense theo không gian vector. NIM 0.85: đo trên 296 câu tốt hơn 0.7 (scripts/measure_retrieval.py);
        # hash 0: không đóng góp khi đã có BM25, chỉ còn BM25.
        if dense_weight is None:
            dense_weight = {"nim": 0.85, "hash": 0.0}.get(query_source, 0.0)

        # 3. Score candidate chunks
        lexical_scores = self._bm25(query, candidates)
        scored_candidates: list[ScoredChunk] = []
        has_dense = False

        for chunk, lexical_score in zip(candidates, lexical_scores):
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
