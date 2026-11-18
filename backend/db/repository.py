"""Repository layer — CRUD operations over the SQLAlchemy models."""
from __future__ import annotations

import json
from typing import Any

from backend.db import session_scope
from backend.db.models import AnalysisORM, CaseORM, EvidenceORM, EvidenceOcrORM, ExplanationORM, ReviewORM, TicketORM, ChatSessionORM, ChatMessageORM
from schemas.tables import CasesRow, ExplanationsRow, TicketsRow
import uuid


class CaseRepository:
    """Persist and retrieve case-related aggregates.

    All write paths accept either a plain dict (legacy) or a Pydantic table
    row schema from ``schemas.tables``. Row inputs are validated against the
    schema before being written to the database.
    """

    # ── Row-schema (Pydantic) entry points ──────────────────────────────

    def get_case_row(self, case_id: str) -> CasesRow | None:
        """Get a case as a validated ``CasesRow`` schema, or None if not found."""
        with session_scope() as session:
            case = session.query(CaseORM).filter_by(case_id=case_id).first()
        return case.to_row() if case is not None else None

    def create_case_from_row(self, row: CasesRow) -> CasesRow:
        """Create a case from a validated ``CasesRow`` schema.

        Returns the persisted row (with any server-assigned defaults, e.g. ``id``).
        """
        with session_scope() as session:
            case = CaseORM.from_row(row)
            session.add(case)
            session.flush()
            session.refresh(case)
            return case.to_row()

    def create_explanation_from_row(self, row: ExplanationsRow) -> ExplanationsRow:
        """Create an explanation from a validated ``ExplanationsRow`` schema."""
        with session_scope() as session:
            explanation = ExplanationORM.from_row(row)
            session.add(explanation)
            session.flush()
            session.refresh(explanation)
            return explanation.to_row()

    def get_ticket_row(self, ticket_id: str) -> TicketsRow | None:
        """Get a ticket as a validated ``TicketsRow`` schema, or None if not found."""
        with session_scope() as session:
            ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
        return ticket.to_row() if ticket is not None else None

    def create_ticket_from_row(self, row: TicketsRow) -> TicketsRow:
        """Create a ticket from a validated ``TicketsRow`` schema."""
        with session_scope() as session:
            ticket = TicketORM.from_row(row)
            session.add(ticket)
            session.flush()
            session.refresh(ticket)
            return ticket.to_row()

    # ── Legacy dict-based entry points ──────────────────────────────────

    def create_case(self, case_data: dict[str, Any]) -> CaseORM:
        with session_scope() as session:
            case = CaseORM(**case_data)
            session.add(case)
            session.flush()
            session.refresh(case)
            return case

    def get_case(self, case_id: str) -> CaseORM | None:
        with session_scope() as session:
            return session.query(CaseORM).filter_by(case_id=case_id).first()

    def upsert_case(self, case_data: dict[str, Any]) -> CaseORM:
        with session_scope() as session:
            case = session.query(CaseORM).filter_by(case_id=case_data["case_id"]).first()
            if case is None:
                case = CaseORM(**case_data)
                session.add(case)
            else:
                for k, v in case_data.items():
                    setattr(case, k, v)
            session.flush()
            session.refresh(case)
            return case

    def create_explanation(self, explanation_data: dict[str, Any]) -> ExplanationORM:
        with session_scope() as session:
            explanation = ExplanationORM(**explanation_data)
            session.add(explanation)
            session.flush()
            session.refresh(explanation)
            return explanation

    def create_evidence(self, evidence_data: dict[str, Any]) -> EvidenceORM:
        with session_scope() as session:
            evidence = EvidenceORM(**evidence_data)
            session.add(evidence)
            session.flush()
            session.refresh(evidence)
            return evidence

    # ── OCR evidence result persistence ──────────────────────────────────

    def create_ocr_result(self, ocr_data: dict[str, Any]) -> EvidenceOcrORM:
        """Save an OCR extraction result to the database.

        Args:
            ocr_data: Dict with evidence_id, case_id, status, fields_json,
                quality_flags_json, error_message, source_ref.

        Returns:
            The created EvidenceOcrORM instance.
        """
        with session_scope() as session:
            ocr = EvidenceOcrORM(**ocr_data)
            session.add(ocr)
            session.flush()
            session.refresh(ocr)
            return ocr

    def get_ocr_result(self, evidence_id: str) -> EvidenceOcrORM | None:
        """Get the latest OCR result for an evidence_id."""
        with session_scope() as session:
            return (
                session.query(EvidenceOcrORM)
                .filter_by(evidence_id=evidence_id)
                .order_by(EvidenceOcrORM.created_at.desc())
                .first()
            )

    def get_ocr_results_by_case(self, case_id: str) -> list[EvidenceOcrORM]:
        """Get all OCR results for a case, ordered by created_at desc."""
        with session_scope() as session:
            return (
                session.query(EvidenceOcrORM)
                .filter_by(case_id=case_id)
                .order_by(EvidenceOcrORM.created_at.desc())
                .all()
            )

    def update_ocr_result(
        self, evidence_id: str, **fields: Any
    ) -> EvidenceOcrORM | None:
        """Update the latest OCR result for an evidence_id."""
        with session_scope() as session:
            ocr = (
                session.query(EvidenceOcrORM)
                .filter_by(evidence_id=evidence_id)
                .order_by(EvidenceOcrORM.created_at.desc())
                .first()
            )
            if ocr is None:
                return None
            for k, v in fields.items():
                setattr(ocr, k, v)
            session.flush()
            session.refresh(ocr)
            return ocr

    def create_analysis(self, analysis_data: dict[str, Any]) -> AnalysisORM:
        with session_scope() as session:
            analysis = AnalysisORM(**analysis_data)
            session.add(analysis)
            session.flush()
            session.refresh(analysis)
            return analysis

    def update_analysis(self, analysis_id: str, **fields: Any) -> AnalysisORM | None:
        with session_scope() as session:
            analysis = session.query(AnalysisORM).filter_by(analysis_id=analysis_id).first()
            if analysis is None:
                return None
            for k, v in fields.items():
                setattr(analysis, k, v)
            session.flush()
            session.refresh(analysis)
            return analysis

    def create_review(self, review_data: dict[str, Any]) -> ReviewORM:
        with session_scope() as session:
            review = ReviewORM(**review_data)
            session.add(review)
            session.flush()
            session.refresh(review)
            return review

    # ── Ticket operations ──────────────────────────────────────────────

    def create_ticket(self, ticket_data: dict[str, Any]) -> TicketORM:
        with session_scope() as session:
            ticket = TicketORM(**ticket_data)
            session.add(ticket)
            session.flush()
            session.refresh(ticket)
            return ticket

    def get_ticket(self, ticket_id: str) -> TicketORM | None:
        with session_scope() as session:
            return session.query(TicketORM).filter_by(ticket_id=ticket_id).first()

    def get_ticket_by_case(self, case_id: str) -> TicketORM | None:
        with session_scope() as session:
            return session.query(TicketORM).filter_by(case_id=case_id).first()

    def update_ticket(self, ticket_id: str, **fields: Any) -> TicketORM | None:
        with session_scope() as session:
            ticket = session.query(TicketORM).filter_by(ticket_id=ticket_id).first()
            if ticket is None:
                return None
            for k, v in fields.items():
                setattr(ticket, k, v)
            session.flush()
            session.refresh(ticket)
            return ticket




