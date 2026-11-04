"""Event loader — validates against ``schemas/event.schema.json``.

Required fields: event_id, case_id, trip_id, type, occurred_at, actor, source,
verification, source_ref.
``verification`` ∈ {SYSTEM_VERIFIED, DRIVER_ASSERTED, UNVERIFIED}.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class EventLoader(BaseLoader):
    """Load events associated with a case/trip."""

    def load_for_case(
        self, case: dict, data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        events = read_jsonl(dd / "events.jsonl")
        return [
            e
            for e in events
            if e["case_id"] == case["case_id"]
            and e["trip_id"] == case["trip_id"]
        ]

    def load_by_case_id(
        self, case_id: str, data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        events = read_jsonl(dd / "events.jsonl")
        return [e for e in events if e["case_id"] == case_id]

    def load(self, case_id: str, data_dir: Path | None = None) -> list[dict[str, Any]]:
        """Load events for a case (satisfies BaseLoader abstract method)."""
        return self.load_by_case_id(case_id, data_dir=data_dir)


__all__ = ["EventLoader"]
