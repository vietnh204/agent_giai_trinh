"""SQLAlchemy models for case / analysis / review persistence."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Float,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from backend.db import Base
from schemas.tables import (
    AccountLinkRow,
    AccountSecurityLogRow,
    AgentSuggestionsRow,
    AnalysesRow,
    AnalysisResultsRow,
    AppEventLogRow,
    CaseTripsRow,
    CasesRow,
    ChatMessagesRow,
    ChatSessionsRow,
    CommunicationLogRow,
    DataSourceStatusRow,
    DeliveryOrderRow,
    DepotRepairOrderRow,
    DepotRow,
    DeviceInfoRow,
    DriverGpsPingRow,
    DriverStatusLogRow,
    EvidenceRow,
    EvidencesOcrRow,
    ExplanationsRow,
    MapContextRow,
    PaymentTransactionRow,
    PolicyAcknowledgementRow,
    PolicyConfigRow,
    ReviewerDecisionsRow,
    ReviewsRow,
    SupportCaseRow,
    TicketReviewsRow,
    TicketsRow,
    TripEventRow,
    TripFareRow,
    TripMediaRow,
    TripOfferRow,
    TripRouteRow,
    TripsRow,
    UsersRow,
    VehicleRegistryRow,
)


class CaseORM(Base):
    __tablename__ = "cases"
    __row_class__ = CasesRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    trip_id: Mapped[str] = mapped_column(String(64), nullable=False)
    driver_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False)
    market: Mapped[str] = mapped_column(String(16), nullable=False)
    use_case_code: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    flagged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    flag_reason: Mapped[str] = mapped_column(Text, nullable=False)
    flag_source: Mapped[str] = mapped_column(String(64), nullable=False)
    case_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    explanation_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    gps_availability: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    # Khóa nối xuống bảng phụ (nullable: ca cũ chưa có). Nhiều chuyến/đơn của một ca nằm ở case_trips.
    violation_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    violation_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    violation_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # -> delivery_order.order_id
    account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # -> account_link.account_id

    explanations: Mapped[list["ExplanationORM"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    evidence: Mapped[list["EvidenceORM"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    analyses: Mapped[list["AnalysisORM"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    tickets: Mapped[list["TicketORM"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CaseORM(case_id={self.case_id!r})>"


class ExplanationORM(Base):
    __tablename__ = "explanations"
    __row_class__ = ExplanationsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    explanation_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    case: Mapped["CaseORM"] = relationship(back_populates="explanations")

    @property
    def evidence_ids(self) -> list[str]:
        import json
        if self.evidence_ids_json:
            return json.loads(self.evidence_ids_json)
        return []


class EvidenceORM(Base):
    __tablename__ = "evidence"
    __row_class__ = EvidenceRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False)
    uploader_role: Mapped[str] = mapped_column(String(32), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    claimed_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["CaseORM"] = relationship(back_populates="evidence")
    ocr_results: Mapped[list["EvidenceOcrORM"]] = relationship(
        back_populates="evidence", cascade="all, delete-orphan"
    )


class AnalysisORM(Base):
    __tablename__ = "analyses"
    __row_class__ = AnalysesRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    analysis_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False)
    case_version: Mapped[int] = mapped_column(Integer, nullable=False)
    assessment: Mapped[str] = mapped_column(String(32), nullable=False)
    mode: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    status: Mapped[str] = mapped_column(String(32), default="QUEUED", nullable=False)  # QUEUED/RUNNING/SUCCEEDED/FAILED/STALE

    case: Mapped["CaseORM"] = relationship(back_populates="analyses")


class AnalysisResultORM(Base):
    """Full advisory assessment JSON of the latest AI run for a case (what the reviewer screen shows)."""

    __tablename__ = "analysis_results"
    __row_class__ = AnalysisResultsRow

    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ViolationCatalogORM(Base):
    """Một loại vi phạm trong danh mục (lý do giải trình + bảng cần quét). Seed từ violation_catalog.json lần đầu."""

    __tablename__ = "violation_catalog"

    violation_type: Mapped[str] = mapped_column(String(64), primary_key=True)
    entry_json: Mapped[str] = mapped_column(Text, nullable=False)


class ReviewORM(Base):
    __tablename__ = "reviews"
    __row_class__ = ReviewsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False)
    analysis_id: Mapped[str] = mapped_column(String(64), ForeignKey("analyses.analysis_id"), nullable=False)
    reviewer_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # ACCEPT_DRAFT / EDIT_DRAFT / REQUEST_MORE_INFORMATION
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewerDecisionORM(Base):
    """A human reviewer's call on a case (the AI only drafts). The latest row per case wins."""
    __tablename__ = "reviewer_decisions"
    __row_class__ = ReviewerDecisionsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False, index=True)
    reviewer_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # APPROVE / REQUEST_MORE_INFO / CONFIRM_VIOLATION
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TicketORM(Base):
    """Driver appeal ticket — follows PENDING → UNRESOLVED → HUMAN_REVIEW → RESOLVED."""
    __tablename__ = "tickets"
    __row_class__ = TicketsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticket_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False)
    driver_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")  # PENDING/UNRESOLVED/HUMAN_REVIEW/RESOLVED
    appeal_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_ids: Mapped[str] = mapped_column(Text, nullable=False, default="[]")  # JSON list of evidence_ids
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)  # FRAUD / NOT_FRAUD
    reviewer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    case: Mapped["CaseORM"] = relationship(back_populates="tickets")
    agent_suggestions: Mapped[list["AgentSuggestionORM"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )
    ticket_reviews: Mapped[list["TicketReviewORM"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan"
    )




class DepotORM(Base):
    """Danh mục kho/xưởng (depot.jsonl) — bảng depot."""
    __tablename__ = "depot"
    __row_class__ = DepotRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    depot_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    depot_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    city: Mapped[str | None] = mapped_column(String(32), nullable=True)
    city_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    operational_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gps_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class TripsORM(Base):
    """Thông tin chuyến đi — bảng trips."""
    __tablename__ = "trips"
    __row_class__ = TripsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trip_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    driver_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    planned_dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    planned_dropoff_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_dropoff_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(128), nullable=False)


class TripEventORM(Base):
    """Sự kiện chuyến đi — bảng trip_event."""
    __tablename__ = "trip_event"
    __row_class__ = TripEventRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    driver_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    trip_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    customer_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    verification: Mapped[str | None] = mapped_column(String(32), nullable=True)
    event_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    event_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    cancel_by: Mapped[str | None] = mapped_column(String(16), nullable=True)
    cancel_reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pickup_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    pickup_address: Mapped[str | None] = mapped_column(String(256), nullable=True)
    dropoff_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    dropoff_address: Mapped[str | None] = mapped_column(String(256), nullable=True)
    service_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    wait_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    wait_duration_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PolicyConfigORM(Base):
    """Quy định chính sách — bảng policy_config."""
    __tablename__ = "policy_config"
    __row_class__ = PolicyConfigRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    policy_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="APPROVED")
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    tenant_id: Mapped[str] = mapped_column(String(64), nullable=False)
    market: Mapped[str] = mapped_column(String(16), nullable=False)
    use_case_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    clause_id: Mapped[str] = mapped_column(String(64), nullable=False)
    section: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    document_ref: Mapped[str | None] = mapped_column(String(256), nullable=True)
    approved_by_ref: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    synthetic: Mapped[bool | None] = mapped_column(Integer, nullable=True)  # 0/1 for SQLite bool
    stance: Mapped[str | None] = mapped_column(String(32), nullable=True)  # FAVORS_DRIVER | AGAINST_DRIVER | NEUTRAL (scripts/set_policy_stance.py)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rule_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    contract_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    allow_multi_app: Mapped[int | None] = mapped_column(Integer, nullable=True)
    wait_time_threshold_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fee_rules_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    promo_rules_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Stored as JSON text in DB
    use_case_codes_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def use_case_codes(self) -> list[str]:
        import json
        if self.use_case_codes_json:
            return json.loads(self.use_case_codes_json)
        if self.use_case_code:
            return [self.use_case_code]
        return []


