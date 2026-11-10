"""Repository layer — CRUD operations over the SQLAlchemy models."""
from __future__ import annotations

import json
from typing import Any

from backend.db import session_scope
from backend.db.models import AnalysisORM, CaseORM, EvidenceORM, ExplanationORM, ReviewORM, TicketORM


class CaseRepository:
    """Persist and retrieve case-related aggregates."""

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


__all__ = ["CaseRepository"]
