"""Policy retrieval — scope filter + embed/rerank.

Filters policies by tenant / market / use case / effective time BEFORE ranking,
so other-tenant / expired clauses never surface as evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.config import get_settings
from backend.loaders.common import read_jsonl, DATA_DIR
from backend.loaders.policy_loader import PolicyLoader
from backend.rag.embedding import EmbeddingAdapter, RerankAdapter


@dataclass
class RetrievedClause:
    """A policy clause retrieved for a case."""

    clause_id: str
    policy_id: str
    version: str
    text: str
    source_ref: str
    score: float | None = None


class PolicyRetriever:
    """Retrieve and rerank policy clauses applicable to a case."""

    def __init__(self, settings=None, data_dir=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self.data_dir = data_dir or DATA_DIR
        self.loader = PolicyLoader(data_dir=self.data_dir)
        self.embedder = EmbeddingAdapter(settings=self.settings)
        self.reranker = RerankAdapter(settings=self.settings)

    def retrieve(
        self,
        case: dict,
        query: str | None = None,
        top_k: int | None = None,
    ) -> list[RetrievedClause]:
        """Return applicable clauses, optionally reranked by relevance to ``query``."""
        top_k = top_k or self.settings.rag_top_k
        policies = self.loader.load_applicable(
            case, query=query or "", data_dir=self.data_dir
        )
        if not policies:
            return []

        clauses: list[RetrievedClause] = []
        for p in policies:
            clauses.append(
                RetrievedClause(
                    clause_id=p.get("clause_id", ""),
                    policy_id=p.get("policy_id", ""),
                    version=p.get("version", ""),
                    text=p.get("text", ""),
                    source_ref=p.get("source_ref", ""),
                    score=None,
                )
            )

        if query and self.settings.nvidia_api_key:
            passages = [c.text for c in clauses]
            scored = self.reranker.rerank(query, passages, top_k=top_k)
            score_map = {idx: score for idx, score in scored}
            for idx, c in enumerate(clauses):
                c.score = score_map.get(idx)
            clauses.sort(key=lambda c: (c.score is None, -(c.score or 0.0)))
        else:
            clauses = clauses[:top_k]

        return clauses

    def retrieve_source_refs(self, case: dict, query: str | None = None) -> list[str]:
        """Convenience: return only source_ref strings."""
        return [c.source_ref for c in self.retrieve(case, query=query)]


__all__ = ["RetrievedClause", "PolicyRetriever"]
