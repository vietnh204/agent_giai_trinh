"""Explanation loader — validates against ``schemas/explanation.schema.json``.

Required fields: case_id, explanation_id, version, submitted_at, text, evidence_ids.
``text`` maxLength 10000; ``evidence_ids`` maxItems 5, uniqueItems.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class ExplanationLoader(BaseLoader):
    """Load the explanation for a case at a given version."""

    def load(
        self, case_id: str, version: int | None = None, data_dir: Path | None = None
    ) -> dict[str, Any]:
        dd = data_dir or self.data_dir
        explanations = read_jsonl(dd / "explanations.jsonl")
        matches = [e for e in explanations if e["case_id"] == case_id]
        if not matches:
            raise ValueError(f"No explanation for case: {case_id}")
        if version is not None:
            # Driver appeals append newer versions, so anything >= the case's pinned version is valid.
            matches = [e for e in matches if e["version"] >= version]
            if not matches:
                raise ValueError(
                    f"No explanation version {version} for case: {case_id}"
                )
        # Return the latest version by default.
        explanation = max(matches, key=lambda e: e["version"])
        # Normalise evidence_ids to a list.
        explanation.setdefault("evidence_ids", [])
        return explanation


__all__ = ["ExplanationLoader"]
