"""Policy retrieval — scope filter + embed/rerank.

Filters policies by tenant / market / use case / effective time BEFORE ranking,
so other-tenant / expired clauses never surface as evidence.
"""
from __future__ import annotations

import time
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.loaders.common import read_jsonl, DATA_DIR
from backend.loaders.policy_loader import PolicyLoader
from backend.rag.embedding import EmbeddingAdapter, RerankAdapter
from backend.tracing import log_db_access, log_document_access, log_tool_usage, trace_workflow


@dataclass
class RetrievedClause:
    """A policy clause retrieved for a case."""

    clause_id: str
    policy_id: str
    version: str
    text: str
    source_ref: str
    score: float | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    stance: str = "NEUTRAL"  # FAVORS_DRIVER | AGAINST_DRIVER | NEUTRAL


class PolicyRetriever:
    """Retrieve and rerank policy clauses applicable to a case.

    By default reads policies from JSON fixtures. Set ``use_db=True`` to read
    from the SQLite ``policy_config`` table instead (used by the SQLite-only
    assessment path).
    """

    def __init__(self, settings=None, data_dir=None, use_db: bool = False) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self.data_dir = data_dir or DATA_DIR
        if use_db:
            from backend.loaders.db_loaders import DBPolicyLoader

            self.loader = DBPolicyLoader()
        else:
            self.loader = PolicyLoader(data_dir=self.data_dir)
        self.embedder = EmbeddingAdapter(settings=self.settings)
        self.reranker = RerankAdapter(settings=self.settings)

    def retrieve(
        self,
        case: dict,
        query: str | None = None,
        top_k: int | None = None,
        as_of: datetime | None = None,
        policy_version: str | None = None,
    ) -> list[RetrievedClause]:
        """Return applicable clauses, optionally reranked by relevance to ``query``."""
        trace = trace_workflow(
            case_id=case.get("case_id", "unknown"),
            name="rag.retrieve",
            metadata={
                "case_id": case.get("case_id", "unknown"),
                "query": query or "",
            },
        )
        top_k = top_k or self.settings.rag_top_k

        log_db_access(
            trace,
            table="policies",
            operation="SELECT",
            record_id=case.get("case_id", "unknown"),
            details={
                "tenant_id": case.get("tenant_id"),
                "market": case.get("market"),
                "use_case_code": case.get("use_case_code"),
                "query": query or "",
            },
        )

        t0 = time.time()
        policies = self.loader.load_applicable(
            case, query=query or "", data_dir=self.data_dir, as_of=as_of, policy_version=policy_version
        )
        duration_ms = (time.time() - t0) * 1000

        log_tool_usage(
            trace,
            tool="rag.policy_loader",
            input={
                "case_id": case.get("case_id", "unknown"),
                "query": query or "",
                "tenant_id": case.get("tenant_id"),
                "market": case.get("market"),
                "use_case_code": case.get("use_case_code"),
            },
            output={
                "policy_count": len(policies),
            },
            duration_ms=duration_ms,
            status="ok",
        )

        if not policies:
            return []

        clauses: list[RetrievedClause] = []
        for p in policies:
            doc_path = p.get("document_ref", "")
            if doc_path:
                log_document_access(
                    trace,
                    document_path=str(Path(self.data_dir) / doc_path),
                    document_type="policy",
                    record_id=p.get("clause_id"),
                    details={
                        "policy_id": p.get("policy_id"),
                        "clause_id": p.get("clause_id"),
                        "version": p.get("version"),
                        "tenant_id": p.get("tenant_id"),
                        "market": p.get("market"),
                        "use_case_codes": p.get("use_case_codes"),
                    },
                )
            clauses.append(
                RetrievedClause(
                    clause_id=p.get("clause_id", ""),
                    policy_id=p.get("policy_id", ""),
                    version=p.get("version", ""),
                    text=p.get("text", ""),
                    source_ref=p.get("source_ref", ""),
                    score=None,
                    effective_from=p.get("effective_from"),
                    effective_to=p.get("effective_to"),
                    stance=p.get("stance") or "NEUTRAL",
                )
            )

        if query and self.settings.nvidia_api_key:
            t0 = time.time()
            passages = [c.text for c in clauses]
            scored = self.reranker.rerank(query, passages, top_k=top_k)
            score_map = {idx: score for idx, score in scored}
            for idx, c in enumerate(clauses):
                c.score = score_map.get(idx)
            clauses.sort(key=lambda c: (c.score is None, -(c.score or 0.0)))
            duration_ms = (time.time() - t0) * 1000

            log_tool_usage(
                trace,
                tool="rag.rerank",
                input={
                    "query": query,
                    "passage_count": len(passages),
                    "top_k": top_k,
                },
                output={
                    "reranked_count": len(scored),
                    "top_scores": [s for _, s in scored[:top_k]],
                },
                duration_ms=duration_ms,
                status="ok",
            )
        else:
            clauses = clauses[:top_k]

        log_tool_usage(
            trace,
            tool="rag.retrieve",
            input={
                "case_id": case.get("case_id", "unknown"),
                "query": query or "",
                "top_k": top_k,
            },
            output={
                "clause_count": len(clauses),
                "clauses": [
                    {
                        "clause_id": c.clause_id,
                        "policy_id": c.policy_id,
                        "score": c.score,
                    }
                    for c in clauses
                ],
            },
            status="ok",
        )

        return clauses

    def retrieve_source_refs(self, case: dict, query: str | None = None) -> list[str]:
        """Convenience: return only source_ref strings."""
        return [c.source_ref for c in self.retrieve(case, query=query)]


__all__ = ["RetrievedClause", "PolicyRetriever"]
