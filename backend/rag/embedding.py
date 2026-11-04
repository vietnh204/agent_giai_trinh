"""Embed and rerank adapters for NVIDIA NIM Nemotron 3.5 Retriever models.

Embed: ``nemotron-3.5-embed-8b`` — vectorise policy clauses and case facts.
Rerank: ``nemotron-3.5-rerank-8b`` — re-score retrieved passages for relevance.

All calls go through the OpenAI-compatible NIM base URL with the API key from
``.env``. Missing key → graceful empty results (no-answer gating).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from backend.config import get_settings


@dataclass
class EmbeddedChunk:
    """A text chunk with its embedding vector and source metadata."""

    chunk_id: str
    text: str
    vector: list[float]
    source_ref: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RerankedResult:
    """A reranked chunk with a relevance score."""

    chunk: EmbeddedChunk
    score: float
    source_ref: str


class EmbeddingAdapter:
    """Call NIM ``nemotron-3.5-embed-8b`` to embed text chunks."""

    def __init__(self, settings=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self._client = None
        if self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=self.settings.nvidia_base_url,
                )
            except ImportError:
                self._client = None

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input text."""
        if self._client is None:
            return [[0.0] * 384 for _ in texts]  # dummy dimension
        try:
            response = self._client.embeddings.create(
                model=self.settings.nim_model_embed,
                input=texts,
            )
            return [item.embedding for item in response.data]
        except Exception:  # noqa: BLE001 — degrade gracefully
            return [[0.0] * 384 for _ in texts]

    def embed_one(self, text: str) -> list[float]:
        return self.embed([text])[0]


class RerankAdapter:
    """Call NIM ``nemotron-3.5-rerank-8b`` to score query vs passages.

    Uses the NVIDIA Retrieval API endpoint:
        POST {nim_retrieval_base_url}/v1/retrieval/{model_id}/rerank
    """

    def __init__(self, settings=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self._client = httpx.Client(
            base_url=self.settings.nim_retrieval_base_url,
            headers={
                "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=60.0,
        ) if self.settings.nvidia_api_key else None

    def rerank(
        self, query: str, passages: list[str], top_k: int | None = None
    ) -> list[tuple[int, float]]:
        """Return list of (passage_index, score) sorted by score desc."""
        if self._client is None or not passages:
            return list(enumerate([0.5] * len(passages)))
        try:
            model_id = self.settings.nim_model_rerank
            # model_id có dạng "nvidia/nemotron-3.5-rerank-8b" → giữ nguyên trong URL path
            url = f"/v1/retrieval/{model_id}/rerank"

            payload = {
                "query": query,
                "passages": passages,
            }

            response = self._client.post(url, json=payload)
            if response.status_code == 404:
                return list(enumerate([0.5] * len(passages)))
            response.raise_for_status()

            data = response.json()
            # Parse scores from response (format may vary)
            scores: list[float] = []
            if isinstance(data, dict):
                # Try common fields
                results = data.get("results", data.get("data", data.get("scores", [])))
                if isinstance(results, list):
                    for item in results:
                        if isinstance(item, dict):
                            scores.append(float(item.get("score", item.get("relevance", 0.5))))
                        elif isinstance(item, (int, float)):
                            scores.append(float(item))
                elif isinstance(results, (int, float)):
                    scores.append(float(results))

            # Nếu không parse được, gán điểm mặc định
            if not scores or len(scores) != len(passages):
                scores = [0.5] * len(passages)

            scored = list(enumerate(scores))
            scored.sort(key=lambda x: x[1], reverse=True)
            if top_k is not None:
                scored = scored[:top_k]
            return scored
        except Exception:  # noqa: BLE001
            return list(enumerate([0.5] * len(passages)))


__all__ = ["EmbeddedChunk", "RerankedResult", "EmbeddingAdapter", "RerankAdapter"]
