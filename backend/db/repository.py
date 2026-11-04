"""Repository layer — CRUD operations over the SQLAlchemy models."""
from __future__ import annotations

from typing import Any

from backend.db.base import session_scope
from backend.db.models import AnalysisORM, CaseORM, EvidenceORM, ExplanationORM, ReviewORM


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

    def create_review(self, review_data: dict[str, Any]) -> ReviewORM:
        with session_scope() as session:
            review = ReviewORM(**review_data)
            session.add(review)
            session.flush()
            session.refresh(review)
            return review


__all__ = ["CaseRepository"]
