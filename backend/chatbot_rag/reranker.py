"""Stage 2 of Chatbot RAG: Cross-Encoder Reranker & Confidence Thresholding.

Re-scores retrieved candidate chunks using NVIDIA Nemotron 3.5 Reranker
and filters out low-confidence passages below the threshold.
Selects Top 3-5 chunks.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
from typing import Any

import httpx

from backend.config import Settings, get_settings
from schemas.rag import DocumentChunk, ScoredChunk

logger = logging.getLogger(__name__)


VIETNAMESE_STOPWORDS = {
    "tại", "sao", "tôi", "bị", "là", "và", "của", "cho", "các", "những", "làm", "gì",
    "hãy", "chỉ", "cách", "nào", "được", "có", "không", "thì", "đã", "đang", "sẽ",
    "với", "về", "ở", "này", "đó", "ra", "vào", "đến", "từ", "một", "hai", "ba",
    "bạn", "mình", "anh", "chị", "em", "như", "thế", "nào", "bao", "nhiêu", "rồi",
    "trên", "dưới", "cần",
}


def _normalize_rerank_logit(logit: float) -> float:
    """Calibrate raw Cross-Encoder logit to a [0, 1] confidence probability.

    Nemotron-3.5-Rerank-8b outputs raw logits roughly between -4.0 and -1.0 for Vietnamese:
      - Logit >= -3.20 -> Relevant policy (calibrated score >= 0.58)
      - Logit ~= -3.30 -> Baseline cutoff (calibrated score ~ 0.50)
      - Logit <= -3.45 -> Weak / noise (calibrated score < 0.38)
      - Logit <= -3.70 -> Completely irrelevant (calibrated score < 0.20)
    """
    exponent = -3.5 * (logit - (-3.30))
    exponent = max(-15.0, min(15.0, exponent))
    return 1.0 / (1.0 + math.exp(exponent))


class ChatbotReranker:
    """Cross-Encoder reranker applying confidence thresholds to filter candidate chunks."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def rerank(
        self,
        query: str,
        candidates: list[DocumentChunk],
        top_k: int | None = None,
        threshold: float | None = None,
    ) -> list[ScoredChunk]:
        """Rerank candidates using Cross-Encoder model and filter by confidence threshold.

        Args:
            query: The driver query.
            candidates: List of candidate chunks from retriever (Stage 1).
            top_k: Number of chunks to select (default: 3-5).
            threshold: Minimum score threshold (default: settings.chatbot_reranker_threshold).

        Returns:
            List of ScoredChunk objects meeting the threshold, sorted descending by score.
        """
        k = top_k or self.settings.chatbot_reranker_top_k
        min_score = threshold if threshold is not None else self.settings.chatbot_reranker_threshold

        if not candidates:
            return []

        passages = [f"{c.metadata.get('title', '')} {c.text}".strip() for c in candidates]
        scores = await self._score_passages(query, passages)

        scored_list: list[ScoredChunk] = []
        for chunk, score in zip(candidates, scores):
            if score >= min_score:
                scored_list.append(
                    ScoredChunk(chunk=chunk, score=round(score, 4), stage="rerank")
                )
            else:
                logger.debug(
                    "Filtered out chunk %s: score %.3f < threshold %.3f",
                    chunk.chunk_id,
                    score,
                    min_score,
                )

        scored_list.sort(key=lambda sc: sc.score, reverse=True)
        return scored_list[:k]

    async def rerank_batch(
        self,
        queries: list[str],
        candidates: list[DocumentChunk],
        top_k: int | None = None,
        threshold: float | None = None,
    ) -> list[list[ScoredChunk]]:
        """Rerank candidates for multiple sub-queries concurrently to minimize round-trip latency.

        Args:
            queries: List of decomposed sub-queries.
            candidates: Shared list of candidate chunks.
            top_k: Top chunks to keep per sub-query.
            threshold: Minimum score cutoff.

        Returns:
            List of lists of ScoredChunk for each sub-query.
        """
        if not queries:
            return []
        if not candidates:
            return [[] for _ in queries]

        tasks = [
            self.rerank(query=q, candidates=candidates, top_k=top_k, threshold=threshold)
            for q in queries
        ]
        return await asyncio.gather(*tasks)

    async def _score_passages(self, query: str, passages: list[str]) -> list[float]:
        """Call NVIDIA NIM Rerank API or compute fallback lexical scores asynchronously."""
        if not self.settings.nvidia_api_key:
            return self._fallback_score(query, passages)

        url = f"{self.settings.nim_retrieval_base_url}/v1/retrieval/{self.settings.nim_model_rerank}/reranking"
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.nim_model_rerank,
            "query": {"text": query},
            "passages": [{"text": p} for p in passages],
        }

        ssl_verify = getattr(self.settings, "ssl_verify", True)
        try:
            resp = None
            try:
                async with httpx.AsyncClient(timeout=15.0, verify=ssl_verify) as client:
                    resp = await client.post(url, headers=headers, json=payload)
            except Exception as conn_exc:
                err_text = str(conn_exc).lower()
                if "certificate verify failed" in err_text or "cert_verify_failed" in err_text or "certificate_verify_failed" in err_text:
                    logger.warning("⚠️ [Reranker] Gặp lỗi SSL certificate verification. Tự động thử lại với verify=False...")
                    async with httpx.AsyncClient(timeout=15.0, verify=False) as insecure_client:
                        resp = await insecure_client.post(url, headers=headers, json=payload)
                else:
                    raise conn_exc

            if resp is not None and resp.status_code == 200:
                data = resp.json()
                rankings = data.get("rankings", [])
                score_map = {
                    r["index"]: _normalize_rerank_logit(float(r.get("logit", -3.3)))
                    for r in rankings
                }
                return [score_map.get(i, 0.5) for i in range(len(passages))]
            else:
                status_code = resp.status_code if resp is not None else -1
                logger.info("NIM Rerank API returned status %d, using deterministic fallback", status_code)
                return self._fallback_score(query, passages)
        except Exception as exc:
            logger.info("NIM Reranker unavailable (%s), using deterministic fallback scoring", exc)
            return self._fallback_score(query, passages)

    def _fallback_score(self, query: str, passages: list[str]) -> list[float]:
        """Conservative deterministic relevance fallback.

        Strict rules:
        - Filters out extensive Vietnamese conversational stopwords.
        - Requires at least 2 distinct matching keywords (or high ratio) to cross threshold.
        - Single incidental word overlap never passes confidence threshold.
        """
        q_words = set(re.findall(r"\w+", query.casefold()))
        meaningful_q_words = q_words - VIETNAMESE_STOPWORDS
        if not meaningful_q_words:
            meaningful_q_words = q_words

        if not meaningful_q_words:
            return [0.1] * len(passages)

        scores: list[float] = []
        for p in passages:
            p_words = set(re.findall(r"\w+", p.casefold()))
            overlap_words = meaningful_q_words.intersection(p_words)
            overlap_count = len(overlap_words)
            ratio = overlap_count / len(meaningful_q_words)

            if overlap_count >= 2:
                score = 0.52 + (0.43 * min(1.0, ratio))
            elif overlap_count == 1 and ratio >= 0.40:
                score = 0.48
            else:
                score = round(0.10 + (0.20 * ratio), 3)

            scores.append(round(score, 4))
        return scores


__all__ = ["ChatbotReranker"]
