"""Database-backed loaders — read case data from SQLAlchemy ORM models
instead of JSON fixture files.

These mirror the interface of the JSON loaders in ``backend/loaders/`` so
``CaseAssembler`` can switch between DB and JSON backends without changing
its aggregation logic.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import or_

from backend.db import session_scope
from backend.db.models import (
    CaseORM,
    EvidenceORM,
    ExplanationORM,
    PolicyConfigORM,
    TripsORM,
    TripEventORM,
    UserORM,
)
from backend.loaders.policy_loader import select_versions
from schemas.tables import TripsRow, TripEventRow


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.isoformat()


class DBCaseLoader:
    """Load a single case from the ``cases`` table."""

    def load(self, case_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        with session_scope() as session:
            row = session.query(CaseORM).filter_by(case_id=case_id).first()
        if row is None:
            raise ValueError(f"Unknown case: {case_id}")
        return {
            "case_id": row.case_id,
            "trip_id": row.trip_id,
            "driver_ref": row.driver_ref,
            "tenant_id": row.tenant_id,
            "market": row.market,
            "use_case_code": row.use_case_code,
            "occurred_at": _iso(row.occurred_at),
            "flagged_at": _iso(row.flagged_at),
            "flag_reason": row.flag_reason,
            "flag_source": row.flag_source,
            "case_version": row.case_version,
            "explanation_version": row.explanation_version,
            "gps_availability": row.gps_availability,
            "status": row.status,
            "violation_type": row.violation_type,
            "violation_from": _iso(row.violation_from),
            "violation_to": _iso(row.violation_to),
            "order_id": row.order_id,
        }

    def load_all(self, data_dir: Path | None = None) -> list[dict[str, Any]]:
        with session_scope() as session:
            rows = session.query(CaseORM).all()
        return [self.load(r.case_id) for r in rows]


class DBTripLoader:
    """Load trip data from the ``trips`` table."""

    def load(self, trip_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        with session_scope() as session:
            row = session.query(TripsORM).filter_by(trip_id=trip_id).first()
        if row is None:
            raise ValueError(f"Unknown trip: {trip_id}")
        return {
            "trip_id": row.trip_id,
            "driver_ref": row.driver_ref,
            "started_at": _iso(row.started_at),
            "ended_at": _iso(row.ended_at),
            "planned_dropoff": (
                {"lat": row.planned_dropoff_lat, "lon": row.planned_dropoff_lon}
                if row.planned_dropoff_lat is not None or row.planned_dropoff_lon is not None
                else None
            ),
            "recorded_dropoff": (
                {"lat": row.recorded_dropoff_lat, "lon": row.recorded_dropoff_lon}
                if row.recorded_dropoff_lat is not None or row.recorded_dropoff_lon is not None
                else None
            ),
            "status": row.status,
            "source_ref": row.source_ref,
            "customer_ref": row.customer_ref,
            "service_type": row.service_type,
            "pickup": (
                {"lat": row.pickup_lat, "lon": row.pickup_lon}
                if row.pickup_lat is not None or row.pickup_lon is not None
                else None
            ),
            "rating": row.rating,
        }

    def load_for_case(self, case: dict[str, Any], data_dir: Path | None = None) -> dict[str, Any]:
        if not case.get("trip_id"):
            return {}
        return self.load(case["trip_id"], data_dir=data_dir)


class DBEventLoader:
    """Load events from the ``trip_event`` table."""

    def load_for_case(
        self, case: dict[str, Any], data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        if not case.get("trip_id"):
            return []
        with session_scope() as session:
            rows = (
                session.query(TripEventORM)
                .filter(TripEventORM.trip_id == case["trip_id"])
                .all()
            )
        return [self._row_to_dict(r) for r in rows]

    def load_by_case_id(
        self, case_id: str, data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        with session_scope() as session:
            case_row = session.query(CaseORM).filter_by(case_id=case_id).first()
            if not case_row or not case_row.trip_id:
                return []
            rows = session.query(TripEventORM).filter_by(trip_id=case_row.trip_id).all()
        return [self._row_to_dict(r) for r in rows]

    def load(self, case_id: str, data_dir: Path | None = None) -> list[dict[str, Any]]:
        return self.load_by_case_id(case_id, data_dir=data_dir)

    @staticmethod
    def _row_to_dict(row: TripEventORM) -> dict[str, Any]:
        return {
            "event_id": row.event_id,
            "trip_id": row.trip_id,
            "driver_ref": row.driver_ref,
            "type": row.event_type,   # matches JSON event_loader "type" key
            "occurred_at": _iso(row.event_created_at),   # matches JSON event_loader "occurred_at" key (UI sorts on it)
            "event_created_at": _iso(row.event_created_at),
            "event_received_at": _iso(row.event_received_at),
            "event_synced_at": _iso(row.event_synced_at),
            "actor": row.actor,
            "customer_ref": row.customer_ref,
            "verification": row.verification,
            "source": row.source,
            "source_ref": row.source_ref,
            "lat": row.lat,
            "lon": row.lon,
            "cancel_by": row.cancel_by,
            "cancel_reason_code": row.cancel_reason_code,
            "pickup_lat": row.pickup_lat,
            "pickup_lon": row.pickup_lon,
            "pickup_address": row.pickup_address,
            "dropoff_lat": row.dropoff_lat,
            "dropoff_lon": row.dropoff_lon,
            "dropoff_address": row.dropoff_address,
            "service_type": row.service_type,
            "wait_started_at": _iso(row.wait_started_at),
            "wait_duration_sec": row.wait_duration_sec,
        }


class DBExplanationLoader:
    """Load the explanation for a case from the ``explanations`` table."""

    def load(
        self, case_id: str, version: int | None = None, data_dir: Path | None = None
    ) -> dict[str, Any]:
        with session_scope() as session:
            query = session.query(ExplanationORM).filter_by(case_id=case_id)
            if version is not None:
                query = query.filter(ExplanationORM.version >= version)
            rows = query.order_by(ExplanationORM.version.desc()).all()
        if not rows:
            raise ValueError(f"No explanation for case: {case_id}")
        row = rows[0]  # latest version by default
        return {
            "explanation_id": row.explanation_id,
            "case_id": row.case_id,
            "version": row.version,
            "submitted_at": _iso(row.submitted_at),
            "text": row.text,
            "reason_code": row.reason_code,  # lý do chuẩn tài xế chọn (vd ROUTE_DEVIATION.1); judge quét theo bảng của lý do này
            "evidence_ids": row.evidence_ids,
        }


class DBEvidenceLoader:
    """Load evidence from the ``evidence`` table, resolving file paths from disk."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = data_dir
        self.evidence_dir = (data_dir or Path("data/test")) / "evidence"

    def get_evidence(
        self, evidence_id: str, data_dir: Path | None = None
    ) -> dict[str, Any]:
        dd = data_dir or self.data_dir
        evidence_dir = Path(dd) / "evidence"
        with session_scope() as session:
            row = session.query(EvidenceORM).filter_by(evidence_id=evidence_id).first()
        if row is None:
            raise ValueError(f"Unknown evidence: {evidence_id}")
        file_path = (evidence_dir / row.storage_ref).resolve()
        return {
            "evidence_id": row.evidence_id,
            "case_id": row.case_id,
            "uploader_role": row.uploader_role,
            "mime_type": row.mime_type,
            "size_bytes": row.size_bytes,
            "sha256": row.sha256,
            "storage_ref": row.storage_ref,
            "uploaded_at": _iso(row.uploaded_at),
            "claimed_captured_at": _iso(row.claimed_captured_at),
            "file_path": file_path,
            "exists": file_path.is_file(),
        }

    def load(self, evidence_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        return self.get_evidence(evidence_id, data_dir=data_dir)

    def get_evidence_for_case(
        self, case_id: str, data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        evidence_dir = Path(dd) / "evidence"
        with session_scope() as session:
            rows = session.query(EvidenceORM).filter_by(case_id=case_id).all()
        result = []
        for row in rows:
            entry = {
                "evidence_id": row.evidence_id,
                "case_id": row.case_id,
                "uploader_role": row.uploader_role,
                "mime_type": row.mime_type,
                "size_bytes": row.size_bytes,
                "sha256": row.sha256,
                "storage_ref": row.storage_ref,
                "uploaded_at": _iso(row.uploaded_at),
                "claimed_captured_at": _iso(row.claimed_captured_at),
                "file_path": (evidence_dir / row.storage_ref).resolve(),
            }
            entry["exists"] = entry["file_path"].is_file()
            result.append(entry)
        return result

    def validate_case_ownership(
        self, evidence_id: str, case_id: str, data_dir: Path | None = None
    ) -> dict[str, Any]:
        item = self.get_evidence(evidence_id, data_dir=data_dir)
        if item["case_id"] != case_id:
            raise ValueError(
                f"Cross-case evidence rejected: {evidence_id} belongs to "
                f"{item['case_id']}, not {case_id}"
            )
        return item


class DBPolicyLoader:
    """Load policies from the ``policy_config`` table."""

    def load_applicable(
        self,
        case: dict[str, Any],
        query: str = "",
        data_dir: Path | None = None,
        as_of: datetime | None = None,
        policy_version: str | None = None,
    ) -> list[dict[str, Any]]:
        at_str = case.get("occurred_at")
        if not at_str and as_of is None:
            return []
        if as_of:
            at = as_of
        else:
            at = datetime.fromisoformat(at_str)
            if at.tzinfo is not None:
                at = at.replace(tzinfo=None)
        with session_scope() as session:
            rows = (
                session.query(PolicyConfigORM)
                .filter(
                    PolicyConfigORM.status == "APPROVED",
                    PolicyConfigORM.tenant_id == case.get("tenant_id"),
                    PolicyConfigORM.market == case.get("market"),
                    PolicyConfigORM.effective_from <= at,
                )
                .all()
            )
        candidates = []
        for row in rows:
            end = row.effective_to
            if end is not None:
                if end.tzinfo is not None:
                    end = end.replace(tzinfo=None)
                if at >= end:
                    continue
            if case.get("use_case_code") not in (row.use_case_codes or []):
                continue
            candidates.append(
                {
                    "policy_id": row.policy_id,
                    "version": row.version,
                    "title": row.title,
                    "status": row.status,
                    "tenant_id": row.tenant_id,
                    "market": row.market,
                    "effective_from": _iso(row.effective_from),
                    "effective_to": _iso(row.effective_to),
                    "clause_id": row.clause_id,
                    "section": row.section,
                    "text": row.text,
                    "source_ref": row.source_ref,
                    "document_ref": row.document_ref,
                    "approved_by_ref": row.approved_by_ref,
                    "stance": row.stance or "NEUTRAL",
                    "use_case_codes": row.use_case_codes or [],
                    "rule_summary": row.rule_summary,
                    "contract_type": row.contract_type,
                    "fee_rules_json": row.fee_rules_json,
                    "promo_rules_json": row.promo_rules_json,
                    "rule_params_json": row.rule_params_json,
                }
            )
        candidates = select_versions(candidates, lambda p: p, policy_version)

        # Deliberately simple keyword ranking (not vector retrieval).
        words = set(query.casefold().split())
        candidates.sort(
            key=lambda p: (
                -len(words.intersection(p.get("text", "").casefold().split())),
                p.get("clause_id", ""),
            )
        )
        return candidates[:5]

    def load_all(self, data_dir: Path | None = None) -> list[dict[str, Any]]:
        with session_scope() as session:
            rows = session.query(PolicyConfigORM).all()
        return [self._row_to_dict(r) for r in rows]

    def load(self, policy_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        for p in self.load_all(data_dir):
            if p["policy_id"] == policy_id:
                return p
        raise ValueError(f"Unknown policy: {policy_id}")

    @staticmethod
    def _row_to_dict(row: PolicyConfigORM) -> dict[str, Any]:
        return {
            "policy_id": row.policy_id,
            "version": row.version,
            "title": row.title,
            "status": row.status,
            "tenant_id": row.tenant_id,
            "market": row.market,
            "use_case_codes": row.use_case_codes or [],
            "effective_from": _iso(row.effective_from),
            "effective_to": _iso(row.effective_to),
            "rule_summary": row.rule_summary,
            "contract_type": row.contract_type,
            "clause_id": row.clause_id,
            "section": row.section,
            "text": row.text,
            "source_ref": row.source_ref,
            "document_ref": row.document_ref,
            "approved_by_ref": row.approved_by_ref,
            "stance": row.stance or "NEUTRAL",
        }


__all__ = [
    "DBCaseLoader",
    "DBTripLoader",
    "DBEventLoader",
    "DBExplanationLoader",
    "DBEvidenceLoader",
    "DBPolicyLoader",
]