class DriverGpsPingORM(Base):
    """GPS ping — bảng driver_gps_ping."""
    __tablename__ = "driver_gps_ping"
    __row_class__ = DriverGpsPingRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    driver_ref: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    trip_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed: Mapped[float | None] = mapped_column(Float, nullable=True)
    heading: Mapped[float | None] = mapped_column(Float, nullable=True)
    provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    satellite_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_background: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_mock_flag: Mapped[int | None] = mapped_column(Integer, nullable=True)
    gap_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    device_id: Mapped[str | None] = mapped_column(String(64), nullable=True)


class CaseTripORM(Base):
    """Bảng nối case -> chuyến/đơn: một ca hành vi lặp lại (hủy chọn lọc, timeout, bot...) trải trên nhiều chuyến."""
    __tablename__ = "case_trips"
    __row_class__ = CaseTripsRow
    __table_args__ = (UniqueConstraint("case_id", "trip_id", "order_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False, index=True)
    trip_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class EvidenceOcrORM(Base):
    """OCR extraction result for an evidence file — saved after OCR runs.

    One row per evidence_id per OCR run. Stores the structured OCR output
    (status, extracted fields, quality flags) so downstream modules (baseline,
    judge, assessment) can read from the database instead of re-running OCR.
    """
    __tablename__ = "evidences_ocr"
    __row_class__ = EvidencesOcrRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[str] = mapped_column(String(64), ForeignKey("evidence.evidence_id"), nullable=False, index=True)
    case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=False, index=True)
    # OCR status: OK | UNREADABLE | NOT_APPLICABLE | ERROR
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    # Extracted fields as JSON: list[{field, value, bbox, page, source_ref}]
    fields_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    # Quality flags as JSON list of strings
    quality_flags_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    evidence: Mapped["EvidenceORM"] = relationship(back_populates="ocr_results")


class UserORM(Base):
    """Login account: a driver (DRIVER) or a reviewer (REVIEWER)."""
    __tablename__ = "users"
    __row_class__ = UsersRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_ref: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # DRIVER / REVIEWER
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChatSessionORM(Base):
    """Conversation session for driver chatbot RAG."""
    __tablename__ = "chat_sessions"
    __row_class__ = ChatSessionsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    driver_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    case_id: Mapped[str | None] = mapped_column(String(64), ForeignKey("cases.case_id"), nullable=True, index=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default="DEMO_TENANT", nullable=False)
    market: Mapped[str] = mapped_column(String(16), default="VN", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    messages: Mapped[list["ChatMessageORM"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ChatMessageORM.created_at"
    )


class ChatMessageORM(Base):
    """Individual message in a conversation session."""
    __tablename__ = "chat_messages"
    __row_class__ = ChatMessagesRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(64), ForeignKey("chat_sessions.session_id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # user, assistant, system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON-encoded citations
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped["ChatSessionORM"] = relationship(back_populates="messages")


__all__ = [
    "UserORM",
    "CaseORM",
    "ExplanationORM",
    "EvidenceORM",
    "EvidenceOcrORM",
    "CaseTripORM",
    "TripEventORM",
    "TripsORM",
    "AnalysisORM",
    "ReviewORM",
    "ReviewerDecisionORM",
    "TicketORM",
    "AgentSuggestionORM",
    "TicketReviewORM",
    "ChatSessionORM",
    "ChatMessageORM",
    "TripEventORM",
    "TripsORM",
    "PolicyConfigORM",
    "DriverGpsPingORM",
]


class AgentSuggestionORM(Base):
    """AI agent suggestion for a ticket — advisory only, never a final decision.

    Follows workflow.md §4.3: AI agent reads PENDING/UNRESOLVED tickets, compares
    with company policy, and pushes a *suggestion* to the human specialist. The
    agent never flags fraud / not fraud on its own.
    """
    __tablename__ = "agent_suggestions"
    __row_class__ = AgentSuggestionsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    suggestion_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), nullable=False)
    # policy_refs: list[{policy_id, version, clause_id, source_ref}] as JSON text
    policy_refs: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    suggested_flag: Mapped[str] = mapped_column(String(32), nullable=False)  # FRAUD / NOT_FRAUD / INSUFFICIENT_EVIDENCE
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    # source_refs: list[str] as JSON text
    source_refs: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticket: Mapped["TicketORM"] = relationship(back_populates="agent_suggestions")


class TicketReviewORM(Base):
    """Human specialist review decision on a ticket.

    decision ∈ {FRAUD, NOT_FRAUD}. Only a specialist may set this; the AI agent
    may only suggest. Once RESOLVED, a ticket must not be re-opened.
    """
    __tablename__ = "ticket_reviews"
    __row_class__ = TicketReviewsRow

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    ticket_id: Mapped[str] = mapped_column(String(64), ForeignKey("tickets.ticket_id"), nullable=False)
    reviewer_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)  # FRAUD / NOT_FRAUD
    # reasons: list[str] as JSON text
    reasons: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticket: Mapped["TicketORM"] = relationship(back_populates="ticket_reviews")