class ChatRepository:
    """Persist and retrieve conversational chat sessions and messages."""

    def get_or_create_session(
        self,
        session_id: str,
        driver_ref: str | None = None,
        case_id: str | None = None,
        tenant_id: str = "DEMO_TENANT",
        market: str = "VN",
    ) -> ChatSessionORM:
        with session_scope() as session:
            sess = session.query(ChatSessionORM).filter_by(session_id=session_id).first()
            if sess is None:
                sess = ChatSessionORM(
                    session_id=session_id,
                    driver_ref=driver_ref,
                    case_id=case_id,
                    tenant_id=tenant_id,
                    market=market,
                )
                session.add(sess)
                session.flush()
                session.refresh(sess)
            else:
                updated = False
                if driver_ref and not sess.driver_ref:
                    sess.driver_ref = driver_ref
                    updated = True
                if case_id and not sess.case_id:
                    sess.case_id = case_id
                    updated = True
                if updated:
                    session.flush()
                    session.refresh(sess)
            return sess

    def get_session(self, session_id: str) -> ChatSessionORM | None:
        with session_scope() as session:
            return session.query(ChatSessionORM).filter_by(session_id=session_id).first()

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        citations: list[dict[str, Any]] | None = None,
        message_id: str | None = None,
    ) -> ChatMessageORM:
        with session_scope() as session:
            sess = session.query(ChatSessionORM).filter_by(session_id=session_id).first()
            if sess is None:
                sess = ChatSessionORM(session_id=session_id)
                session.add(sess)
                session.flush()

            msg_id = message_id or f"msg_{uuid.uuid4().hex[:12]}"
            citations_str = json.dumps(citations, ensure_ascii=False) if citations else None
            msg = ChatMessageORM(
                message_id=msg_id,
                session_id=session_id,
                role=role,
                content=content,
                citations_json=citations_str,
            )
            session.add(msg)
            session.flush()
            session.refresh(msg)
            return msg

    def get_session_messages(
        self,
        session_id: str,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        with session_scope() as session:
            messages = (
                session.query(ChatMessageORM)
                .filter_by(session_id=session_id)
                .order_by(ChatMessageORM.created_at.asc())
                .limit(limit)
                .all()
            )
            result = []
            for m in messages:
                citations = json.loads(m.citations_json) if m.citations_json else []
                result.append({
                    "message_id": m.message_id,
                    "session_id": m.session_id,
                    "role": m.role,
                    "content": m.content,
                    "citations": citations,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                })
            return result

    def delete_session(self, session_id: str) -> bool:
        with session_scope() as session:
            sess = session.query(ChatSessionORM).filter_by(session_id=session_id).first()
            if sess:
                session.delete(sess)
                return True
            return False

    def list_driver_sessions(self, driver_ref: str, limit: int = 20) -> list[dict[str, Any]]:
        with session_scope() as session:
            sessions = (
                session.query(ChatSessionORM)
                .filter_by(driver_ref=driver_ref)
                .order_by(ChatSessionORM.updated_at.desc())
                .limit(limit)
                .all()
            )
            return [
                {
                    "session_id": s.session_id,
                    "driver_ref": s.driver_ref,
                    "case_id": s.case_id,
                    "tenant_id": s.tenant_id,
                    "market": s.market,
                    "message_count": len(s.messages),
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in sessions
            ]


__all__ = ["CaseRepository", "ChatRepository"]
