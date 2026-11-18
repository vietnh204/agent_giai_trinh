"""Vòng đời hồ sơ: chuyển trạng thái hợp lệ, nhật ký case_events, yêu cầu bổ sung có cấu trúc."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.api import app, settings
from backend.auth import hash_password, make_session_token
from backend.db import session_scope, workflow
from backend.db.models import CaseORM, ReviewerDecisionORM, UserORM

CASE = "DEMO_C003"


def test_transition_table():
    workflow.check_transition("SUBMITTED", "REVIEW_COMPLETED")
    workflow.check_transition("LEGACY_UNKNOWN", "SUBMITTED")  # dữ liệu cũ không bị chặn
    with pytest.raises(workflow.InvalidTransition):
        workflow.check_transition("REVIEW_COMPLETED", "SUBMITTED")


@pytest.fixture()
def reviewer():
    with TestClient(app) as c:
        with session_scope() as s:
            if not s.query(UserORM).filter_by(user_ref="DEMO_MENTOR").first():
                s.add(UserORM(user_ref="DEMO_MENTOR", role="REVIEWER", display_name="m", password_hash=hash_password(str(time.time()))))
            original = s.query(CaseORM).filter_by(case_id=CASE).one().status
            s.query(CaseORM).filter_by(case_id=CASE).update({"status": "PENDING_REVIEW"})
            s.query(workflow.CaseEventORM).filter_by(case_id=CASE).delete()
        c.cookies.set(settings.session_cookie_name, make_session_token("DEMO_MENTOR"))
        yield c
        with session_scope() as s:  # trả DB dùng chung về như cũ
            s.query(ReviewerDecisionORM).filter_by(case_id=CASE).delete()
            s.query(workflow.CaseEventORM).filter_by(case_id=CASE).delete()
            s.query(CaseORM).filter_by(case_id=CASE).update({"status": original})


def test_request_more_info_then_complete_is_logged_and_final(reviewer):
    r = reviewer.post(f"/api/cases/{CASE}/decision", json={
        "decision": "REQUEST_MORE_INFO", "comment": "Cần thêm ảnh hiện trường",
        "requested_items": ["Ảnh hiện trường", "Hóa đơn gara"], "due_at": "2026-12-01T00:00:00+00:00"})
    assert r.status_code == 200 and r.json()["status"] == "NEEDS_MORE_INFORMATION"
    assert reviewer.post(f"/api/cases/{CASE}/decision", json={"decision": "APPROVE", "comment": "Đã đủ chứng cứ"}).status_code == 200
    # hồ sơ đã đóng: không quyết định lại
    assert reviewer.post(f"/api/cases/{CASE}/decision", json={"decision": "CONFIRM_VIOLATION", "comment": "Đổi ý sau khi đóng"}).status_code == 409

    events = reviewer.get(f"/api/cases/{CASE}/history").json()["events"]
    assert [(e["from"], e["to"]) for e in events] == [
        ("PENDING_REVIEW", "NEEDS_MORE_INFORMATION"), ("NEEDS_MORE_INFORMATION", "REVIEW_COMPLETED")]
    assert events[0]["detail"]["requested_items"] == ["Ảnh hiện trường", "Hóa đơn gara"]
