"""Common loader utilities — no cross-loader dependencies to avoid circular imports."""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "synthetic"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file into a list of dicts, skipping blank lines."""
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


class BaseLoader(ABC):
    """Abstract base for fixture loaders."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir or DATA_DIR

    @abstractmethod
    def load(self, **kwargs: Any) -> Any:
        """Load and validate data for the given key(s)."""
        raise NotImplementedError

    def _load_jsonl(self, name: str) -> list[dict[str, Any]]:
        return read_jsonl(self.data_dir / name)

    def _find_one(self, items: list[dict[str, Any]], **filters: Any) -> dict[str, Any]:
        matches = [x for x in items if all(x.get(k) == v for k, v in filters.items())]
        if len(matches) == 0:
            raise ValueError(f"No record matches filters: {filters}")
        if len(matches) > 1:
            raise ValueError(f"Multiple records match filters: {filters}")
        return matches[0]

    @staticmethod
    def _require_case_id_prefix(case_id: str) -> None:
        if not case_id.startswith(("DEMO_C", "TEST_C")):  # TEST_C = reviewer-created test cases
            raise ValueError("Synthetic-only baseline: unknown case prefix")


__all__ = ["BaseLoader", "read_jsonl", "DATA_DIR"]
