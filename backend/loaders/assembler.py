"""Case aggregation — combines case, trip, GPS, events, explanation, evidence.

This is the single entry point used by the API and the fact checker to build a
fully-normalised case object that matches ``schemas/case.schema.json`` plus
related nested objects.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.case_loader import CaseLoader
from backend.loaders.evidence_loader import EvidenceLoader
from backend.loaders.event_loader import EventLoader
from backend.loaders.explanation_loader import ExplanationLoader
from backend.loaders.policy_loader import PolicyLoader
from backend.loaders.trip_loader import TripLoader
from backend.loaders.common import read_jsonl, DATA_DIR


class CaseAssembler:
    """Assemble a complete case view from all fixture sources."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else DATA_DIR
        self.case_loader = CaseLoader(data_dir=self.data_dir)
        self.trip_loader = TripLoader(data_dir=self.data_dir)
        self.event_loader = EventLoader(data_dir=self.data_dir)
        self.explanation_loader = ExplanationLoader(data_dir=self.data_dir)
        self.evidence_loader = EvidenceLoader(data_dir=self.data_dir)
        self.policy_loader = PolicyLoader(data_dir=self.data_dir)

    def load_case(self, case_id: str) -> dict[str, Any]:
        case = self.case_loader.load(case_id, data_dir=self.data_dir)
        case["trip"] = self.trip_loader.load_for_case(case, data_dir=self.data_dir)
        case["events"] = self.event_loader.load_for_case(case, data_dir=self.data_dir)
        case["explanation"] = self.explanation_loader.load(
            case_id, case.get("explanation_version"), data_dir=self.data_dir
        )
        # GPS points from gps.csv
        gps_rows = read_jsonl(self.data_dir / "gps.csv") if False else []
        # gps.csv is CSV, not JSONL — parse manually:
        import csv

        with (self.data_dir / "gps.csv").open(encoding="utf-8", newline="") as stream:
            case["gps_points"] = [
                row for row in csv.DictReader(stream) if row["trip_id"] == case["trip_id"]
            ]
        # Evidence referenced by the explanation (cross-case rejected automatically).
        evidence_ids = case["explanation"].get("evidence_ids", [])
        case["evidence"] = []
        for evidence_id in evidence_ids:
            item = self.evidence_loader.validate_case_ownership(
                evidence_id, case_id, data_dir=self.data_dir
            )
            case["evidence"].append(item)
        # Applicable policies.
        case["policies"] = self.policy_loader.load_applicable(
            case, query=case["explanation"]["text"], data_dir=self.data_dir
        )
        return case

    def load_all(self) -> list[dict[str, Any]]:
        cases = read_jsonl(self.data_dir / "cases.jsonl")
        return [self.load_case(c["case_id"]) for c in cases]


__all__ = ["CaseAssembler"]
