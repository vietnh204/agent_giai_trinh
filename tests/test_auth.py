"""Auth helpers + driver/reviewer scoping of the driver-app data endpoints."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.api import ACTION_STATUSES, app, login_rate_limiter, settings
from backend.auth import hash_password, make_session_token, read_session_token, verify_password
from backend.db import session_scope
from backend.db.models import CaseORM, ReviewerDecisionORM, UserORM

LOGIN_USER = "TEST_LOGIN_USER"
LOGIN_PASSWORD = "correct horse battery staple"


def test_password_hash_roundtrip():
    stored = hash_password("s3cret")
    assert verify_password("s3cret", stored)
    assert not verify_password("wrong", stored)
    assert not verify_password("s3cret", "garbage")


def test_session_token_rejects_tampering_and_expiry():
    token = make_session_token("DEMO_D001")
    assert read_session_token(token) == "DEMO_D001"
    user_ref, expiry, sig = token.rsplit("|", 2)
    assert read_session_token(f"DEMO_D002|{expiry}|{sig}") is None
    assert read_session_token(make_session_token("DEMO_D001", max_age=-1)) is None
    assert read_session_token("not-a-token") is None
    assert read_session_token(None) is None


@pytest.fixture(scope="module")
def client():
    created: list[str] = []
    with TestClient(app) as c:  # context manager runs startup -> init_db creates the users table
        with session_scope() as s:
            for ref, role in [("DEMO_D001", "DRIVER"), ("DEMO_MENTOR", "REVIEWER")]:
                if not s.query(UserORM).filter_by(user_ref=ref).first():
                    s.add(UserORM(user_ref=ref, role=role, display_name=ref, password_hash=hash_password(str(time.time()))))
                    created.append(ref)
            s.query(UserORM).filter_by(user_ref=LOGIN_USER).delete()
            s.add(UserORM(user_ref=LOGIN_USER, role="DRIVER", display_name=LOGIN_USER, password_hash=hash_password(LOGIN_PASSWORD)))
            created.append(LOGIN_USER)
        yield c
        # Leave no test accounts behind: a leftover DEMO_* row would block seeding it with DEMO_USER_PASSWORD.
        with session_scope() as s:
            s.query(UserORM).filter(UserORM.user_ref.in_(created)).delete(synchronize_session=False)


def _as(client: TestClient, user_ref: str) -> TestClient:
    client.cookies.clear()
    client.cookies.set(settings.session_cookie_name, make_session_token(user_ref))
    return client


def test_login_flow_and_rate_limit(client):
    login_rate_limiter.reset()
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"user_ref": LOGIN_USER, "password": "nope"}).status_code == 401
    resp = client.post("/api/auth/login", json={"user_ref": LOGIN_USER, "password": LOGIN_PASSWORD})
    assert resp.status_code == 200 and resp.json()["role"] == "DRIVER"
    assert "password_hash" not in resp.json()
    assert client.get("/api/auth/me").json()["user_ref"] == LOGIN_USER
    for _ in range(3):
        client.post("/api/auth/login", json={"user_ref": LOGIN_USER, "password": "nope"})
    assert client.post("/api/auth/login", json={"user_ref": LOGIN_USER, "password": LOGIN_PASSWORD}).status_code == 429
    login_rate_limiter.reset()


def test_data_endpoints_require_login(client):
    client.cookies.clear()
    for path in ["/api/overview", "/api/cases", "/api/history", "/api/auth/me", "/api/cases/DEMO_C001"]:
        assert client.get(path).status_code == 401, path


def test_driver_sees_only_own_data(client):
    c = _as(client, "DEMO_D001")
    cases = c.get("/api/cases?driver_ref=DEMO_D002").json()["cases"]
    assert len(cases) == 20 and {x["driver_ref"] for x in cases} == {"DEMO_D001"}
    # /api/history chỉ đọc quyết định của reviewer: tự tạo 5 quyết định trên case của DEMO_D001 (không dựa vào DB có sẵn).
    with session_scope() as s:
        own = [cid for (cid,) in s.query(CaseORM.case_id).filter_by(driver_ref="DEMO_D001").order_by(CaseORM.case_id)
               if cid not in {"DEMO_C001", "DEMO_C002", "DEMO_C003", "DEMO_C004", "DEMO_C010", "DEMO_C013"}]  # các test khác dùng
    decided: list[str] = []
    reviewer = _as(client, "DEMO_MENTOR")
    for cid in own:
        if len(decided) == 5:
            break
        if reviewer.post(f"/api/cases/{cid}/decision", json={"decision": "APPROVE", "comment": "Chứng từ khớp thời gian dừng xe."}).status_code == 200:
            decided.append(cid)
    assert len(decided) == 5, "không đủ case của DEMO_D001 ở trạng thái có thể quyết định"

    c = _as(client, "DEMO_D001")
    history = c.get("/api/history").json()
    ids = {h["case_id"] for h in history["history"]}
    assert set(decided) <= ids and history["total"] == len(history["history"]) >= 5
    assert all(h["driver_ref"] == "DEMO_D001" for h in history["history"])

    overview = c.get("/api/overview").json()
    assert overview["kpi"]["total_trips"] == 20
    with session_scope() as s:  # số việc cần xử lý phụ thuộc trạng thái DB hiện tại, so với chính DB
        expected_action = s.query(CaseORM).filter(CaseORM.driver_ref == "DEMO_D001", CaseORM.status.in_(ACTION_STATUSES)).count()
    assert overview["kpi"]["action_count"] == expected_action
    assert len(overview["daily"]) == 4
    assert overview["top_pending_case"]["case_id"].startswith("DEMO_C")

    other = next(x["case_id"] for x in _as(client, "DEMO_MENTOR").get("/api/cases?driver_ref=DEMO_D002").json()["cases"])
    assert _as(client, "DEMO_D001").post(f"/api/cases/{other}/assess").status_code == 404


def test_users_endpoint_is_reviewer_only(client):
    assert _as(client, "DEMO_D001").get("/api/users").status_code == 403
    users = _as(client, "DEMO_MENTOR").get("/api/users").json()
    assert {"DEMO_D001", "DEMO_MENTOR"} <= {u["user_ref"] for u in users}
    assert all("password_hash" not in u for u in users)
    assert len(_as(client, "DEMO_MENTOR").get("/api/cases").json()["cases"]) == 100


def test_case_detail_without_assessment(client):
    data = _as(client, "DEMO_D001").get("/api/cases/DEMO_C003?assess=false").json()
    assert data["ai_assessment"] is None
    assert len(data["gps_points"]) == data["gps_points_count"] > 0
    assert data["trip"]["planned_dropoff"] and data["events"]


def test_evidence_file_and_no_server_paths(client):
    c = _as(client, "DEMO_D001")
    detail = c.get("/api/cases/DEMO_C003?assess=false").json()
    assert detail["evidence"] and all("file_path" not in e for e in detail["evidence"])
    ev = detail["evidence"][0]["evidence_id"]
    resp = c.get(f"/api/cases/DEMO_C003/evidence/{ev}/file")
    assert resp.status_code == 200 and resp.headers["content-type"] == "image/png"
    assert c.get(f"/api/cases/DEMO_C001/evidence/{ev}/file").status_code == 404  # evidence of another case


def test_reviewer_decision_updates_status(client):
    body = {"decision": "APPROVE", "comment": "Chứng từ khớp mốc thời gian dừng xe."}
    with session_scope() as s:
        original_status = s.query(CaseORM).filter_by(case_id="DEMO_C003").one().status
    try:
        assert _as(client, "DEMO_D001").post("/api/cases/DEMO_C003/decision", json=body).status_code == 403
        reviewer = _as(client, "DEMO_MENTOR")
        assert reviewer.post("/api/cases/DEMO_C003/decision", json={**body, "comment": "ngắn"}).status_code == 422
        assert reviewer.post("/api/cases/DEMO_C003/decision", json={**body, "decision": "BAN"}).status_code == 422
        assert reviewer.post("/api/cases/DEMO_C003/decision", json=body).json()["status"] == "REVIEW_COMPLETED"
        item = next(x for x in reviewer.get("/api/cases").json()["cases"] if x["case_id"] == "DEMO_C003")
        assert item["status"] == "REVIEW_COMPLETED" and item["reviewer_decision"]["reviewer_ref"] == "DEMO_MENTOR"
        assert reviewer.get("/api/cases/DEMO_C003?assess=false").json()["case"]["status"] == "REVIEW_COMPLETED"
    finally:
        with session_scope() as s:  # leave the shared dev DB as we found it
            s.query(ReviewerDecisionORM).filter_by(case_id="DEMO_C003").delete()
            s.query(CaseORM).filter_by(case_id="DEMO_C003").update({"status": original_status})
