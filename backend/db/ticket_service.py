"""Ticket service layer — sits between OCR and RAG+Judge modules.

This module owns the ticket lifecycle described in ``docs/workflow.md``:

    PENDING → UNRESOLVED → HUMAN_REVIEW → RESOLVED

Flow:
  1. Driver submits appeal form → :func:`create_ticket` (status: PENDING)
  2. AI agent polls for unresolved tickets → :func:`list_pending_tickets`,
     :func:`claim_ticket` (status: UNRESOLVED)
  3. AI agent compares ticket with policy and saves a *suggestion* →
     :func:`save_agent_suggestion` (advisory only, never a final decision)
  4. Human specialist reviews the suggestion and the case →
     :func:`record_review_decision` (decision: FRAUD / NOT_FRAUD)
  5. Ticket is marked RESOLVED → :func:`resolve_ticket`

All functions are transactional and safe to call from FastAPI endpoints or
background polling workers.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.db import session_scope
from backend.db.models import (
    AgentSuggestionORM,
    CaseORM,
    TicketORM,
    TicketReviewORM,
)
from backend.db.data_importer import TICKET_STATUSES

logger = logging.getLogger(__name__)

# Valid agent-suggested flags (advisory only — specialist makes the final call)
SUGGESTED_FLAGS = {"FRAUD", "NOT_FRAUD", "INSUFFICIENT_EVIDENCE"}

# Valid specialist review decisions
REVIEW_DECISIONS = {"FRAUD", "NOT_FRAUD"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Ticket CRUD ──────────────────────────────────────────────────────────


def create_ticket(
    case_id: str,
    driver_ref: str,
    appeal_text: str,
    evidence_ids: list[str] | None = None,
    ticket_id: str | None = None,
) -> str:
    """Create a new ticket in PENDING status from a driver appeal.

    This is called by the frontend appeal form endpoint. The ticket starts as
    PENDING and is later picked up by the AI agent polling loop.

    Returns the new ticket_id.
    """
    ticket_id = ticket_id or f"TKT_{uuid.uuid4().hex[:12]}"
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
    logger.info("Ticket created: %s (case=%s, driver=%s)", ticket_id, case_id, driver_ref)
    return ticket_id


def get_ticket(ticket_id: str) -> dict[str, Any] | None:
    """Return a ticket as a plain dict, or None if not found."""
    with session_scope() as session:
        ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        if ticket is None:
            return None
        return _ticket_to_dict(ticket)


def get_ticket_by_case(case_id: str) -> dict[str, Any] | None:
    """Return the most recent ticket for a case, or None."""
    with session_scope() as session:
        ticket = (
            session.query(TicketORM)
            .filter_by(case_id=case_id)
            .order_by(TicketORM.id.desc())
            .first()
        )
        if ticket is None:
            return None
        return _ticket_to_dict(ticket)


def list_pending_tickets(limit: int = 50) -> list[dict[str, Any]]:
    """Return tickets in PENDING or UNRESOLVED status (for AI agent polling).

    The AI agent reads these periodically, compares content with policy, and
    pushes a suggestion — it never makes the final fraud/not-fraud decision.
    """
    with session_scope() as session:
        tickets = (
            session.query(TicketORM)
            .filter(TicketORM.status.in_(("PENDING", "UNRESOLVED")))
            .order_by(TicketORM.created_at.asc())
            .limit(limit)
            .all()
        )
        return [_ticket_to_dict(t) for t in tickets]


def claim_ticket(ticket_id: str) -> bool:
    """Mark a ticket as UNRESOLVED (AI agent has picked it up).

    Returns True if the ticket was transitioned, False if it was not in a
    claimable state (e.g. already HUMAN_REVIEW or RESOLVED).
    """
    with session_scope() as session:
        ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        if ticket is None:
            return False
        if ticket.status not in ("PENDING", "UNRESOLVED"):
            return False
        ticket.status = "UNRESOLVED"
        session.flush()
        logger.info("Ticket claimed by AI agent: %s", ticket_id)
        return True


def update_ticket_status(ticket_id: str, status: str) -> bool:
    """Arbitrary status transition guard.

    Allowed transitions per workflow.md §4.2:
        PENDING → UNRESOLVED → HUMAN_REVIEW → RESOLVED
        HUMAN_REVIEW → PENDING (specialist requests more info)
    """
    if status not in TICKET_STATUSES:
        raise ValueError(f"Invalid ticket status: {status}")

    valid_transitions = {
        "PENDING": {"UNRESOLVED"},
        "UNRESOLVED": {"HUMAN_REVIEW"},
        "HUMAN_REVIEW": {"RESOLVED", "PENDING"},
        "RESOLVED": set(),  # terminal state
    }

    with session_scope() as session:
        ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        if ticket is None:
            return False
        if status == ticket.status:
            return True
        allowed = valid_transitions.get(ticket.status, set())
        if status not in allowed:
            raise ValueError(
                f"Invalid ticket status transition: {ticket.status} → {status}"
            )
        ticket.status = status
        if status == "RESOLVED":
            ticket.resolved_at = _now()
        session.flush()
        logger.info("Ticket %s status: %s → %s", ticket_id, ticket.status, status)
        return True


# ── Agent suggestion (advisory only) ─────────────────────────────────────


def save_agent_suggestion(
    ticket_id: str,
    suggested_flag: str,
    policy_refs: list[dict[str, str]],
    source_refs: list[str],
    confidence: float | None = None,
) -> str:
    """Save an AI agent suggestion for a ticket.

    Per workflow.md §4.3, the agent only *suggestes* — it never decides.
    ``suggested_flag`` ∈ {FRAUD, NOT_FRAUD, INSUFFICIENT_EVIDENCE}.

    Returns the suggestion_id.
    """
    if suggested_flag not in SUGGESTED_FLAGS:
        raise ValueError(f"Invalid suggested_flag: {suggested_flag}")

    suggestion_id = f"SUG_{uuid.uuid4().hex[:12]}"
    with session_scope() as session:
        ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        if ticket is None:
            raise ValueError(f"Ticket {ticket_id} not found")
        session.add(
            AgentSuggestionORM(
                suggestion_id=suggestion_id,
                ticket_id=ticket_id,
                policy_refs=json.dumps(policy_refs, ensure_ascii=False),
                suggested_flag=suggested_flag,
                confidence=confidence,
                source_refs=json.dumps(source_refs, ensure_ascii=False),
            )
        )
        # Move ticket to HUMAN_REVIEW so the specialist can see it
        if ticket.status in ("PENDING", "UNRESOLVED"):
            ticket.status = "HUMAN_REVIEW"
        session.flush()
    logger.info(
        "Agent suggestion saved: %s for ticket %s (flag=%s, conf=%s)",
        suggestion_id,
        ticket_id,
        suggested_flag,
        confidence,
    )
    return suggestion_id


def get_agent_suggestions_for_ticket(ticket_id: str) -> list[dict[str, Any]]:
    """Return all agent suggestions for a ticket."""
    with session_scope() as session:
        suggestions = (
            session.query(AgentSuggestionORM)
            .filter_by(ticket_id=ticket_id)
            .order_by(AgentSuggestionORM.created_at.desc())
            .all()
        )
        return [
            {
                "suggestion_id": s.suggestion_id,
                "ticket_id": s.ticket_id,
                "policy_refs": json.loads(s.policy_refs),
                "suggested_flag": s.suggested_flag,
                "confidence": s.confidence,
                "source_refs": json.loads(s.source_refs),
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in suggestions
        ]


# ── Specialist review decision ───────────────────────────────────────────


def record_review_decision(
    ticket_id: str,
    reviewer_ref: str,
    decision: str,
    reasons: list[str] | None = None,
) -> str:
    """Record a human specialist's final decision on a ticket.

    ``decision`` ∈ {FRAUD, NOT_FRAUD}. Only a specialist may call this.
    After recording, the ticket is moved to RESOLVED.

    Returns the review_id.
    """
    if decision not in REVIEW_DECISIONS:
        raise ValueError(f"Invalid review decision: {decision}")

    review_id = f"REV_{uuid.uuid4().hex[:12]}"
    with session_scope() as session:
        ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        if ticket is None:
            raise ValueError(f"Ticket {ticket_id} not found")
        if ticket.status == "RESOLVED":
            raise ValueError(f"Ticket {ticket_id} is already RESOLVED")
        session.add(
            TicketReviewORM(
                review_id=review_id,
                ticket_id=ticket_id,
                reviewer_ref=reviewer_ref,
                decision=decision,
                reasons=json.dumps(reasons or [], ensure_ascii=False),
            )
        )
        ticket.status = "RESOLVED"
        ticket.resolved_at = _now()
        ticket.decision = decision
        ticket.reviewer_ref = reviewer_ref
        session.flush()
    logger.info(
        "Review decision recorded: %s for ticket %s (decision=%s, reviewer=%s)",
        review_id,
        ticket_id,
        decision,
        reviewer_ref,
    )
    return review_id


def get_ticket_reviews(ticket_id: str) -> list[dict[str, Any]]:
    """Return all review decisions for a ticket."""
    with session_scope() as session:
        reviews = (
            session.query(TicketReviewORM)
            .filter_by(ticket_id=ticket_id)
            .order_by(TicketReviewORM.decided_at.desc())
            .all()
        )
        return [
            {
                "review_id": r.review_id,
                "ticket_id": r.ticket_id,
                "reviewer_ref": r.reviewer_ref,
                "decision": r.decision,
                "reasons": json.loads(r.reasons),
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            }
            for r in reviews
        ]


# ── Helper ───────────────────────────────────────────────────────────────


def _ticket_to_dict(ticket: TicketORM) -> dict[str, Any]:
    return {
        "ticket_id": ticket.ticket_id,
        "case_id": ticket.case_id,
        "driver_ref": ticket.driver_ref,
        "status": ticket.status,
        "appeal_text": ticket.appeal_text,
        "evidence_ids": json.loads(ticket.evidence_ids) if ticket.evidence_ids else [],
        "decision": ticket.decision,
        "reviewer_ref": ticket.reviewer_ref,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
        "agent_suggestions": get_agent_suggestions_for_ticket(ticket.ticket_id),
        "ticket_reviews": get_ticket_reviews(ticket.ticket_id),
    }


__all__ = [
    "create_ticket",
    "get_ticket",
    "get_ticket_by_case",
    "list_pending_tickets",
    "claim_ticket",
    "update_ticket_status",
    "save_agent_suggestion",
    "get_agent_suggestions_for_ticket",
    "record_review_decision",
    "get_ticket_reviews",
    "SUGGESTED_FLAGS",
    "REVIEW_DECISIONS",
    "TICKET_STATUSES",
]
