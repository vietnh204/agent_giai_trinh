"""Synthetic data importer — loads fixture JSONL files into SQLite.

Reads ``data/synthetic/`` (or ``data/synthetic_100/``) fixture files and
inserts them into the SQLAlchemy-managed SQLite database. Idempotent: re-running
will not duplicate existing rows.

This module sits *between* the OCR module and the RAG+Judge module: it loads
the raw case/event/evidence data that OCR consumes, and the ticket layer that
RAG+Judge reads from and writes assessments to.

Usage::

    from backend.db.data_importer import import_synthetic_data, import_ticket_from_appeal
    import_synthetic_data(data_dir="data/synthetic")
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.db import session_scope
from backend.db.models import (
    CaseORM,
    CaseTripORM,
    EvidenceORM,
    ExplanationORM,
    TicketORM,
)

logger = logging.getLogger(__name__)

# Ticket statuses per workflow.md §4.2
TICKET_STATUSES = {"PENDING", "UNRESOLVED", "HUMAN_REVIEW", "RESOLVED"}


def _parse_iso(value: str) -> datetime:
    """Parse an ISO-8601 datetime string, ensuring timezone awareness."""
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


def import_synthetic_data(data_dir: str = "data/synthetic") -> dict[str, int]:
    """Import all synthetic fixture JSONL files into SQLite.

    Args:
        data_dir: Path to the synthetic data directory (relative to project
            root or absolute). Defaults to ``data/synthetic``.

    Returns:
        A dict with import counts per entity type.
    """
    root = Path(__file__).resolve().parents[2]  # project root (backend/db/ -> backend/ -> root)
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        data_path = root / data_path

    counts: dict[str, int] = {
        "cases": 0,
        "events": 0,
        "explanations": 0,
        "evidence": 0,
        "tickets": 0,
    }

    with session_scope() as session:
        # ── 1. Cases ──
        cases = _read_jsonl(data_path / "cases.jsonl")
        existing_case_ids = {c.case_id for c in session.query(CaseORM).all()}
        for c in cases:
            if c["case_id"] in existing_case_ids:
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
                    status=c.get("status", "AWAITING_EXPLANATION"),
                    violation_type=c.get("violation_type"),
                    violation_from=_parse_iso(c.get("violation_from") or c["occurred_at"]),
                    violation_to=_parse_iso(c.get("violation_to") or c["flagged_at"]),
                    order_id=c.get("order_id"),
                    account_id=c.get("account_id"),
                )
            )
            session.add(CaseTripORM(case_id=c["case_id"], trip_id=c["trip_id"], order_id=c.get("order_id")))
            counts["cases"] += 1
        session.flush()

        # ── 2. Events (tracked count only; stored in JSONL, referenced by case_id) ──
        events = _read_jsonl(data_path / "events.jsonl")
        counts["events"] = len(events)

        # ── 3. Explanations ──
        explanations = _read_jsonl(data_path / "explanations.jsonl")
        existing_exp_ids = {
            (e.explanation_id, e.case_id)
            for e in session.query(ExplanationORM).all()
        }
        for e in explanations:
            key = (e["explanation_id"], e["case_id"])
            if key in existing_exp_ids:
                continue
            session.add(
                ExplanationORM(
                    explanation_id=e["explanation_id"],
                    case_id=e["case_id"],
                    version=e.get("version", 1),
                    submitted_at=_parse_iso(e["submitted_at"]),
                    text=e["text"],
                    evidence_ids_json=json.dumps(e.get("evidence_ids", [])),
                )
            )
            counts["explanations"] += 1

        # ── 4. Evidence ──
        evidence_manifest = _read_jsonl(data_path / "evidence" / "manifest.jsonl")
        existing_evidence_ids = {ev.evidence_id for ev in session.query(EvidenceORM).all()}
        for ev in evidence_manifest:
            if ev["evidence_id"] in existing_evidence_ids:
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
                        ev.get("uploaded_at", datetime.now(timezone.utc).isoformat())
                    ),
                )
            )
            counts["evidence"] += 1

        # ── 5. Tickets from explanations ──
        # Each submitted explanation becomes a PENDING ticket (workflow.md §3.2).
        existing_ticket_ids = {t.ticket_id for t in session.query(TicketORM).all()}
        driver_by_case = {c["case_id"]: c["driver_ref"] for c in cases}
        for e in explanations:
            ticket_id = f"TKT_{e['case_id']}_v{e.get('version', 1)}"
            if ticket_id in existing_ticket_ids:
                continue
            session.add(
                TicketORM(
                    ticket_id=ticket_id,
                    case_id=e["case_id"],
                    driver_ref=driver_by_case.get(e["case_id"], ""),
                    status="PENDING",
                    appeal_text=e.get("text", ""),
                    evidence_ids=json.dumps(e.get("evidence_ids", []), ensure_ascii=False),
                )
            )
            counts["tickets"] += 1

    logger.info("Synthetic data import complete: %s", counts)
    return counts


def import_ticket_from_appeal(
    case_id: str,
    driver_ref: str,
    appeal_text: str,
    evidence_ids: list[str] | None = None,
) -> str:
    """Create a new PENDING ticket from a driver appeal form submission.

    This is the entry point for user-added data from the frontend. The ticket
    is created in PENDING status; the AI agent later polls for UNRESOLVED
    tickets and the human specialist reviews them.

    Args:
        case_id: The case this ticket belongs to.
        driver_ref: The driver who submitted the appeal.
        appeal_text: The driver's explanation text (max 10000 chars).
        evidence_ids: Optional list of evidence IDs attached to the appeal.

    Returns:
        The newly created ticket_id.
    """
    import uuid

    ticket_id = f"TKT_{uuid.uuid4().hex[:12]}"
    with session_scope() as session:
        session.add(
            TicketORM(
                ticket_id=ticket_id,
                case_id=case_id,
                driver_ref=driver_ref,
                status="PENDING",
                appeal_text=appeal_text,
                evidence_ids=json.dumps(evidence_ids or [], ensure_ascii=False),
            )
        )
    logger.info("Created ticket %s for case %s (driver %s)", ticket_id, case_id, driver_ref)
    return ticket_id


__all__ = ["import_synthetic_data", "import_ticket_from_appeal", "TICKET_STATUSES"]
