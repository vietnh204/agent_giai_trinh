"""Kiểm thử trích xuất dữ liệu đối chiếu rule base cho màn hình chuyên viên."""
from __future__ import annotations

import sqlite3
import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.api import app, settings
from backend.auth import hash_password, make_session_token
from backend.db import session_scope
from backend.db.models import CaseORM, UserORM
from backend.judge.rule_evidence import (
    collect_rule_evidence,
    rule_clauses_for_violation,
    rule_tables_for_violation,
)


def test_rule_tables_include_catalog_and_rule_json_union():
    acc_tables = set(rule_tables_for_violation("ACCEPT_THEN_CANCEL"))
    assert {"app_event_log", "trip_offer", "device_info", "communication_log", "trip_event",
            "support_case", "depot_repair_order", "driver_gps_ping", "driver_status_log", "map_context"} <= acc_tables

    pool_tables = set(rule_tables_for_violation("UNAUTHORIZED_TRIP_POOLING"))
    assert {"vehicle_door_sensor", "cabin_occupancy_sensor", "trip_route"} <= pool_tables

    fake_tables = set(rule_tables_for_violation("FAKE_TRIP"))
    assert {"trip_route", "account_link", "payment_transaction", "trip_event", "support_case", "map_context"} <= fake_tables


def test_multi_trip_fake_trip_summary_lists_all_trips_and_distances():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (user_ref TEXT PRIMARY KEY, display_name TEXT)"))
        conn.execute(text("CREATE TABLE cases (case_id TEXT PRIMARY KEY, trip_id TEXT, driver_ref TEXT, violation_type TEXT, violation_from TEXT, violation_to TEXT)"))
        conn.execute(text("CREATE TABLE case_trips (case_id TEXT, trip_id TEXT, order_id TEXT)"))
        conn.execute(text("CREATE TABLE trips (trip_id TEXT PRIMARY KEY, driver_ref TEXT, started_at TEXT, ended_at TEXT, status TEXT, planned_dropoff_lat REAL, planned_dropoff_lon REAL, recorded_dropoff_lat REAL, recorded_dropoff_lon REAL)"))
        conn.execute(text("CREATE TABLE trip_route (trip_id TEXT, driver_ref TEXT, actual_distance_m REAL, actual_duration_sec INTEGER, alternative_routes_json TEXT, deviation_metrics_json TEXT)"))
        conn.execute(text("CREATE TABLE account_link (account_id TEXT, related_account_id TEXT, related_account_role TEXT, link_type TEXT, risk_level TEXT, first_seen TEXT, last_seen TEXT, shared_device_ids_json TEXT, shared_ip_count INTEGER, shared_instrument_count INTEGER, trips_together_count INTEGER, trips_together_30d INTEGER, customer_total_trips_30d INTEGER, repeat_trip_ratio REAL, promo_trips_together_count INTEGER, circular_transfer_count INTEGER, merchant_orders_count INTEGER)"))
        conn.execute(text("CREATE TABLE payment_transaction (txn_id TEXT, driver_ref TEXT, txn_type TEXT, amount REAL, currency TEXT, status TEXT, method TEXT, created_at TEXT, ref_trip_id TEXT, ref_order_id TEXT, counterpart_ref TEXT, refund_reason TEXT, gateway_error_code TEXT)"))
        conn.execute(text("CREATE TABLE trip_event (event_id TEXT, driver_ref TEXT, trip_id TEXT, customer_ref TEXT, event_type TEXT, actor TEXT, verification TEXT, event_created_at TEXT, event_received_at TEXT, cancel_by TEXT, cancel_reason_code TEXT, wait_duration_sec INTEGER)"))
        conn.execute(text("CREATE TABLE support_case (support_case_id TEXT, case_type TEXT, driver_ref TEXT, trip_id TEXT, created_at TEXT, created_by TEXT, status TEXT, summary TEXT, outcome TEXT, handler_note TEXT)"))
        conn.execute(text("CREATE TABLE map_context (context_type TEXT, area_name TEXT, valid_from TEXT, valid_to TEXT, severity TEXT, restriction_type TEXT, accessibility_note TEXT)"))

        conn.execute(text("INSERT INTO users VALUES ('DRV_A', 'Nguyễn Văn A')"))
        trips_data = [
            ("T_1", "2026-11-10 13:05:00", "2026-11-10 13:10:00", 500.0, 180),
            ("T_2", "2026-11-10 13:15:00", "2026-11-10 13:22:00", 600.0, 240),
            ("T_3", "2026-11-10 13:28:00", "2026-11-10 13:36:00", 1000.0, 300),
            ("T_4", "2026-11-10 13:45:00", "2026-11-10 13:53:00", 900.0, 260),
        ]
        for tid, s_at, e_at, dist, dur in trips_data:
            conn.execute(text("INSERT INTO trips VALUES (:tid, 'DRV_A', :s, :e, 'COMPLETED', NULL, NULL, NULL, NULL)"),
                         {"tid": tid, "s": s_at, "e": e_at})
            conn.execute(text("INSERT INTO trip_route VALUES (:tid, 'DRV_A', :d, :dur, NULL, NULL)"),
                         {"tid": tid, "d": dist, "dur": dur})
        conn.execute(text("INSERT INTO account_link VALUES ('DRV_A', 'CUST_X', 'CUSTOMER', 'SHARED_DEVICE', 'HIGH', '2026-11-01 00:00:00', '2026-11-10 13:55:00', '[\"DEV1\"]', 2, 1, 15, 14, 15, 0.93, 2, 1, 0)"))
        conn.execute(text("INSERT INTO payment_transaction VALUES ('TX_1', 'DRV_A', 'REFUND', 25000.0, 'VND', 'SETTLED', 'WALLET', '2026-11-10 13:55:00', 'T_1', NULL, 'CUST_X', 'Hoàn nội bộ', NULL)"))

    Session = sessionmaker(bind=engine)
    with Session() as sess:
        out = collect_rule_evidence(
            {
                "case_id": "CASE_FAKE_4",
                "trip_id": "T_1",
                "driver_ref": "DRV_A",
                "violation_type": "FAKE_TRIP",
                "violation_from": "2026-11-10 13:00:00",
                "violation_to": "2026-11-10 14:00:00",
                "flag_reason": "Nghi chạy cuốc ảo",
            },
            session=sess,
        )

    assert out["violation_type"] == "FAKE_TRIP"
    by_table = {item["table"]: item for item in out["items"]}
    route_item = by_table["trip_route"]
    assert route_item["count"] == 4
    assert "Tài xế Nguyễn Văn A" in route_item["summary"]
    assert "4 cuốc" in route_item["summary"]
    assert "13:00 – 14:00" in route_item["summary"]
    for dist_str in ("500 m", "600 m", "1 km", "900 m"):
        assert dist_str in route_item["summary"]
    assert len(route_item["lines"]) == 4
    assert "account_link" in by_table
    assert "payment_transaction" in by_table
    assert len(out["rules"]) >= 1


