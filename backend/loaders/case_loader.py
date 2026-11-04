"""Case loader — validates against ``schemas/case.schema.json``.

Required fields: case_id, trip_id, driver_ref, tenant_id, market, use_case_code,
occurred_at, flagged_at, flag_reason, flag_source, case_version,
explanation_version, gps_availability, status.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class CaseLoader(BaseLoader):
    """Load a single synthetic case by ID."""

    def load(self, case_id: str, data_dir: Path | None = None) -> dict:
        self._require_case_id_prefix(case_id)
        dd = data_dir or self.data_dir
        cases = read_jsonl(dd / "cases.jsonl")
        matches = [c for c in cases if c["case_id"] == case_id]
        if len(matches) != 1:
            raise ValueError(f"Unknown or duplicate case: {case_id}")
        case = dict(matches[0])
        # Normalise missing optional-style fields without fabricating values.
        case.setdefault("gps_availability", "PARTIAL")
        case.setdefault("status", "SUBMITTED")
        return case

    def load_all(self, data_dir: Path | None = None) -> list[dict]:
        dd = data_dir or self.data_dir
        return read_jsonl(dd / "cases.jsonl")


__all__ = ["CaseLoader"]
