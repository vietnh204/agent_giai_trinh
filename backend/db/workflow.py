"""Vòng đời trạng thái hồ sơ: bảng chuyển hợp lệ + nhật ký (case_events). Mọi thay đổi CaseORM.status đi qua `transition`."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from backend.db import Base

_OPEN = {"SUBMITTED", "PENDING_REVIEW", "NEEDS_MORE_INFORMATION", "REVIEW_COMPLETED"}
ALLOWED: dict[str, set[str]] = {
    "AWAITING_EXPLANATION": {"SUBMITTED"},
    "ANALYZING": _OPEN,
    "SUBMITTED": _OPEN,
    "PENDING_REVIEW": _OPEN,
    "NEEDS_MORE_INFORMATION": _OPEN,
    "REVIEW_COMPLETED": set(),  # trạng thái cuối: không nộp thêm, không quyết định lại
}


class InvalidTransition(ValueError):
    pass


class CaseEventORM(Base):
    """Nhật ký chỉ thêm: ai đổi trạng thái hồ sơ, khi nào, kèm chi tiết (vd. mục cần bổ sung)."""

    __tablename__ = "case_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="{}")  # JSON
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def check_transition(current: str | None, to: str) -> None:
    # Trạng thái lạ (dữ liệu cũ) được cho qua; chỉ chặn khi biết chắc là sai.
    if current in ALLOWED and to not in ALLOWED[current]:
        raise InvalidTransition(f"Không thể chuyển hồ sơ từ {current} sang {to}")


def transition(session: Session, case, to: str, actor_ref: str, note: str = "", detail: dict | None = None) -> None:
    """Đổi trạng thái `case` (CaseORM) và ghi một dòng case_events trong cùng giao dịch."""
    check_transition(case.status, to)
    session.add(CaseEventORM(
        case_id=case.case_id, from_status=case.status, to_status=to, actor_ref=actor_ref,
        note=note, detail=json.dumps(detail or {}, ensure_ascii=False), at=datetime.now(timezone.utc),
    ))
    case.status = to
