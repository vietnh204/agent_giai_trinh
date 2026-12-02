"""GET /api/notifications: suy ra từ case_events, tài xế chỉ thấy hồ sơ của mình, chuyên viên thấy giải trình mới nộp."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from backend.api import app, settings
from backend.auth import hash_password, make_session_token
from backend.db import session_scope
from backend.db.models import CaseORM, UserORM
from backend.db.workflow import CaseEventORM

REVIEWER, OTHER = "DEMO_NOTIFY_REV", "DEMO_NOTIFY_OTHER"


def _ev(case_id, to, note="", **detail):
    return CaseEventORM(case_id=case_id, from_status=None, to_status=to, actor_ref="t", note=note,
                        detail=json.dumps(detail, ensure_ascii=False), at=datetime.now(timezone.utc))


def test_notifications_scoped_by_role():
    with TestClient(app) as c:
        with session_scope() as s:
            case = s.query(CaseORM).first()
            case_id, driver = case.case_id, case.driver_ref
            made = []
            for ref, role in ((driver, "DRIVER"), (REVIEWER, "REVIEWER"), (OTHER, "DRIVER")):
                if not s.query(UserORM).filter_by(user_ref=ref).first():
                    s.add(UserORM(user_ref=ref, role=role, display_name=ref, password_hash=hash_password(str(time.time()))))
                    made.append(ref)
            rows = [
                _ev(case_id, "NEEDS_MORE_INFORMATION", "REQUEST_MORE_INFO", requested_items=["Hóa đơn gara"], due_at="2030-01-02T00:00:00"),
                _ev(case_id, "SUBMITTED", "APPEAL", version=7),
                _ev(case_id, "REVIEW_COMPLETED", "APPROVE", comment="đã đối chiếu"),
            ]
            s.add_all(rows)
            s.flush()
            ids = {r.id for r in rows}
        try:
            def kinds(ref):
                c.cookies.clear()
                c.cookies.set(settings.session_cookie_name, make_session_token(ref))
                got = c.get("/api/notifications").json()["notifications"]
                return {n["id"]: n for n in got if n["id"] in ids}

            mine = kinds(driver)
            assert sorted(n["kind"] for n in mine.values()) == ["COMPLETED", "MORE_INFO"]
            more = next(n for n in mine.values() if n["kind"] == "MORE_INFO")
            assert "Hóa đơn gara" in more["body"] and "2030-01-02" in more["body"]
            assert sorted(n["kind"] for n in kinds(REVIEWER).values()) == ["NEW_APPEAL"]
            assert kinds(OTHER) == {}
        finally:
            with session_scope() as s:
                s.query(CaseEventORM).filter(CaseEventORM.id.in_(ids)).delete(synchronize_session=False)
                s.query(UserORM).filter(UserORM.user_ref.in_(made)).delete(synchronize_session=False)
