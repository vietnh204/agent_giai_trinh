"""Trip loader — validates against ``schemas/trip.schema.json``.

Required fields: trip_id, driver_ref, started_at, ended_at,
planned_dropoff, recorded_dropoff, status, source_ref.
``planned_dropoff``/``recorded_dropoff`` are {lat, lon} objects (nullable).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class TripLoader(BaseLoader):
    """Load trip data for a given trip ID."""

    def load(self, trip_id: str, data_dir: Path | None = None) -> dict:
        dd = data_dir or self.data_dir
        trips = read_jsonl(dd / "trips.jsonl")
        matches = [t for t in trips if t["trip_id"] == trip_id]
        if len(matches) != 1:
            raise ValueError(f"Unknown or duplicate trip: {trip_id}")
        trip = dict(matches[0])
        # Preserve null drop-offs — never fabricate coordinates.
        trip.setdefault("planned_dropoff", None)
        trip.setdefault("recorded_dropoff", None)
        return trip

    def load_for_case(self, case: dict, data_dir: Path | None = None) -> dict:
        return self.load(case["trip_id"], data_dir=data_dir)


__all__ = ["TripLoader"]