def test_legacy_case_without_violation_type_uses_flag_reason_fallback():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (user_ref TEXT PRIMARY KEY, display_name TEXT)"))
        conn.execute(text("CREATE TABLE trips (trip_id TEXT PRIMARY KEY, driver_ref TEXT, started_at TEXT, ended_at TEXT, status TEXT, planned_dropoff_lat REAL, planned_dropoff_lon REAL, recorded_dropoff_lat REAL, recorded_dropoff_lon REAL)"))
        conn.execute(text("CREATE TABLE driver_gps_ping (driver_ref TEXT, trip_id TEXT, created_at TEXT, lat REAL, lon REAL, accuracy_m REAL, speed_kmh REAL, provider TEXT, is_mock_flag INTEGER)"))
        conn.execute(text("INSERT INTO driver_gps_ping VALUES ('D1', 'T1', '2026-11-01 08:05:00', 10.77, 106.70, 50.0, 25.0, 'GPS', 0)"))

    Session = sessionmaker(bind=engine)
    with Session() as sess:
        out = collect_rule_evidence(
            {
                "case_id": "LEGACY_1",
                "trip_id": "T1",
                "driver_ref": "D1",
                "violation_type": None,
                "occurred_at": "2026-11-01 08:00:00",
                "flagged_at": "2026-11-01 08:30:00",
                "flag_reason": "GPS lệch điểm trả",
            },
            session=sess,
        )
    assert any(i["table"] == "driver_gps_ping" and i["count"] == 1 for i in out["items"])
    assert out["rules"] == []


def test_all_20_violation_types_in_test_db_produce_rule_evidence():
    conn = sqlite3.connect("data/test.db")
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        """
        SELECT c.* FROM cases c
        WHERE c.violation_type IS NOT NULL
          AND c.id IN (SELECT MIN(id) FROM cases WHERE violation_type IS NOT NULL GROUP BY violation_type)
        ORDER BY c.violation_type
        """
    ).fetchall()
    assert len(rows) == 20

    for row in rows:
        case = dict(row)
        out = collect_rule_evidence(case)
        assert out["violation_type"] == case["violation_type"]
        assert out["items"], f"{case['violation_type']} returned no items"
        assert rule_clauses_for_violation(case["violation_type"]) == out["rules"]


def test_case_detail_api_returns_rule_evidence_and_policies():
    with TestClient(app) as client:
        with session_scope() as s:
            if not s.query(UserORM).filter_by(user_ref="DEMO_MENTOR").first():
                s.add(UserORM(
                    user_ref="DEMO_MENTOR",
                    role="REVIEWER",
                    display_name="Chuyên viên",
                    password_hash=hash_password(str(time.time())),
                ))
            target = s.query(CaseORM).filter_by(violation_type="FAKE_TRIP").first()
            assert target is not None
            case_id = target.case_id

        client.cookies.set(settings.session_cookie_name, make_session_token("DEMO_MENTOR"))
        resp = client.get(f"/api/cases/{case_id}?assess=false")
        assert resp.status_code == 200
        data = resp.json()
        assert "policies" in data
        re_data = data.get("rule_evidence")
        assert re_data is not None
        assert re_data["violation_type"] == "FAKE_TRIP"
        assert set(["window", "items", "empty_tables", "rules"]) <= set(re_data.keys())
        assert len(re_data["items"]) >= 1
