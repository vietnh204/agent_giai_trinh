"""Case aggregation — combines case, trip, GPS, events, explanation, evidence.

This is the single entry point used by the API and the fact checker to build a
fully-normalised case object that matches ``schemas/case.schema.json`` plus
related nested objects.

Supports two backends:
  * JSON fixtures (default for backward compatibility)
  * SQLAlchemy database (``use_db=True``) — reads from ORM models
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import DATA_DIR


class CaseAssembler:
    """Assemble a complete case view from all sources.

    Args:
        data_dir: Path to JSON fixture directory (used when ``use_db=False``).
        use_db: If True, read from SQLAlchemy database models instead of JSON.
    """

    def __init__(self, data_dir: Path | None = None, use_db: bool = False) -> None:
        self.data_dir = Path(data_dir) if data_dir else DATA_DIR
        self.use_db = use_db
        if use_db:
            from backend.loaders.db_loaders import (
                DBCaseLoader,
                DBEvidenceLoader,
                DBEventLoader,
                DBExplanationLoader,
                DBPolicyLoader,
                DBTripLoader,
            )
            self.case_loader = DBCaseLoader()
            self.trip_loader = DBTripLoader()
            self.event_loader = DBEventLoader()
            self.explanation_loader = DBExplanationLoader()
            self.evidence_loader = DBEvidenceLoader(data_dir=self.data_dir)
            self.policy_loader = DBPolicyLoader()
        else:
            from backend.loaders.case_loader import CaseLoader
            from backend.loaders.evidence_loader import EvidenceLoader
            from backend.loaders.event_loader import EventLoader
            from backend.loaders.explanation_loader import ExplanationLoader
            from backend.loaders.policy_loader import PolicyLoader
            from backend.loaders.trip_loader import TripLoader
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
        if self.use_db:
            # GPS points from driver_gps_ping table
            from datetime import datetime

            from sqlalchemy import and_, or_

            from backend.db import session_scope
            from backend.db.models import DriverGpsPingORM
            # Ping của chuyến + ping của tài xế trong cửa sổ vi phạm không gắn chuyến (vd xe đứng yên, offline).
            cond = DriverGpsPingORM.trip_id == case["trip_id"]
            if case.get("violation_from") and case.get("violation_to"):
                cond = or_(cond, and_(
                    DriverGpsPingORM.trip_id.is_(None),
                    DriverGpsPingORM.driver_ref == case["driver_ref"],
                    DriverGpsPingORM.created_at >= datetime.fromisoformat(case["violation_from"]),
                    DriverGpsPingORM.created_at <= datetime.fromisoformat(case["violation_to"]),
                ))
            with session_scope() as session:
                gps_rows = session.query(DriverGpsPingORM).filter(cond).order_by(DriverGpsPingORM.created_at).all()
            case["gps_points"] = [
                {
                    "point_id": f"gps_{r.id}",
                    "trip_id": r.trip_id,
                    "driver_ref": r.driver_ref,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "received_at": r.received_at.isoformat() if r.received_at else None,
                    "lat": r.lat,
                    "lon": r.lon,
                    "accuracy_m": r.accuracy_m,
                    "speed": r.speed,
                    "heading": r.heading,
                    "provider": r.provider,
                    "satellite_count": r.satellite_count,
                    "is_background": r.is_background,
                    "is_mock_flag": r.is_mock_flag,
                    "gap_seconds": r.gap_seconds,
                    "device_id": r.device_id,
                }
                for r in gps_rows
            ]
        else:
            # GPS points from gps.csv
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
        if self.use_db:
            from backend.db import session_scope
            from backend.db.models import CaseORM
            with session_scope() as session:
                case_ids = [r.case_id for r in session.query(CaseORM).all()]
            return [self.load_case(cid) for cid in case_ids]
        from backend.loaders.common import read_jsonl

        cases = read_jsonl(self.data_dir / "cases.jsonl")
        return [self.load_case(c["case_id"]) for c in cases]


__all__ = ["CaseAssembler"]
