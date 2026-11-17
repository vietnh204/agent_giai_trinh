"""Policy loader — filters policies by tenant / market / use case / effective time.

Policy metadata fields: policy_id, version, title, status, tenant_id, market,
use_case_codes, effective_from, effective_to, clause_id, section, text,
source_ref, document_ref, approved_by_ref, synthetic.

Only APPROVED policies whose effective window contains ``occurred_at`` and whose
tenant/market/use_case match the case are returned.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class PolicyLoader(BaseLoader):
    """Load policies applicable to a given case at its occurred_at time."""

    def load_applicable(
        self,
        case: dict,
        query: str = "",
        data_dir: Path | None = None,
    ) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        at_str = case.get("occurred_at")
        if not at_str:
            return []
        at = datetime.fromisoformat(at_str)
        candidates: list[dict[str, Any]] = []
        for policy in read_jsonl(dd / "policies" / "metadata.jsonl"):
            if policy.get("status") != "APPROVED":
                continue
            if policy.get("tenant_id") != case.get("tenant_id"):
                continue
            if policy.get("market") != case.get("market"):
                continue
            if case.get("use_case_code") not in policy.get("use_case_codes", []):
                continue
            if datetime.fromisoformat(policy["effective_from"]) > at:
                continue
            end = policy.get("effective_to")
            if end is not None and at >= datetime.fromisoformat(end):
                continue
            candidates.append(dict(policy))

        # Deliberately simple keyword ranking (not vector retrieval).
        words = set(query.casefold().split())
        candidates.sort(
            key=lambda p: (
                -len(words.intersection(p["text"].casefold().split())),
                p.get("clause_id", ""),
            )
        )
        return candidates[:5]

    def load_all(self, data_dir: Path | None = None) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        return read_jsonl(dd / "policies" / "metadata.jsonl")

    def load(self, policy_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        """Load a single policy by ID (satisfies BaseLoader abstract method)."""
        for p in self.load_all(data_dir):
            if p["policy_id"] == policy_id:
                return dict(p)
        raise ValueError(f"Unknown policy: {policy_id}")


__all__ = ["PolicyLoader"]
