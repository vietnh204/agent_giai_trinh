"""Database layer — SQLite (stdlib in Python 3.11) via SQLAlchemy & Vector Repository.

Stores cases, versions, explanations, evidence, analyses, and reviews.
Designed so SQLite works for demo and PostgreSQL can be swapped in by
changing ``DATABASE_URL`` in ``.env``.
"""
from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy declarative base wired to ``schemas.tables`` Pydantic row models.

    Each ORM model declares the matching row class via the ``__row_class__``
    attribute (set in ``backend.db.models``) so instances round-trip through
    the schema layer::

        row = case_orm.to_row()                 # ORM -> schemas.tables.CasesRow
        case_orm = CaseORM.from_row(row)        # schemas.tables.CasesRow -> ORM
    """

    __row_class__: type | None = None

    def to_row(self):
        """Convert this ORM instance to its matching Pydantic table row schema."""
        row_cls = self.__row_class__
        if row_cls is None:
            raise TypeError(
                f"{type(self).__name__} has no mapped table row schema (__row_class__)"
            )
        return row_cls(**{field: getattr(self, field) for field in row_cls.model_fields})

    @classmethod
    def from_row(cls, row):
        """Build an ORM instance from a Pydantic table row schema (excludes ``id``)."""
        row_cls = getattr(cls, "__row_class__", None)
        if row_cls is None:
            raise TypeError(
                f"{cls.__name__} has no mapped table row schema (__row_class__)"
            )
        if not isinstance(row, row_cls):
            raise TypeError(f"Expected {row_cls.__name__}, got {type(row).__name__}")
        data = {k: v for k, v in row.model_dump().items() if k != "id"}
        return cls(**data)


_engine = None
_SessionFactory: sessionmaker[Session] | None = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {}
        if settings.database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        _engine = create_engine(settings.database_url, connect_args=connect_args)
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionFactory


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db() -> None:
    """Create all tables (call at app startup)."""
    import backend.db.models  # noqa: F401 — register models
    Base.metadata.create_all(bind=get_engine())
    _add_missing_keys()


# create_all không thêm cột/index vào bảng đã có (vd. data/test.db), nên bổ sung các khóa nối ở đây. Idempotent.
# shortcut: migration thủ công, chạy mỗi lần khởi động, giả định 1 tiến trình + SQLite; chuyển sang Alembic khi chạy nhiều worker hoặc đổi Postgres.
# Tên bảng/cột lấy từ hằng số bên dưới (không phải input người dùng) nên nối chuỗi SQL được.
_KEY_COLUMNS = {
    "cases": {"violation_type": "VARCHAR(64)", "violation_from": "DATETIME", "violation_to": "DATETIME",
              "order_id": "VARCHAR(64)"},
    "explanations": {"reason_code": "VARCHAR(64)", "evidence_ids_json": "TEXT"},
    "trips": {"customer_ref": "VARCHAR(64)", "service_type": "VARCHAR(32)", "pickup_lat": "FLOAT", "pickup_lon": "FLOAT", "rating": "INTEGER"},
    # bảng phụ tra theo driver_ref hoặc device_id + cửa sổ thời gian
    "driver_gps_ping": {"device_id": "TEXT"},
    "driver_status_log": {"device_id": "TEXT"},
    "communication_log": {"device_id": "TEXT"},
    "trip_event": {"source": "VARCHAR(128)", "source_ref": "VARCHAR(128)"},
    "policy_config": {"status": "VARCHAR(32)", "title": "VARCHAR(256)", "clause_id": "VARCHAR(64)", "section": "VARCHAR(64)", "text": "TEXT", "document_ref": "VARCHAR(256)", "approved_by_ref": "VARCHAR(64)", "source_ref": "VARCHAR(128)", "use_case_codes_json": "TEXT", "rule_params_json": "TEXT", "stance": "VARCHAR(32)"},
    "delivery_order": {"cod_amount": "REAL"},
    "payment_transaction": {"settled_at": "DATETIME", "ref_order_id": "TEXT"},
    "trip_media": {"order_id": "TEXT"},
    "support_case": {"order_id": "TEXT"},
    "reviewer_decisions": {"analysis_id": "VARCHAR(64)"},
    "driver_incentive_progress": {"qualifying_trip_ids_json": "TEXT DEFAULT '[]'"},
}
_KEY_INDEXES = [  # (tên, bảng, cột)
    ("ix_cases_driver_ref", "cases", "driver_ref"), ("ix_cases_trip_id", "cases", "trip_id"),
    ("ix_cases_order_id", "cases", "order_id"),
    ("ix_explanations_case_id", "explanations", "case_id"),
    ("ix_gps_device_time", "driver_gps_ping", "device_id, created_at"),
    ("ix_status_device_time", "driver_status_log", "device_id, from_time"),
    ("ix_comm_device_time", "communication_log", "device_id, started_at"),
    ("ix_comm_order", "communication_log", "order_id"),
    ("ix_appevt_device_time", "app_event_log", "device_id, client_time"),
    ("ix_offer_trip", "trip_offer", "trip_id"),
    ("ix_repair_driver_time", "depot_repair_order", "driver_ref, check_in"),
    ("ix_link_account", "account_link", "account_id"),
    ("ix_media_order", "trip_media", "order_id"),
    ("ix_support_order", "support_case", "order_id"),
    ("ix_pay_order", "payment_transaction", "ref_order_id"),
]


def _add_missing_keys() -> None:
    from sqlalchemy import inspect, text

    engine = get_engine()
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in _KEY_COLUMNS.items():
            if not insp.has_table(table):
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        for name, table, cols in _KEY_INDEXES:
            if insp.has_table(table):
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})"))
        # Chỉ cho ca đã có trong DB cũ: importer bỏ qua ca tồn tại nên không tự tạo case_trips cho chúng.
        # Ca mới do data_importer tạo trực tiếp. Mỗi ca ít nhất một dòng case_trips; cửa sổ mặc định = occurred_at..flagged_at
        conn.execute(text(
            "INSERT INTO case_trips (case_id, trip_id, order_id) "
            "SELECT case_id, trip_id, order_id FROM cases c "
            "WHERE NOT EXISTS (SELECT 1 FROM case_trips t WHERE t.case_id = c.case_id)"))
        conn.execute(text(
            "UPDATE cases SET violation_from = COALESCE(violation_from, occurred_at), "
            "violation_to = COALESCE(violation_to, flagged_at) WHERE violation_from IS NULL OR violation_to IS NULL"))


from backend.db.repository import CaseRepository, ChatRepository
from backend.db.vector_store import PolicyVectorRepository

# Import models so they are registered with SQLAlchemy Base metadata
from backend.db.models import (
    TicketORM,
    AgentSuggestionORM,
    TicketReviewORM,
    EvidenceOcrORM,
    ChatSessionORM,
    ChatMessageORM,
    TripEventORM,
    TripsORM,
    PolicyConfigORM,
    DriverGpsPingORM,
)  # noqa: F401
import backend.db.workflow  # noqa: F401,E402  (đăng ký bảng case_events trước create_all)

__all__ = [
    "Base",
    "get_engine",
    "get_session_factory",
    "session_scope",
    "init_db",
    "CaseRepository",
    "ChatRepository",
    "PolicyVectorRepository",
    "TicketORM",
    "AgentSuggestionORM",
    "TicketReviewORM",
    "EvidenceOcrORM",
    "ChatSessionORM",
    "ChatMessageORM",
]
