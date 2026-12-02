"""Import JSON fixture folder into the SQLAlchemy-managed SQLite database.

Reads ``data/synthetic_100/`` (or any folder with the same structure) and inserts all
entities into the database so the backend API can run entirely through the DB.

Usage::

    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/load_test_data.py [data_dir]

Arguments:
    data_dir: Path to the fixture folder (default: data/synthetic_100).

Idempotent: re-running will not duplicate existing rows.
"""
from __future__ import annotations

import csv
import json
import logging
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure project root is on sys.path when run as a script
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.db import session_scope, init_db  # noqa: E402
from backend.db.models import (  # noqa: E402
    CaseORM,
    DepotORM,
    DriverGpsPingORM,
    EvidenceORM,
    ExplanationORM,
    PolicyConfigORM,
    TripEventORM,
    TripsORM,
    UserORM,
)

logger = logging.getLogger(__name__)


def _parse_iso(value: str | None) -> datetime | None:
    """Parse an ISO-8601 datetime string, ensuring timezone awareness."""
    if not value:
        return None
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file, returning a list of dicts (empty list if missing)."""
    if not path.exists():
        logger.warning("Fixture file not found, skipping: %s", path)
        return []
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def _read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV file, returning a list of dicts (empty list if missing)."""
    if not path.exists():
        logger.warning("Fixture file not found, skipping: %s", path)
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_data(data_dir: str = "data/synthetic_100") -> dict[str, int]:
    """Import all fixture files from ``data_dir`` into the database.

    Args:
        data_dir: Path to the fixture folder (relative to project root or
            absolute). Defaults to ``data/test``.

    Returns:
        A dict with import counts per entity type.
    """
    root = Path(__file__).resolve().parents[1]  # project root
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        data_path = root / data_path

    counts: dict[str, int] = {
        "users": 0,
        "cases": 0,
        "trips": 0,
        "events": 0,
        "explanations": 0,
        "evidence": 0,
        "gps_pings": 0,
        "policies": 0,
        "depots": 0,
    }

    # Ensure tables exist
    init_db()

    with session_scope() as session:
        # ── 1. Users ──
        users = _read_jsonl(data_path / "users.jsonl")
        existing_users = {u.user_ref for u in session.query(UserORM).all()}
        for u in users:
            # users.jsonl không có hash: tài khoản đó do api._seed_users tạo từ DEMO_USER_PASSWORD khi khởi động.
            if u["user_ref"] in existing_users or "password_hash" not in u:
                continue
            session.add(
                UserORM(
                    user_ref=u["user_ref"],
                    role=u["role"],
                    display_name=u["display_name"],
                    password_hash=u["password_hash"],
                )
            )
            counts["users"] += 1
        session.flush()

        # ── 2. Cases ──
        cases = _read_jsonl(data_path / "cases.jsonl")
        existing_cases = {c.case_id for c in session.query(CaseORM).all()}
        for c in cases:
            if c["case_id"] in existing_cases:
                continue
            session.add(
                CaseORM(
                    case_id=c["case_id"],
                    trip_id=c["trip_id"],
                    driver_ref=c["driver_ref"],
                    tenant_id=c["tenant_id"],
                    market=c["market"],
                    use_case_code=c["use_case_code"],
                    occurred_at=_parse_iso(c["occurred_at"]),
                    flagged_at=_parse_iso(c["flagged_at"]),
                    flag_reason=c["flag_reason"],
                    flag_source=c["flag_source"],
                    case_version=c.get("case_version", 1),
                    explanation_version=c.get("explanation_version", 1),
                    gps_availability=c["gps_availability"],
                    status=c["status"],
                    violation_type=c.get("violation_type"),
                    violation_from=_parse_iso(c.get("violation_from") or c["occurred_at"]),
                    violation_to=_parse_iso(c.get("violation_to") or c["flagged_at"]),
                    order_id=c.get("order_id"),
                    account_id=c.get("account_id"),
                )
            )
            counts["cases"] += 1
        session.flush()

        # Build case_id -> driver_ref lookup for events/GPS that may lack driver_ref
        case_driver_map = {c["case_id"]: c.get("driver_ref", "") for c in cases}

        # ── 3. Trips ──
        trips = _read_jsonl(data_path / "trips.jsonl")
        existing_trips = {t.trip_id for t in session.query(TripsORM).all()}
        for t in trips:
            if t["trip_id"] in existing_trips:
                continue
            pd = t.get("planned_dropoff") or {}
            rd = t.get("recorded_dropoff") or {}
            session.add(
                TripsORM(
                    trip_id=t["trip_id"],
                    driver_ref=t["driver_ref"],
                    started_at=_parse_iso(t["started_at"]),
                    ended_at=_parse_iso(t.get("ended_at")),
                    planned_dropoff_lat=pd.get("lat"),
                    planned_dropoff_lon=pd.get("lon"),
                    recorded_dropoff_lat=rd.get("lat"),
                    recorded_dropoff_lon=rd.get("lon"),
                    status=t["status"],
                    source_ref=t["source_ref"],
                )
            )
            counts["trips"] += 1
        session.flush()

        # Build trip_id -> driver_ref lookup for GPS pings that lack driver_ref
        trip_driver_map = {t["trip_id"]: t.get("driver_ref", "") for t in trips}

        # ── 4. Events (trip_event) ──
        events = _read_jsonl(data_path / "events.jsonl")
        existing_events = {e.event_id: e for e in session.query(TripEventORM).all()}
        for e in events:
            if e["event_id"] in existing_events:
                # Event đã có trong DB từ lần nạp trước: chỉ bổ sung case_id còn thiếu, không ghi đè dữ liệu khác.
                row = existing_events[e["event_id"]]
                if row.case_id is None and e.get("case_id"):
                    row.case_id = e["case_id"]
                continue
            session.add(
                TripEventORM(
                    event_id=e["event_id"],
                    case_id=e.get("case_id"),
                    driver_ref=case_driver_map.get(e.get("case_id", ""), ""),
                    trip_id=e.get("trip_id"),
                    customer_ref=e.get("customer_ref"),
                    source=e.get("source"),
                    source_ref=e.get("source_ref"),
                    event_type=e.get("type") or e.get("event_type"),
                    actor=e["actor"] if e["actor"] in ("DRIVER", "CUSTOMER", "SYSTEM") else "SYSTEM",  # CHECK của bảng; dispatch = hệ thống
                    # CHECK của bảng chỉ có 2 mức; UNVERIFIED xếp mức yếu, không bao giờ thành SYSTEM_VERIFIED.
                    verification="SYSTEM_VERIFIED" if e.get("verification") == "SYSTEM_VERIFIED" else "DRIVER_ASSERTED",
                    event_created_at=_parse_iso(e.get("occurred_at") or e.get("event_created_at")),
                    event_received_at=_parse_iso(e.get("event_received_at")),
                    event_synced_at=_parse_iso(e.get("event_synced_at")),
                    lat=e.get("lat"),
                    lon=e.get("lon"),
                    cancel_by=e.get("cancel_by"),
                    cancel_reason_code=e.get("cancel_reason_code"),
                    pickup_lat=e.get("pickup_lat"),
                    pickup_lon=e.get("pickup_lon"),
                    pickup_address=e.get("pickup_address"),
                    dropoff_lat=e.get("dropoff_lat"),
                    dropoff_lon=e.get("dropoff_lon"),
                    dropoff_address=e.get("dropoff_address"),
                    service_type=e.get("service_type"),
                    wait_started_at=_parse_iso(e.get("wait_started_at")),
                    wait_duration_sec=e.get("wait_duration_sec"),
                    rating=e.get("rating"),
                )
            )
            counts["events"] += 1
        session.flush()

        # ── 5. Explanations ──
        explanations = _read_jsonl(data_path / "explanations.jsonl")
        existing_exps = {
            (e.explanation_id, e.case_id)
            for e in session.query(ExplanationORM).all()
        }
        for e in explanations:
            key = (e["explanation_id"], e["case_id"])
            if key in existing_exps:
                continue
            session.add(
                ExplanationORM(
                    explanation_id=e["explanation_id"],
                    case_id=e["case_id"],
                    version=e.get("version", 1),
                    submitted_at=_parse_iso(e["submitted_at"]),
                    text=e["text"],
                    evidence_ids_json=json.dumps(e.get("evidence_ids", []), ensure_ascii=False),
                )
            )
            counts["explanations"] += 1
        session.flush()

        # ── 6. Evidence ──
        evidence_manifest = _read_jsonl(data_path / "evidence" / "manifest.jsonl")
        existing_evidence = {ev.evidence_id for ev in session.query(EvidenceORM).all()}
        for ev in evidence_manifest:
            if ev["evidence_id"] in existing_evidence:
                continue
            session.add(
                EvidenceORM(
                    evidence_id=ev["evidence_id"],
                    case_id=ev["case_id"],
                    uploader_role=ev.get("uploader_role", "DRIVER"),
                    mime_type=ev.get("mime_type", "application/octet-stream"),
                    size_bytes=ev.get("size_bytes", 0),
                    sha256=ev.get("sha256", ""),
                    storage_ref=ev.get("storage_ref", ev["evidence_id"]),
                    uploaded_at=_parse_iso(
                        ev.get("uploaded_at")
                        or datetime.now(timezone.utc).isoformat()
                    ),
                    claimed_captured_at=_parse_iso(ev.get("claimed_captured_at")),
                )
            )
            counts["evidence"] += 1
        session.flush()

        # ── 7. GPS pings ──
        gps_rows = _read_csv(data_path / "gps.csv")
        # Chuyến đã có ping trong DB thì không nạp lại từ CSV: script seed dời giờ ping trong DB nên khóa
        # (driver, created_at, lat, lon) không còn khớp CSV và mỗi lần khởi động ping gốc lại bị nạp trùng.
        trips_with_gps = {t for (t,) in session.query(DriverGpsPingORM.trip_id).distinct() if t}
        for g in gps_rows:
            # Use point_id as a lightweight dedup key if present
            point_id = g.get("point_id")
            trip_id = g.get("trip_id") or None
            if trip_id in trips_with_gps:
                continue
            driver_ref = trip_driver_map.get(trip_id, "") if trip_id else ""
            created_at = _parse_iso(g.get("recorded_at") or g.get("created_at"))
            if point_id:
                # Check if already exists by driver_ref + created_at + lat + lon
                existing = (
                    session.query(DriverGpsPingORM)
                    .filter_by(
                        driver_ref=driver_ref,
                        created_at=created_at,
                        lat=float(g["lat"]),
                        lon=float(g["lon"]),
                    )
                    .first()
                )
                if existing:
                    continue
            session.add(
                DriverGpsPingORM(
                    driver_ref=driver_ref,
                    trip_id=trip_id,
                    created_at=created_at,
                    received_at=_parse_iso(g.get("received_at") or None),
                    lat=float(g["lat"]),
                    lon=float(g["lon"]),
                    accuracy_m=float(g["accuracy_m"]) if g.get("accuracy_m") else None,
                    speed=float(g["speed"]) if g.get("speed") else None,
                    heading=float(g["heading"]) if g.get("heading") else None,
                    provider=g.get("provider") or None,
                    satellite_count=int(g["satellite_count"]) if g.get("satellite_count") else None,
                    is_background=int(g["is_background"]) if g.get("is_background") else None,
                    is_mock_flag=int(g["is_mock_flag"]) if g.get("is_mock_flag") else None,
                    gap_seconds=float(g["gap_seconds"]) if g.get("gap_seconds") else None,
                    device_id=g.get("device_id") or None,
                )
            )
            counts["gps_pings"] += 1
        session.flush()

        # ── 8. Policies ──
        policies = _read_jsonl(data_path / "policies" / "metadata.jsonl")
        existing_policies = {
            (p.policy_id, p.version, p.clause_id)
            for p in session.query(PolicyConfigORM).all()
        }
        for p in policies:
            key = (p["policy_id"], p["version"], p["clause_id"])
            if key in existing_policies:
                continue
            import json as _json

            use_case_codes = p.get("use_case_codes") or (
                [p["use_case_code"]] if p.get("use_case_code") else []
            )
            session.add(
                PolicyConfigORM(
                    policy_id=p["policy_id"],
                    status=p.get("status", "APPROVED"),
                    title=p.get("title", ""),
                    version=p["version"],
                    tenant_id=p["tenant_id"],
                    market=p["market"],
                    use_case_code=p.get("use_case_code"),
                    clause_id=p.get("clause_id", ""),
                    section=p.get("section", ""),
                    text=p.get("text", ""),
                    stance=p.get("stance") or "NEUTRAL",
                    document_ref=p.get("document_ref"),
                    approved_by_ref=p.get("approved_by_ref"),
                    source_ref=p.get("source_ref", f"policy:{p['policy_id']}:{p.get('version','1.0')}:{p.get('clause_id','')}"),
                    synthetic=1 if p.get("synthetic") else 0,
                    effective_from=_parse_iso(p["effective_from"]),
                    effective_to=_parse_iso(p.get("effective_to")),
                    rule_summary=p.get("rule_summary"),
                    contract_type=p.get("contract_type"),
                    allow_multi_app=p.get("allow_multi_app"),
                    wait_time_threshold_sec=p.get("wait_time_threshold_sec"),
                    fee_rules_json=p.get("fee_rules_json"),
                    promo_rules_json=p.get("promo_rules_json"),
                    use_case_codes_json=_json.dumps(use_case_codes, ensure_ascii=False),
                )
            )
            counts["policies"] += 1
        session.flush()

        # ── 9. Depots (depot.jsonl) ──
        existing_depots = {d.depot_id for d in session.query(DepotORM).all()}
        for d in _read_jsonl(data_path / "depot.jsonl"):
            if d["depot_id"] in existing_depots:
                continue
            session.add(
                DepotORM(
                    depot_id=d["depot_id"], depot_type=d.get("depot_type"), city=d.get("city"),
                    city_name=d.get("city_name"), name=d["name"], lat=d["lat"], lon=d["lon"],
                    operational_status=d.get("operational_status"),
                    gps_recorded_at=_parse_iso(d.get("gps_recorded_at")), source_ref=d.get("source_ref"),
                )
            )
            counts["depots"] += 1
        session.flush()

    logger.info("Data import complete: %s", counts)
    return counts


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    data_dir = sys.argv[1] if len(sys.argv) > 1 else "data/synthetic_100"
    counts = load_data(data_dir)
    print(f"Import complete: {counts}")


if __name__ == "__main__":
    main()
