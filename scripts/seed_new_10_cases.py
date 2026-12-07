"""Idempotent seed script for 30 realistic Vietnamese Trip Fraud cases (10 new codes x 3 variants).

Creates 3 variants for each of the 10 new Trip Fraud violation codes:
  - Variant 1 (DEMO_D102): SUPPORTED (S1)
  - Variant 2 (DEMO_D103): CONTRADICTED (C1)
  - Variant 3 (DEMO_D104): INSUFFICIENT_EVIDENCE (I1)

Populates:
  - Core tables: cases, trips, case_trips, explanations, tickets
  - All 5 new scan tables:
      vehicle_door_sensor, cabin_occupancy_sensor, vehicle_telemetry,
      driver_incentive_progress, cod_settlement
  - New columns: delivery_order.cod_amount, payment_transaction.settled_at
  - Existing scan tables:
      trip_event, driver_gps_ping, trip_route, trip_fare, trip_offer,
      communication_log, support_case, delivery_order, trip_media,
      driver_status_log, app_event_log, payment_transaction,
      map_context, depot_repair_order, account_link
  - JSONL datasets:
      data/test/cases.jsonl
      data/test/explanations.jsonl
      data/test/gold_labels.jsonl
      data/test/trips.jsonl

Usage:
    .venv\\Scripts\\python.exe scripts/seed_new_10_cases.py
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "test.db"
TEST_DIR = ROOT / "data" / "test"
CATALOG_PATH = ROOT / "backend" / "violation_catalog.json"

PREFIX = "NEW20_"
TRIP_PREFIX = "TR_NEW20_"
ORDER_PREFIX = "ORD_NEW20_"

NEW_10_CODES: list[str] = [
    "OFF_PLATFORM_TRIP",
    "OFFLINE_PASSENGER_PICKUP",
    "FARE_OVERCHARGING",
    "INCENTIVE_FARMING",
    "UNAUTHORIZED_DESTINATION_CHANGE",
    "DELAYED_TRIP_END",
    "COD_FRAUD",
    "DOUBLE_CHARGING",
    "PARCEL_THEFT_TAMPERING",
    "UNAUTHORIZED_TRIP_POOLING",
]

SHORT_CODE: dict[str, str] = {
    "OFF_PLATFORM_TRIP": "OFFPLAT",
    "OFFLINE_PASSENGER_PICKUP": "OFFPICK",
    "FARE_OVERCHARGING": "FAREOVR",
    "INCENTIVE_FARMING": "INCFARM",
    "UNAUTHORIZED_DESTINATION_CHANGE": "UNAUTHDEST",
    "DELAYED_TRIP_END": "DELAYEND",
    "COD_FRAUD": "CODFRAUD",
    "DOUBLE_CHARGING": "DBLCHG",
    "PARCEL_THEFT_TAMPERING": "PARCEL",
    "UNAUTHORIZED_TRIP_POOLING": "POOLING",
}

VARIANT_META = {
    "S1": {"driver_ref": "DEMO_D102", "label": "SUPPORTED", "day_offset": 0, "plate": "51H-802.12", "device_id": "DEMO_DEV102"},
    "C1": {"driver_ref": "DEMO_D103", "label": "CONTRADICTED", "day_offset": 10, "plate": "51H-803.13", "device_id": "DEMO_DEV103"},
    "I1": {"driver_ref": "DEMO_D104", "label": "INSUFFICIENT_EVIDENCE", "day_offset": 20, "plate": "51H-804.14", "device_id": "DEMO_DEV104"},
}


def dt_db(day: int, hour: int, minute: int, second: int = 0) -> str:
    """SQLite naive datetime string matching existing DB format: YYYY-MM-DD HH:MM:SS.000000."""
    base = datetime(2027, 3, 1, hour, minute, second) + timedelta(days=day)
    return base.strftime("%Y-%m-%d %H:%M:%S.000000")


def dt_iso(day: int, hour: int, minute: int, second: int = 0) -> str:
    """ISO 8601 +07:00 datetime string matching existing JSONL format."""
    base = datetime(2027, 3, 1, hour, minute, second) + timedelta(days=day)
    return base.strftime("%Y-%m-%dT%H:%M:%S+07:00")


def J(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def insert_row(con: sqlite3.Connection, table: str, row: dict[str, Any]) -> None:
    cols = list(row.keys())
    ph = ", ".join("?" for _ in cols)
    col_sql = ", ".join(f'"{c}"' for c in cols)
    con.execute(f'INSERT INTO "{table}" ({col_sql}) VALUES ({ph})', [row[c] for c in cols])


def cleanup_existing(con: sqlite3.Connection) -> None:
    """Remove any previously seeded NEW20_ rows so the script is strictly idempotent."""
    case_like = f"{PREFIX}%"
    trip_like = f"{TRIP_PREFIX}%"
    order_like = f"{ORDER_PREFIX}%"

    # Core tables
    con.execute("DELETE FROM tickets WHERE case_id LIKE ?", (case_like,))
    con.execute("DELETE FROM explanations WHERE case_id LIKE ?", (case_like,))
    con.execute("DELETE FROM case_trips WHERE case_id LIKE ?", (case_like,))
    con.execute("DELETE FROM cases WHERE case_id LIKE ?", (case_like,))
    con.execute("DELETE FROM trips WHERE trip_id LIKE ?", (trip_like,))

    # New 5 scan tables
    con.execute("DELETE FROM vehicle_door_sensor WHERE source_ref LIKE 'seed_new10:%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM cabin_occupancy_sensor WHERE source_ref LIKE 'seed_new10:%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM vehicle_telemetry WHERE source_ref LIKE 'seed_new10:%'")
    con.execute("DELETE FROM driver_incentive_progress WHERE source_ref LIKE 'seed_new10:%'")
    con.execute("DELETE FROM cod_settlement WHERE source_ref LIKE 'seed_new10:%' OR order_id LIKE ?", (order_like,))

    # Existing scan tables
    con.execute("DELETE FROM trip_event WHERE event_id LIKE 'EV_NEW20_%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM driver_gps_ping WHERE trip_id LIKE ? OR device_id LIKE 'DEV_NEW20_%'", (trip_like,))
    con.execute("DELETE FROM trip_route WHERE trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM trip_fare WHERE trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM trip_offer WHERE offer_id LIKE 'OFF_NEW20_%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM communication_log WHERE trip_id LIKE ? OR order_id LIKE ?", (trip_like, order_like))
    con.execute("DELETE FROM support_case WHERE support_case_id LIKE 'SC_NEW20_%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM delivery_order WHERE order_id LIKE ?", (order_like,))
    con.execute("DELETE FROM trip_media WHERE media_id LIKE 'MED_NEW20_%' OR trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM driver_status_log WHERE shift_id LIKE 'SH_NEW20_%'")
    con.execute("DELETE FROM app_event_log WHERE trip_id LIKE ? OR incident_id LIKE 'INC_NEW20_%'", (trip_like,))
    con.execute("DELETE FROM payment_transaction WHERE txn_id LIKE 'TXN_NEW20_%' OR ref_trip_id LIKE ?", (trip_like,))
    con.execute("DELETE FROM map_context WHERE source LIKE 'seed_new10:%'")
    con.execute("DELETE FROM depot_repair_order WHERE ticket_id LIKE 'REP_NEW20_%'")
    con.execute("DELETE FROM account_link WHERE related_account_id LIKE 'CUST_NEW20_%'")


def add_gps_track(
    con: sqlite3.Connection,
    driver_ref: str,
    trip_id: str,
    device_id: str,
    day: int,
    points: list[tuple[int, int, float, float, float]],
) -> None:
    """Insert a sequence of GPS pings: (hour, minute, lat, lon, speed_kmh)."""
    prev_min: int | None = None
    for h, m, lat, lon, spd in points:
        ts = dt_db(day, h, m, 0)
        cur_min = h * 60 + m
        gap = float((cur_min - prev_min) * 60) if prev_min is not None else 0.0
        prev_min = cur_min
        insert_row(con, "driver_gps_ping", {
            "driver_ref": driver_ref,
            "trip_id": trip_id,
            "created_at": ts,
            "received_at": ts,
            "lat": lat,
            "lon": lon,
            "accuracy_m": 6.5,
            "speed": spd,
            "heading": 90.0,
            "provider": "GPS",
            "satellite_count": 11,
            "is_background": 0,
            "is_mock_flag": 0,
            "gap_seconds": gap,
            "device_id": device_id,
        })


def build_reason_labels(
    catalog: dict[str, Any],
    code: str,
    ref_reason_id: str,
    verdict: str,
    why_ref: str,
) -> tuple[str, dict[str, dict[str, str]]]:
    reasons = catalog[code]["reasons"]
    ref_label_text = ""
    out: dict[str, dict[str, str]] = {}
    for r in reasons:
        rid = r["id"]
        if rid == ref_reason_id:
            ref_label_text = r["label"]
            out[rid] = {"label": verdict, "why": why_ref}
        else:
            out[rid] = {
                "label": "INSUFFICIENT_EVIDENCE",
                "why": f"Không có dữ liệu đối chứng cho lý do: {r['label']}",
            }
    return ref_label_text, out


def seed_all() -> dict[str, int]:
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    con = sqlite3.connect(str(DB_PATH))

    new_cases_jsonl: list[dict[str, Any]] = []
    new_exps_jsonl: list[dict[str, Any]] = []
    new_gold_jsonl: list[dict[str, Any]] = []
    new_trips_jsonl: list[dict[str, Any]] = []

    try:
        with con:
            cleanup_existing(con)

            for code_idx, code in enumerate(NEW_10_CODES):
                sc = SHORT_CODE[code]
                for variant in ("S1", "C1", "I1"):
                    vm = VARIANT_META[variant]
                    driver_ref = vm["driver_ref"]
                    verdict = vm["label"]
                    plate = vm["plate"]
                    device_id = vm["device_id"]
                    day = vm["day_offset"] + code_idx

                    case_id = f"{PREFIX}{code}_{variant}"
                    trip_id = f"{TRIP_PREFIX}{sc}_{variant}"
                    exp_id = f"EXP_{PREFIX}{sc}_{variant}"
                    tkt_id = f"TKT_{case_id}_v1"
                    cust_ref = f"CUST_NEW20_{sc}_{variant}"
                    order_id: str | None = None

                    # Default trip coordinates (HCMC District 1 -> Binh Thanh)
                    p_lat, p_lon = 10.7769, 106.7009
                    d_lat, d_lon = 10.8015, 106.7145
                    rec_d_lat, rec_d_lon = d_lat, d_lon
                    trip_status = "COMPLETED"
                    start_h, start_m = 8, 10
                    end_h, end_m = 8, 35

                    # Per-case scenario definition
                    flag_reason = ""
                    explanation_text = ""
                    ref_reason_id = ""
                    why_ref = ""
                    evidence_refs: list[str] = []
                    missing_info: list[str] = []
                    extra_trips: list[dict[str, Any]] = []

                    # ============================================================
                    # 1. OFF_PLATFORM_TRIP
                    # ============================================================
                    if code == "OFF_PLATFORM_TRIP":
                        if variant == "S1":
                            trip_status = "CANCELLED"
                            end_h, end_m = 8, 13
                            flag_reason = "Chuyến bị hủy ngay trước giờ đón nhưng xe vẫn đi đúng lộ trình về điểm trả dự kiến"
                            ref_reason_id = "OFF_PLATFORM_TRIP.2"
                            explanation_text = "Khách bấm nhầm hủy chuyến cũ rồi đặt lại chuyến mới ngay trên ứng dụng, tôi nhận lại đúng cuốc mới và chở hoàn thành trên hệ thống."
                            why_ref = "Khách nhắn báo bấm nhầm lúc 08:12 và đặt lại chuyến mới trên nền tảng lúc 08:14, tài xế nhận và hoàn thành hợp lệ."
                            evidence_refs = [f"communication_log:{trip_id}", f"trip_event:EV_NEW20_{sc}_S1_2", f"trip_offer:OFF_NEW20_{sc}_S1_2"]

                            rebook_tid = f"{TRIP_PREFIX}{sc}_S1_REBOOK"
                            extra_trips.append({
                                "trip_id": rebook_tid, "driver_ref": driver_ref,
                                "started_at": dt_db(day, 8, 15), "ended_at": dt_db(day, 8, 38),
                                "started_iso": dt_iso(day, 8, 15), "ended_iso": dt_iso(day, 8, 38),
                                "planned_dropoff_lat": d_lat, "planned_dropoff_lon": d_lon,
                                "recorded_dropoff_lat": d_lat, "recorded_dropoff_lon": d_lon,
                                "status": "COMPLETED", "source_ref": f"seed_new10:{rebook_tid}",
                            })
                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_S1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "CANCEL", "actor": "CUSTOMER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 12),
                                "event_received_at": dt_db(day, 8, 12, 1), "lat": p_lat, "lon": p_lon,
                                "cancel_by": "CUSTOMER", "cancel_reason_code": "ACCIDENTAL_CANCEL",
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "pickup_address": "12 Lê Lợi, Q.1, TP.HCM",
                                "dropoff_lat": d_lat, "dropoff_lon": d_lon, "dropoff_address": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "trip_offer", {
                                "offer_id": f"OFF_NEW20_{sc}_S1_2", "driver_ref": driver_ref, "trip_id": rebook_tid,
                                "sent_at": dt_db(day, 8, 14), "delivered_at": dt_db(day, 8, 14, 1),
                                "displayed_at": dt_db(day, 8, 14, 2), "responded_at": dt_db(day, 8, 14, 5),
                                "response": "ACCEPT", "response_time_ms": 3000, "offer_ttl_sec": 15,
                                "price": 82000.0, "pickup_lat": p_lat, "pickup_lon": p_lon,
                                "dropoff_lat": d_lat, "dropoff_lon": d_lon, "distance_to_pickup_m": 45.0,
                                "service_type": "CAR_4",
                            })
                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_S1_2", "driver_ref": driver_ref, "trip_id": rebook_tid,
                                "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 38),
                                "event_received_at": dt_db(day, 8, 38, 1), "lat": d_lat, "lon": d_lon,
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "dropoff_lat": d_lat, "dropoff_lon": d_lon,
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 12, 30), "sender_role": "CUSTOMER",
                                "message_text": "Anh ơi em bấm nhầm hủy chuyến, em đặt lại ngay anh nhận giúp em nhé",
                                "device_id": device_id,
                            })
                            add_gps_track(con, driver_ref, rebook_tid, device_id, day, [
                                (8, 15, p_lat, p_lon, 5.0), (8, 25, 10.7890, 106.7075, 28.0), (8, 38, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            trip_status = "CANCELLED"
                            end_h, end_m = 8, 14
                            flag_reason = "Khách hủy chuyến ngay tại điểm đón nhưng GPS tài xế chạy thẳng tới đúng điểm trả dự kiến"
                            ref_reason_id = "OFF_PLATFORM_TRIP.1"
                            explanation_text = "Khách tự đổi kế hoạch nên hủy chuyến, tôi không chở khách mà chỉ chạy trống trùng đường về nhà ở Bình Thạnh."
                            why_ref = "Tin nhắn lúc 08:11 cho thấy chính tài xế rủ khách hủy app đi ngoài giá 60k, sau đó GPS chạy thẳng tới đúng tọa độ trả khách dự kiến mà không có chuyến mới."
                            evidence_refs = [f"communication_log:{trip_id}", f"driver_gps_ping:{trip_id}", f"trip_event:EV_NEW20_{sc}_C1_1"]

                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_C1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "CANCEL", "actor": "CUSTOMER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 13),
                                "event_received_at": dt_db(day, 8, 13, 1), "lat": p_lat, "lon": p_lon,
                                "cancel_by": "CUSTOMER", "cancel_reason_code": "CHANGE_PLAN",
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "dropoff_lat": d_lat, "dropoff_lon": d_lon,
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "OUT", "via_masked": 1,
                                "started_at": dt_db(day, 8, 11, 40), "sender_role": "DRIVER",
                                "message_text": "Em hủy app đi anh chở ngoài lấy 60k thôi rẻ hơn app nhiều",
                                "moderation_flag": "OFF_PLATFORM_SOLICITATION", "device_id": device_id,
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 12, p_lat, p_lon, 0.0), (8, 22, 10.7895, 106.7080, 31.0),
                                (8, 34, d_lat, d_lon, 0.0), (8, 36, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            trip_status = "CANCELLED"
                            end_h, end_m = 8, 14
                            flag_reason = "Khách hủy chuyến tại điểm đón, sau đó xe di chuyển cùng trục đường với lộ trình dự kiến"
                            ref_reason_id = "OFF_PLATFORM_TRIP.3"
                            explanation_text = "Khách tình cờ là người quen cũ nên hủy ứng dụng rồi đi nhờ tôi một đoạn cùng chiều, tôi không thu tiền."
                            why_ref = "Chỉ có một cuộc gọi 15 giây không có nội dung và không có bản ghi liên kết tài khoản hay xác nhận của khách; chưa đủ căn cứ kết luận."
                            evidence_refs = [f"trip_event:EV_NEW20_{sc}_I1_1", f"driver_gps_ping:{trip_id}"]
                            missing_info = ["Xác nhận của khách hàng về quan hệ quen biết và việc không thu tiền ngoài nền tảng"]

                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_I1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "CANCEL", "actor": "CUSTOMER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 13),
                                "event_received_at": dt_db(day, 8, 13, 1), "lat": p_lat, "lon": p_lon,
                                "cancel_by": "CUSTOMER", "cancel_reason_code": "OTHER",
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "dropoff_lat": d_lat, "dropoff_lon": d_lon,
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CALL", "direction": "OUT", "via_masked": 1,
                                "started_at": dt_db(day, 8, 11, 20), "duration_sec": 15, "answered": 1,
                                "attempt_no": 1, "sender_role": "DRIVER", "device_id": device_id,
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 13, p_lat, p_lon, 0.0), (8, 22, 10.7880, 106.7060, 26.0), (8, 30, 10.7960, 106.7100, 0.0),
                            ])

                    # ============================================================
                    # 2. OFFLINE_PASSENGER_PICKUP
                    # ============================================================
                    elif code == "OFFLINE_PASSENGER_PICKUP":
                        if variant == "S1":
                            flag_reason = "Tài xế tắt ứng dụng nhưng cảm biến cửa và ghế sau báo có mở cửa và hành khách trong khoang"
                            ref_reason_id = "OFFLINE_PASSENGER_PICKUP.3"
                            explanation_text = "Cảm biến cửa sau bên phải bị chập mạch báo mở liên tục khi xe đang chạy trên đường tới xưởng bảo dưỡng, trên xe không hề có khách."
                            why_ref = "Cảm biến cửa ghi nhận tín hiệu OPEN khi xe chạy 36 km/h, ghế sau báo lỗi fault, và có phiếu sửa chữa tại xưởng đối tác đúng ngày xác nhận thay công tắc cảm biến."
                            evidence_refs = [f"vehicle_door_sensor:{trip_id}", f"cabin_occupancy_sensor:{trip_id}", f"depot_repair_order:REP_NEW20_{sc}_S1"]

                            insert_row(con, "driver_status_log", {
                                "driver_ref": driver_ref, "status": "OFFLINE",
                                "from_time": dt_db(day, 8, 5), "to_time": dt_db(day, 9, 10),
                                "status_source": "DRIVER", "app_state": "BACKGROUND", "screen_on": 0,
                                "shift_id": f"SH_NEW20_{sc}_S1", "device_id": device_id,
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 18), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 2.0, "lat": 10.7850, "lon": 106.7050,
                                "vehicle_speed_kmh": 36.5, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "cabin_occupancy_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "observed_at": dt_db(day, 8, 18, 5), "dome_light_on": 0,
                                "occupancy_detected": 1, "passenger_count_est": 1,
                                "seat_sensor_json": J({"rear_right_voltage": 0.0, "sensor_fault": True}),
                                "lat": 10.7850, "lon": 106.7050, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "vehicle_telemetry", {
                                "driver_ref": driver_ref, "plate": plate, "recorded_at": dt_db(day, 8, 18),
                                "lat": 10.7850, "lon": 106.7050, "speed_kmh": 36.5, "ignition_on": 1,
                                "odometer_km": 48210.4, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "depot_repair_order", {
                                "ticket_id": f"REP_NEW20_{sc}_S1", "driver_ref": driver_ref, "plate": plate,
                                "depot_id": "DEPOT_HCM_01", "depot_name": "Xưởng dịch vụ Bình Thạnh (DEMO)",
                                "is_partner": 1, "depot_lat": d_lat, "depot_lon": d_lon,
                                "check_in": dt_db(day, 8, 35), "check_out": dt_db(day, 10, 15),
                                "ticket_created_at": dt_db(day, 8, 36),
                                "repair_items_json": J(["Thay công tắc cảm biến cửa sau phải và hiệu chuẩn cảm biến ghế"]),
                                "can_drive_after": 1, "cost": 420000.0, "submitted_by": "DEPOT_STAFF",
                                "evidence_ref": f"seed_new10:rep_{sc}_S1",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 25.0), (8, 18, 10.7850, 106.7050, 36.5), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Tắt ứng dụng 30 phút nhưng cảm biến ghi nhận mở cửa sau, 2 người ngồi khoang sau và xe chạy 9.2 km"
                            ref_reason_id = "OFFLINE_PASSENGER_PICKUP.2"
                            explanation_text = "Tôi tắt app dừng xe ven đường mở cửa lấy chai nước và lau dọn khoang xe rồi chạy xe trống đi gửi bãi, không hề chở khách."
                            why_ref = "Cảm biến cửa sau mở khi xe dừng lúc 08:15 và mở lại lúc 08:42 tại điểm cách 9.2 km; cảm biến khoang khách ghi nhận 2 người ngồi liên tục suốt hành trình 27 phút."
                            evidence_refs = [f"vehicle_door_sensor:{trip_id}", f"cabin_occupancy_sensor:{trip_id}", f"vehicle_telemetry:{case_id}"]

                            insert_row(con, "driver_status_log", {
                                "driver_ref": driver_ref, "status": "OFFLINE",
                                "from_time": dt_db(day, 8, 10), "to_time": dt_db(day, 8, 50),
                                "status_source": "DRIVER", "app_state": "BACKGROUND", "screen_on": 0,
                                "shift_id": f"SH_NEW20_{sc}_C1", "device_id": device_id,
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 15), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 18.0, "lat": p_lat, "lon": p_lon,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}:open1",
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 42), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 15.0, "lat": d_lat, "lon": d_lon,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}:open2",
                            })
                            insert_row(con, "cabin_occupancy_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "observed_at": dt_db(day, 8, 16), "dome_light_on": 1,
                                "occupancy_detected": 1, "passenger_count_est": 2,
                                "seat_sensor_json": J({"rear_left_kg": 62, "rear_right_kg": 54}),
                                "lat": p_lat, "lon": p_lon, "source_ref": f"seed_new10:{case_id}:occ1",
                            })
                            insert_row(con, "cabin_occupancy_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "observed_at": dt_db(day, 8, 43), "dome_light_on": 0,
                                "occupancy_detected": 0, "passenger_count_est": 0,
                                "seat_sensor_json": J({"rear_left_kg": 0, "rear_right_kg": 0}),
                                "lat": d_lat, "lon": d_lon, "source_ref": f"seed_new10:{case_id}:occ2",
                            })
                            insert_row(con, "vehicle_telemetry", {
                                "driver_ref": driver_ref, "plate": plate, "recorded_at": dt_db(day, 8, 15),
                                "lat": p_lat, "lon": p_lon, "speed_kmh": 0.0, "ignition_on": 1,
                                "odometer_km": 52100.0, "source_ref": f"seed_new10:{case_id}:t1",
                            })
                            insert_row(con, "vehicle_telemetry", {
                                "driver_ref": driver_ref, "plate": plate, "recorded_at": dt_db(day, 8, 42),
                                "lat": d_lat, "lon": d_lon, "speed_kmh": 0.0, "ignition_on": 1,
                                "odometer_km": 52109.2, "source_ref": f"seed_new10:{case_id}:t2",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 15, p_lat, p_lon, 0.0), (8, 28, 10.7900, 106.7085, 32.0), (8, 42, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Tài xế hết ca tắt ứng dụng nhưng cảm biến ghi nhận có 1 người lên xe di chuyển 5.4 km"
                            ref_reason_id = "OFFLINE_PASSENGER_PICKUP.1"
                            explanation_text = "Tôi đã kết thúc ca làm và tắt ứng dụng để chở em trai đi làm cùng hướng, hoàn toàn không phải đón khách ngoài."
                            why_ref = "Dữ liệu cảm biến xác nhận có 1 người ngồi ghế phụ khi xe offline, nhưng không có bằng chứng độc lập để xác minh người đi cùng là người thân hay khách ngoài luồng."
                            evidence_refs = [f"driver_status_log:{case_id}", f"cabin_occupancy_sensor:{trip_id}", f"vehicle_telemetry:{case_id}"]
                            missing_info = ["Bằng chứng xác minh mối quan hệ người thân/đồng nghiệp của người đi cùng"]

                            insert_row(con, "driver_status_log", {
                                "driver_ref": driver_ref, "status": "OFFLINE",
                                "from_time": dt_db(day, 8, 10), "to_time": dt_db(day, 9, 0),
                                "status_source": "DRIVER", "app_state": "BACKGROUND", "screen_on": 0,
                                "shift_id": f"SH_NEW20_{sc}_I1", "device_id": device_id,
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 15), "door_position": "FRONT_RIGHT",
                                "action": "OPEN", "duration_sec": 12.0, "lat": p_lat, "lon": p_lon,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "cabin_occupancy_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "observed_at": dt_db(day, 8, 16), "dome_light_on": 0,
                                "occupancy_detected": 1, "passenger_count_est": 1,
                                "seat_sensor_json": J({"front_right_kg": 68}),
                                "lat": p_lat, "lon": p_lon, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "vehicle_telemetry", {
                                "driver_ref": driver_ref, "plate": plate, "recorded_at": dt_db(day, 8, 32),
                                "lat": d_lat, "lon": d_lon, "speed_kmh": 24.0, "ignition_on": 1,
                                "odometer_km": 61205.4, "source_ref": f"seed_new10:{case_id}",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 15, p_lat, p_lon, 0.0), (8, 32, d_lat, d_lon, 0.0),
                            ])

                    # ============================================================
                    # 3. FARE_OVERCHARGING
                    # ============================================================
                    elif code == "FARE_OVERCHARGING":
                        if variant == "S1":
                            flag_reason = "Cước thực thu 170.000đ cao hơn cước báo trước 145.000đ (chênh 25.000đ)"
                            ref_reason_id = "FARE_OVERCHARGING.1"
                            explanation_text = "Khoản thu thêm 25.000đ là phí vé vào cổng sân bay Tân Sơn Nhất, tôi đã nhắn hỏi và khách đồng ý cộng vào cước."
                            why_ref = "Tin nhắn trong chuyến xác nhận khách đồng ý cộng 25.000đ vé cổng sân bay và phiếu hỗ trợ đã đóng với kết quả phụ phí hợp lệ."
                            evidence_refs = [f"trip_fare:{trip_id}", f"communication_log:{trip_id}", f"support_case:SC_NEW20_{sc}_S1"]

                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 145000.0, "final_fare": 170000.0, "currency": "VND",
                                "fare_items_json": J({"base_fare": 145000, "airport_toll": 25000}),
                                "adjustments_json": J([{"reason": "Phí vào cổng sân bay", "amount": 25000, "by": "DRIVER"}]),
                                "payment_method": "CASH", "receipt_id": f"RC_NEW20_{sc}_S1",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 14), "sender_role": "CUSTOMER",
                                "message_text": "Ok anh cứ cộng 25k vé cổng sân bay vào tiền cước giúp em nhé",
                                "device_id": device_id,
                            })
                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_S1", "driver_ref": driver_ref, "txn_type": "CASH",
                                "amount": 170000.0, "currency": "VND", "status": "SETTLED", "method": "CASH",
                                "created_at": dt_db(day, 8, 35), "settled_at": dt_db(day, 8, 35, 2),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_S1", "case_type": "FEE_REQUEST",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 45),
                                "created_by": "SYSTEM", "status": "RESOLVED",
                                "summary": "Đối soát phụ phí 25.000đ vé cổng sân bay: khách xác nhận đã đồng ý.",
                                "outcome": "VALID_TOLL",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Khách khiếu nại tài xế thu 155.000đ tiền mặt trong khi cước ứng dụng chỉ 95.000đ"
                            ref_reason_id = "FARE_OVERCHARGING.2"
                            explanation_text = "Khách yêu cầu ghé thêm một điểm dừng ở Quận 3 kéo dài quãng đường nên hai bên thỏa thuận cộng thêm 60.000đ."
                            why_ref = "Dữ liệu trip_route cho thấy xe đi thẳng đúng lộ trình 6.1 km (lệch chỉ 1.2%, 0 đoạn đi vòng), không có tin nhắn đổi điểm và khách khiếu nại bị ép thu thêm 60.000đ."
                            evidence_refs = [f"trip_fare:{trip_id}", f"trip_route:{trip_id}", f"support_case:SC_NEW20_{sc}_C1"]

                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 95000.0, "final_fare": 155000.0, "currency": "VND",
                                "fare_items_json": J({"base_fare": 95000, "manual_extra": 60000}),
                                "adjustments_json": J([{"reason": "Phụ thu thêm điểm", "amount": 60000, "by": "DRIVER"}]),
                                "payment_method": "CASH", "receipt_id": f"RC_NEW20_{sc}_C1",
                            })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 6120.0, "actual_duration_sec": 1440,
                                "deviation_metrics_json": J({"distance_diff_pct": 1.2, "duration_diff_pct": 2.0, "detour_segments": 0}),
                            })
                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_C1", "driver_ref": driver_ref, "txn_type": "CASH",
                                "amount": 155000.0, "currency": "VND", "status": "SETTLED", "method": "CASH",
                                "created_at": dt_db(day, 8, 35), "settled_at": dt_db(day, 8, 35, 1),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 42),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Khách phản ánh đi thẳng đúng 1 điểm trả nhưng tài xế tự ý thu thêm 60.000đ tiền mặt.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 22.0), (8, 22, 10.7890, 106.7070, 25.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Khách phản ánh đã đưa 100.000đ tiền mặt cho chuyến cước 80.000đ và không được thối lại"
                            ref_reason_id = "FARE_OVERCHARGING.3"
                            explanation_text = "Khách chủ động nói giữ luôn 20.000đ tiền dư làm tiền boa vì trời mưa, không phải tôi cố tình thu lố."
                            why_ref = "Giao dịch bằng tiền mặt không có tin nhắn xác nhận và phiếu hỗ trợ đang mở chờ đối chất với khách; chưa đủ căn cứ kết luận."
                            evidence_refs = [f"trip_fare:{trip_id}", f"support_case:SC_NEW20_{sc}_I1"]
                            missing_info = ["Xác nhận đối chất từ khách hàng về khoản 20.000đ tiền mặt"]

                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 80000.0, "final_fare": 80000.0, "currency": "VND",
                                "payment_method": "CASH", "receipt_id": f"RC_NEW20_{sc}_I1",
                            })
                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_I1", "driver_ref": driver_ref, "txn_type": "CASH",
                                "amount": 80000.0, "currency": "VND", "status": "SETTLED", "method": "CASH",
                                "created_at": dt_db(day, 8, 35), "settled_at": dt_db(day, 8, 35, 1),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_I1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 9, 5),
                                "created_by": "CUSTOMER", "status": "OPEN",
                                "summary": "Khách thắc mắc đưa tờ 100k cho cước 80k nhưng chưa xác nhận có đồng ý boa hay không.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 18.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                    # ============================================================
                    # 4. INCENTIVE_FARMING
                    # ============================================================
                    elif code == "INCENTIVE_FARMING":
                        if variant == "S1":
                            flag_reason = "Tài xế hoàn thành dồn dập 8 chuyến sát giờ chốt mốc thưởng giờ cao điểm sáng"
                            ref_reason_id = "INCENTIVE_FARMING.3"
                            explanation_text = "Tôi chủ động nhận liên tục các cuốc hệ thống điều phối vào khung giờ cao điểm sáng để đạt mốc thưởng 8 chuyến, toàn bộ là khách thật khác nhau."
                            why_ref = "Các chuyến đạt mốc thưởng đều đến từ offer hệ thống độc lập với khách hàng và phương thức thanh toán khác nhau, quãng đường 3.4–4.8 km hợp lý."
                            evidence_refs = [f"driver_incentive_progress:{case_id}", f"trip_offer:OFF_NEW20_{sc}_S1_1", f"trip_event:EV_NEW20_{sc}_S1_1"]

                            insert_row(con, "driver_incentive_progress", {
                                "driver_ref": driver_ref, "campaign_id": "CAMP_PEAK_202703",
                                "campaign_name": "Thưởng 8 chuyến giờ cao điểm sáng",
                                "window_start": dt_db(day, 6, 0), "window_end": dt_db(day, 10, 0),
                                "target_trips": 8, "completed_trips": 8, "bonus_amount": 150000.0,
                                "achieved_at": dt_db(day, 9, 45), "status": "ACHIEVED",
                                "source_ref": f"seed_new10:{case_id}",
                            })
                            for idx, (ch_m, cust_sfx, dist_m, fare) in enumerate([
                                (10, "A", 3400.0, 48000.0), (40, "B", 4800.0, 65000.0),
                            ], start=1):
                                insert_row(con, "trip_offer", {
                                    "offer_id": f"OFF_NEW20_{sc}_S1_{idx}", "driver_ref": driver_ref, "trip_id": trip_id,
                                    "sent_at": dt_db(day, 8, ch_m - 2), "delivered_at": dt_db(day, 8, ch_m - 2, 1),
                                    "displayed_at": dt_db(day, 8, ch_m - 2, 2), "responded_at": dt_db(day, 8, ch_m - 2, 7),
                                    "response": "ACCEPT", "response_time_ms": 5000, "offer_ttl_sec": 15,
                                    "price": fare, "pickup_lat": p_lat, "pickup_lon": p_lon,
                                    "dropoff_lat": d_lat, "dropoff_lon": d_lon, "distance_to_pickup_m": 280.0,
                                    "service_type": "CAR_4",
                                })
                                insert_row(con, "trip_event", {
                                    "event_id": f"EV_NEW20_{sc}_S1_{idx}", "driver_ref": driver_ref, "trip_id": trip_id,
                                    "customer_ref": f"{cust_ref}_{cust_sfx}", "event_type": "COMPLETE", "actor": "DRIVER",
                                    "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, ch_m + 18),
                                    "event_received_at": dt_db(day, 8, ch_m + 18, 1), "lat": d_lat, "lon": d_lon,
                                    "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                                })
                                insert_row(con, "payment_transaction", {
                                    "txn_id": f"TXN_NEW20_{sc}_S1_{idx}", "driver_ref": driver_ref, "txn_type": "PAYMENT",
                                    "amount": fare, "currency": "VND", "status": "SETTLED", "method": "WALLET",
                                    "instrument_hash": f"h_valid_{cust_sfx}", "created_at": dt_db(day, 8, ch_m + 18),
                                    "settled_at": dt_db(day, 8, ch_m + 18, 2), "ref_trip_id": trip_id,
                                    "counterpart_ref": f"{cust_ref}_{cust_sfx}",
                                })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 4100.0, "actual_duration_sec": 1080,
                                "deviation_metrics_json": J({"distance_diff_pct": 2.5, "detour_segments": 0}),
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 28, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Phát hiện chuỗi 4 chuyến siêu ngắn (<400m) liên tiếp cùng 1 khách ngay trước giờ chốt thưởng 250.000đ"
                            ref_reason_id = "INCENTIVE_FARMING.1"
                            explanation_text = "Khách chủ động đặt nhiều chuyến ngắn liên tiếp để đi giao giấy tờ giữa các văn phòng gần nhau, không phải tôi chia nhỏ chuyến cày thưởng."
                            why_ref = "Tin nhắn cho thấy tài xế chủ động nhờ khách đặt thêm 3 cuốc ngắn quanh block cho đủ mốc thưởng 10 chuyến; cả hai có liên kết tài khoản (18 chuyến/30 ngày) và quãng đường chỉ 320m."
                            evidence_refs = [f"driver_incentive_progress:{case_id}", f"communication_log:{trip_id}", f"account_link:{cust_ref}"]

                            insert_row(con, "driver_incentive_progress", {
                                "driver_ref": driver_ref, "campaign_id": "CAMP_PEAK_202703",
                                "campaign_name": "Thưởng 10 chuyến giờ cao điểm sáng",
                                "window_start": dt_db(day, 6, 0), "window_end": dt_db(day, 10, 0),
                                "target_trips": 10, "completed_trips": 10, "bonus_amount": 250000.0,
                                "achieved_at": dt_db(day, 9, 56), "status": "FLAGGED",
                                "source_ref": f"seed_new10:{case_id}",
                            })
                            for idx in range(1, 5):
                                insert_row(con, "trip_event", {
                                    "event_id": f"EV_NEW20_{sc}_C1_{idx}", "driver_ref": driver_ref, "trip_id": trip_id,
                                    "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                    "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 9, 32 + idx * 5),
                                    "event_received_at": dt_db(day, 9, 32 + idx * 5, 1), "lat": p_lat + 0.002, "lon": p_lon + 0.001,
                                    "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                                })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 320.0, "actual_duration_sec": 180,
                                "deviation_metrics_json": J({"distance_diff_pct": 0.0, "detour_segments": 0}),
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "OUT", "via_masked": 1,
                                "started_at": dt_db(day, 9, 30), "sender_role": "DRIVER",
                                "message_text": "Đặt thêm 3 cuốc ngắn quanh block này cho đủ 10 chuyến ăn thưởng 250k nha",
                                "moderation_flag": "INCENTIVE_ABUSE", "device_id": device_id,
                            })
                            insert_row(con, "account_link", {
                                "account_id": driver_ref, "related_account_id": cust_ref,
                                "link_type": "PAYMENT", "link_strength": 0.91,
                                "first_seen": dt_db(day - 20, 8, 0), "last_seen": dt_db(day, 9, 55),
                                "shared_ip_count": 3, "shared_instrument_count": 1,
                                "trips_together_count": 22, "trips_together_30d": 18,
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (9, 35, p_lat, p_lon, 10.0), (9, 38, p_lat + 0.002, p_lon + 0.001, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Hoàn thành nhiều chuyến ngắn ~950m liên tiếp quanh khu công nghiệp sát giờ chốt thưởng"
                            ref_reason_id = "INCENTIVE_FARMING.2"
                            explanation_text = "Khu vực khu công nghiệp buổi sáng có rất nhiều công nhân đặt cuốc ngắn từ cổng vào các nhà xưởng, tôi chỉ nhận theo điều phối."
                            why_ref = "Bản đồ xác nhận khu vực là khu công nghiệp nhưng thiếu dữ liệu xác minh danh tính khách và liên lạc để kết luận có chia nhỏ chuyến hay không."
                            evidence_refs = [f"driver_incentive_progress:{case_id}", f"trip_route:{trip_id}", f"map_context:{case_id}"]
                            missing_info = ["Dữ liệu phân bổ khách hàng và lịch sử thanh toán của chuỗi chuyến ngắn trong khu công nghiệp"]

                            insert_row(con, "driver_incentive_progress", {
                                "driver_ref": driver_ref, "campaign_id": "CAMP_KCN_202703",
                                "campaign_name": "Thưởng khu vực KCN buổi sáng",
                                "window_start": dt_db(day, 6, 0), "window_end": dt_db(day, 10, 0),
                                "target_trips": 8, "completed_trips": 8, "bonus_amount": 150000.0,
                                "achieved_at": dt_db(day, 9, 50), "status": "UNDER_REVIEW",
                                "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 950.0, "actual_duration_sec": 360,
                                "deviation_metrics_json": J({"distance_diff_pct": 1.0, "detour_segments": 0}),
                            })
                            insert_row(con, "map_context", {
                                "context_type": "POI", "area_name": "KCN Tân Bình (DEMO)",
                                "valid_from": dt_db(day, 0, 0), "valid_to": dt_db(day, 23, 59),
                                "severity": "LOW", "source": f"seed_new10:{case_id}",
                                "accessibility_note": "Khu công nghiệp mật độ chuyến ngắn cao giờ đi làm",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 15.0), (8, 16, p_lat + 0.006, p_lon + 0.005, 0.0),
                            ])

                    # ============================================================
                    # 5. UNAUTHORIZED_DESTINATION_CHANGE
                    # ============================================================
                    elif code == "UNAUTHORIZED_DESTINATION_CHANGE":
                        rec_d_lat, rec_d_lon = d_lat + 0.012, d_lon + 0.008
                        if variant == "S1":
                            flag_reason = "Điểm trả thực tế cách điểm trả dự kiến 1.5 km mà không có xác nhận đổi điểm trên ứng dụng"
                            ref_reason_id = "UNAUTHORIZED_DESTINATION_CHANGE.1"
                            explanation_text = "Khách nhắn trên app nhờ tôi chở thẳng sang 120 Hai Bà Trưng do khách đang bận nghe điện thoại không kịp bấm đổi điểm trên ứng dụng."
                            why_ref = "Tin nhắn trong chuyến lúc 08:22 cho thấy khách chủ động yêu cầu đổi điểm đến và phiếu hỗ trợ ghi nhận khách xác nhận yêu cầu này."
                            evidence_refs = [f"communication_log:{trip_id}", f"trip_route:{trip_id}", f"support_case:SC_NEW20_{sc}_S1"]

                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_S1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 38),
                                "event_received_at": dt_db(day, 8, 38, 1), "lat": rec_d_lat, "lon": rec_d_lon,
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "dropoff_lat": d_lat, "dropoff_lon": d_lon,
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 8400.0, "actual_duration_sec": 1680,
                                "deviation_metrics_json": J({"distance_diff_pct": 28.5, "detour_segments": 1}),
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 22), "sender_role": "CUSTOMER",
                                "message_text": "Anh chở thẳng em qua 120 Hai Bà Trưng giúp em nhé, em bận họp không bấm đổi trên app được",
                                "device_id": device_id,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_S1", "case_type": "MANUAL_VERIFY",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 9, 0),
                                "created_by": "SYSTEM", "status": "RESOLVED",
                                "summary": "Khách xác nhận đã chủ động nhờ tài xế đổi điểm đến sang 120 Hai Bà Trưng.",
                                "outcome": "CUSTOMER_CONFIRMED",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 22, 10.7900, 106.7090, 25.0), (8, 38, rec_d_lat, rec_d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            rec_d_lat, rec_d_lon = 10.7910, 106.7080
                            flag_reason = "Tài xế bấm kết thúc chuyến và trả khách cách điểm đến dự kiến 1.2 km"
                            ref_reason_id = "UNAUTHORIZED_DESTINATION_CHANGE.2"
                            explanation_text = "Đoạn gần điểm trả dự kiến bị cấm dừng và ngập nước nên tôi buộc phải trả khách sớm hơn ở vị trí an toàn."
                            why_ref = "Dữ liệu map_context cho thấy không có cấm đường hay ngập lụt tại điểm trả dự kiến (giao thông thông thoáng), khách cũng khiếu nại bị tài xế tự ý bắt xuống xe sớm."
                            evidence_refs = [f"map_context:{case_id}", f"driver_gps_ping:{trip_id}", f"support_case:SC_NEW20_{sc}_C1"]

                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_C1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 26),
                                "event_received_at": dt_db(day, 8, 26, 1), "lat": rec_d_lat, "lon": rec_d_lon,
                                "pickup_lat": p_lat, "pickup_lon": p_lon, "dropoff_lat": d_lat, "dropoff_lon": d_lon,
                                "service_type": "CAR_4", "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "map_context", {
                                "context_type": "TRAFFIC", "area_name": "Khu vực Điện Biên Phủ, Bình Thạnh (DEMO)",
                                "valid_from": dt_db(day, 7, 0), "valid_to": dt_db(day, 11, 0),
                                "severity": "LOW", "source": f"seed_new10:{case_id}",
                                "accessibility_note": "Đường thông thoáng, không cấm dừng, không ngập úng",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 33),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Khách khiếu nại đường khô ráo bình thường nhưng tài xế từ chối đi tiếp, bắt xuống cách điểm đến 1.2 km.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 24.0), (8, 26, rec_d_lat, rec_d_lon, 0.0), (8, 29, 10.7850, 106.7050, 30.0),
                            ])

                        else:  # I1
                            rec_d_lat, rec_d_lon = d_lat + 0.008, d_lon - 0.003
                            flag_reason = "Điểm trả thực tế lệch 900m so với tọa độ ghim trên bản đồ"
                            ref_reason_id = "UNAUTHORIZED_DESTINATION_CHANGE.3"
                            explanation_text = "Khách ghim nhầm tọa độ trên bản đồ rồi ngồi trên xe chỉ đường trực tiếp tới đúng địa chỉ nhà khách."
                            why_ref = "Không có tin nhắn ghi lại việc đổi điểm và tổng đài chưa liên hệ được khách hàng để xác nhận lời khai của tài xế."
                            evidence_refs = [f"trip_route:{trip_id}", f"driver_gps_ping:{trip_id}"]
                            missing_info = ["Xác nhận của khách hàng về việc ghim nhầm tọa độ điểm đến"]

                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 6950.0, "actual_duration_sec": 1520,
                                "deviation_metrics_json": J({"distance_diff_pct": 14.2, "detour_segments": 1}),
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 35, rec_d_lat, rec_d_lon, 0.0),
                            ])

                    # ============================================================
                    # 6. DELAYED_TRIP_END
                    # ============================================================
                    elif code == "DELAYED_TRIP_END":
                        if variant == "S1":
                            end_h, end_m = 8, 46
                            flag_reason = "Chuyến kết thúc trên hệ thống muộn 14 phút sau thời điểm xe dừng tại điểm trả khách"
                            ref_reason_id = "DELAYED_TRIP_END.1"
                            explanation_text = "Lúc trả khách tại hầm tòa nhà ứng dụng bị treo và mất sóng, tôi đã bấm hoàn thành lúc 08:32 nhưng tới 08:46 máy mới đồng bộ lên hệ thống."
                            why_ref = "app_event_log ghi nhận lỗi CRASH/NET_TIMEOUT_504 lúc 08:32 và đồng bộ lại lúc 08:46; trip_event cho thấy event_created_at (08:32:10) khớp thời điểm trả khách."
                            evidence_refs = [f"app_event_log:{trip_id}", f"trip_event:EV_NEW20_{sc}_S1_1", f"driver_gps_ping:{trip_id}"]

                            insert_row(con, "app_event_log", {
                                "driver_ref": driver_ref, "device_id": device_id, "trip_id": trip_id,
                                "event_type": "SYNC", "client_time": dt_db(day, 8, 32, 10),
                                "server_time": dt_db(day, 8, 46, 5), "api_latency_ms": 835000,
                                "error_code": "NET_TIMEOUT_504", "app_version": "5.14.0",
                                "os_version": "Android 14", "network_type": "OFFLINE",
                            })
                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_S1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 32, 10),
                                "event_received_at": dt_db(day, 8, 46, 5), "event_synced_at": dt_db(day, 8, 46, 5),
                                "lat": d_lat, "lon": d_lon, "service_type": "CAR_4",
                                "case_id": case_id, "source": "seed_new10",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 31, d_lat, d_lon, 0.0), (8, 33, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            end_h, end_m = 8, 50
                            rec_d_lat, rec_d_lon = d_lat + 0.045, d_lon + 0.025
                            flag_reason = "Tài xế chạy thêm 6.4 km trong 18 phút sau điểm trả khách mới bấm kết thúc chuyến"
                            ref_reason_id = "DELAYED_TRIP_END.1"
                            explanation_text = "Ứng dụng bị treo và mất mạng ngay lúc khách xuống xe nên tôi không bấm kết thúc chuyến được."
                            why_ref = "app_event_log ghi nhận kết nối 4G ổn định (latency 45ms, không lỗi) suốt 18 phút; trip_event ghi event_created_at lúc 08:50:00 (trễ 18 phút) sau khi xe chạy thêm 6.4 km."
                            evidence_refs = [f"app_event_log:{trip_id}", f"trip_event:EV_NEW20_{sc}_C1_1", f"driver_gps_ping:{trip_id}", f"support_case:SC_NEW20_{sc}_C1"]

                            insert_row(con, "app_event_log", {
                                "driver_ref": driver_ref, "device_id": device_id, "trip_id": trip_id,
                                "event_type": "ACTION", "client_time": dt_db(day, 8, 40),
                                "server_time": dt_db(day, 8, 40, 1), "api_latency_ms": 45,
                                "app_version": "5.14.0", "os_version": "Android 14", "network_type": "4G",
                            })
                            insert_row(con, "trip_event", {
                                "event_id": f"EV_NEW20_{sc}_C1_1", "driver_ref": driver_ref, "trip_id": trip_id,
                                "customer_ref": cust_ref, "event_type": "COMPLETE", "actor": "DRIVER",
                                "verification": "SYSTEM_VERIFIED", "event_created_at": dt_db(day, 8, 50),
                                "event_received_at": dt_db(day, 8, 50, 1), "event_synced_at": dt_db(day, 8, 50, 1),
                                "lat": rec_d_lat, "lon": rec_d_lon, "service_type": "CAR_4",
                                "case_id": case_id, "source": "seed_new10",
                            })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 12500.0, "actual_duration_sec": 2400,
                                "deviation_metrics_json": J({"distance_diff_pct": 104.0, "detour_segments": 1}),
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 55),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Khách đã xuống xe lúc 08:32 nhưng tài xế không kết thúc chuyến, chạy thêm 6.4 km làm cước đội lên.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 24.0), (8, 32, d_lat, d_lon, 0.0),
                                (8, 41, d_lat + 0.022, d_lon + 0.012, 34.0), (8, 50, rec_d_lat, rec_d_lon, 0.0),
                            ])

                        else:  # I1
                            end_h, end_m = 8, 42
                            rec_d_lat, rec_d_lon = d_lat + 0.011, d_lon + 0.005
                            flag_reason = "Tài xế đi quá điểm trả dự kiến 1.5 km trong 7 phút rồi mới kết thúc chuyến"
                            ref_reason_id = "DELAYED_TRIP_END.3"
                            explanation_text = "Khách nhờ tôi chạy thêm 1.5 km qua ngã tư phía trước mới xuống xe nên tôi giữ chuyến tới lúc khách xuống hẳn."
                            why_ref = "GPS xác nhận xe đi tiếp 1.5 km rồi dừng, nhưng không có tin nhắn hay phản hồi xác nhận từ khách hàng."
                            evidence_refs = [f"driver_gps_ping:{trip_id}", f"trip_route:{trip_id}"]
                            missing_info = ["Xác nhận từ khách hàng về việc yêu cầu đi thêm đoạn sau điểm trả dự kiến"]

                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 7600.0, "actual_duration_sec": 1920,
                                "deviation_metrics_json": J({"distance_diff_pct": 24.5, "detour_segments": 1}),
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 35, d_lat, d_lon, 12.0), (8, 42, rec_d_lat, rec_d_lon, 0.0),
                            ])

                    # ============================================================
                    # 7. COD_FRAUD
                    # ============================================================
                    elif code == "COD_FRAUD":
                        order_id = f"{ORDER_PREFIX}{sc}_{variant}"
                        if variant == "S1":
                            flag_reason = "Đơn giao hàng có giá trị thu hộ COD 450.000đ đã giao thành công nhưng số tiền COD nộp về bằng 0"
                            ref_reason_id = "COD_FRAUD.1"
                            explanation_text = "Khách nhận hàng đã chuyển khoản trực tiếp 450.000đ cho shop trước khi tôi giao tới, shop nhắn xác nhận không thu tiền mặt COD."
                            why_ref = "cod_settlement ghi nhận trạng thái WAIVED_DIRECT_PAY (0đ), tin nhắn xác nhận khách đã chuyển khoản trực tiếp và có bản ghi giao dịch chuyển khoản 450.000đ đã quyết toán."
                            evidence_refs = [f"cod_settlement:{order_id}", f"delivery_order:{order_id}", f"communication_log:{trip_id}", f"payment_transaction:TXN_NEW20_{sc}_S1"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_S1",
                                "event_type": "DELIVERED", "event_time": dt_db(day, 8, 35),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "otp_result": "VERIFIED", "proof_type": "PHOTO", "proof_ref": f"PROOF_{order_id}",
                                "receiver_confirmation": "CONFIRMED_DIRECT_TRANSFER",
                                "handover_time": dt_db(day, 8, 35), "package_scan_result": "OK",
                                "cod_amount": 450000.0,
                            })
                            insert_row(con, "cod_settlement", {
                                "order_id": order_id, "trip_id": trip_id, "driver_ref": driver_ref,
                                "cod_expected_amount": 450000.0, "cod_collected_amount": 0.0,
                                "cod_remitted_amount": 0.0, "remittance_status": "WAIVED_DIRECT_PAY",
                                "collected_at": dt_db(day, 8, 35), "remitted_at": None,
                                "due_at": dt_db(day, 23, 59), "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "order_id": order_id,
                                "customer_ref": cust_ref, "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 33), "sender_role": "CUSTOMER",
                                "message_text": "Em đã chuyển khoản đủ 450k trực tiếp cho shop rồi, shop báo anh giao không thu COD nhé",
                                "device_id": device_id,
                            })
                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_S1", "driver_ref": driver_ref, "txn_type": "PAYMENT",
                                "amount": 450000.0, "currency": "VND", "status": "SETTLED",
                                "method": "BANK_TRANSFER", "created_at": dt_db(day, 8, 32),
                                "settled_at": dt_db(day, 8, 32, 15), "ref_trip_id": trip_id,
                                "counterpart_ref": cust_ref,
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 18.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            trip_status = "CANCELLED"
                            flag_reason = "Đơn COD 620.000đ bị tài xế báo hủy giao nhưng người nhận và shop khiếu nại đã giao hàng và thu đủ tiền mặt"
                            ref_reason_id = "COD_FRAUD.2"
                            explanation_text = "Khách tới điểm giao từ chối nhận hàng nên tôi báo hủy đơn trên ứng dụng, không phát sinh thu tiền COD."
                            why_ref = "cod_settlement ghi nhận OVERDUE_UNREMITTED (thu 620.000đ, nộp 0đ); tin nhắn người nhận xác nhận đã giao đủ 620k tiền mặt và shop khiếu nại chưa nhận lại hàng hay tiền."
                            evidence_refs = [f"cod_settlement:{order_id}", f"delivery_order:{order_id}", f"support_case:SC_NEW20_{sc}_C1", f"communication_log:{trip_id}"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_C1",
                                "event_type": "CANCELLED", "event_time": dt_db(day, 8, 40),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "receiver_confirmation": "RECEIVED_AND_PAID_CASH",
                                "merchant_complaint_ref": f"MC_NEW20_{sc}_C1",
                                "cod_amount": 620000.0,
                            })
                            insert_row(con, "cod_settlement", {
                                "order_id": order_id, "trip_id": trip_id, "driver_ref": driver_ref,
                                "cod_expected_amount": 620000.0, "cod_collected_amount": 620000.0,
                                "cod_remitted_amount": 0.0, "remittance_status": "OVERDUE_UNREMITTED",
                                "collected_at": dt_db(day, 8, 40), "remitted_at": None,
                                "due_at": dt_db(day, 23, 59), "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "order_id": order_id,
                                "customer_ref": cust_ref, "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 39), "sender_role": "CUSTOMER",
                                "message_text": "Em nhận kiện hàng và đưa đủ 620k tiền mặt cho anh rồi nhé",
                                "device_id": device_id,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 9, 10),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Người nhận đã trả đủ 620.000đ tiền mặt nhưng tài xế báo hủy trên app và không hoàn tiền/hàng cho shop.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 18.0), (8, 38, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Đơn COD 380.000đ đã giao thành công nhưng chưa thấy ghi nhận nộp tiền trên hệ thống đối soát"
                            ref_reason_id = "COD_FRAUD.3"
                            explanation_text = "Tôi đã nộp đủ 380.000đ tiền thu hộ qua điểm thu hộ liên kết ngân hàng buổi sáng nhưng hệ thống chưa kịp cập nhật."
                            why_ref = "cod_settlement đang ở trạng thái PENDING_RECONCILIATION và chưa có giao dịch hay biên lai nộp tiền từ ngân hàng để xác minh."
                            evidence_refs = [f"cod_settlement:{order_id}", f"delivery_order:{order_id}"]
                            missing_info = ["Biên lai nộp tiền COD hoặc sao kê đối soát từ ngân hàng/điểm thu hộ"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_I1",
                                "event_type": "DELIVERED", "event_time": dt_db(day, 8, 40),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "package_scan_result": "OK", "cod_amount": 380000.0,
                            })
                            insert_row(con, "cod_settlement", {
                                "order_id": order_id, "trip_id": trip_id, "driver_ref": driver_ref,
                                "cod_expected_amount": 380000.0, "cod_collected_amount": 380000.0,
                                "cod_remitted_amount": 0.0, "remittance_status": "PENDING_RECONCILIATION",
                                "collected_at": dt_db(day, 8, 40), "remitted_at": None,
                                "due_at": dt_db(day, 23, 59), "source_ref": f"seed_new10:{case_id}",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 18.0), (8, 40, d_lat, d_lon, 0.0),
                            ])

                    # ============================================================
                    # 8. DOUBLE_CHARGING
                    # ============================================================
                    elif code == "DOUBLE_CHARGING":
                        if variant == "S1":
                            flag_reason = "Chuyến đã trừ ví điện tử 112.000đ nhưng tài xế cũng thu 112.000đ tiền mặt từ khách"
                            ref_reason_id = "DOUBLE_CHARGING.1"
                            explanation_text = "Lúc kết thúc chuyến ứng dụng bị lỗi đồng bộ cổng thanh toán và hiển thị phương thức thu tiền mặt; ngay khi thấy ví cộng tiền tôi đã báo tổng đài để hoàn lại khách."
                            why_ref = "app_event_log ghi nhận lỗi PAY_STATUS_SYNC_ERR, payment_transaction bị trễ quyết toán 17 phút (settled_at 08:52 với gateway_error_code=SYNC_DELAY_302) và tài xế đã chủ động gửi phiếu báo lỗi."
                            evidence_refs = [f"payment_transaction:TXN_NEW20_{sc}_S1", f"app_event_log:{trip_id}", f"support_case:SC_NEW20_{sc}_S1"]

                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_S1", "driver_ref": driver_ref, "txn_type": "PAYMENT",
                                "amount": 112000.0, "currency": "VND", "status": "SETTLED", "method": "WALLET",
                                "created_at": dt_db(day, 8, 35), "settled_at": dt_db(day, 8, 52),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                                "gateway_error_code": "SYNC_DELAY_302",
                            })
                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 112000.0, "final_fare": 112000.0, "currency": "VND",
                                "payment_method": "CASH_FALLBACK_DISPLAY", "receipt_id": f"RC_NEW20_{sc}_S1",
                            })
                            insert_row(con, "app_event_log", {
                                "driver_ref": driver_ref, "device_id": device_id, "trip_id": trip_id,
                                "event_type": "API_ERROR", "client_time": dt_db(day, 8, 35, 5),
                                "server_time": dt_db(day, 8, 52), "api_latency_ms": 12400,
                                "error_code": "PAY_STATUS_SYNC_ERR", "app_version": "5.14.0",
                                "os_version": "Android 14", "network_type": "4G",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_S1", "case_type": "INCIDENT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 55),
                                "created_by": "DRIVER", "status": "RESOLVED",
                                "summary": "Tài xế báo ứng dụng hiển thị sai tiền mặt do lỗi đồng bộ ví, đề nghị hoàn lại 112.000đ cho khách.",
                                "outcome": "REFUNDED_TO_CUSTOMER",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Khách khiếu nại bị thu trùng 135.000đ tiền mặt dù chuyến đã thanh toán bằng thẻ"
                            ref_reason_id = "DOUBLE_CHARGING.1"
                            explanation_text = "Màn hình ứng dụng của tôi bị lỗi đồng bộ nên hiển thị thanh toán tiền mặt 135.000đ."
                            why_ref = "payment_transaction đã SETTLED bằng thẻ ngay lúc 08:10:03 không có gateway_error_code, trip_fare hiển thị CARD và app_event_log không ghi nhận bất kỳ lỗi đồng bộ nào."
                            evidence_refs = [f"payment_transaction:TXN_NEW20_{sc}_C1", f"trip_fare:{trip_id}", f"app_event_log:{trip_id}", f"support_case:SC_NEW20_{sc}_C1"]

                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_C1", "driver_ref": driver_ref, "txn_type": "PAYMENT",
                                "amount": 135000.0, "currency": "VND", "status": "SETTLED", "method": "CARD",
                                "created_at": dt_db(day, 8, 10), "settled_at": dt_db(day, 8, 10, 3),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                                "gateway_error_code": None,
                            })
                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 135000.0, "final_fare": 135000.0, "currency": "VND",
                                "payment_method": "CARD", "receipt_id": f"RC_NEW20_{sc}_C1",
                            })
                            insert_row(con, "app_event_log", {
                                "driver_ref": driver_ref, "device_id": device_id, "trip_id": trip_id,
                                "event_type": "ACTION", "client_time": dt_db(day, 8, 35),
                                "server_time": dt_db(day, 8, 35, 1), "api_latency_ms": 62,
                                "app_version": "5.14.0", "os_version": "Android 14", "network_type": "4G",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 44),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Khách đã thanh toán thẻ 135.000đ nhưng tài xế vẫn yêu cầu trả thêm 135.000đ tiền mặt.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 22.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Khách phản ánh đưa thêm tiền mặt trên chuyến đã thanh toán ví điện tử 95.000đ"
                            ref_reason_id = "DOUBLE_CHARGING.2"
                            explanation_text = "Tiền cước đã trừ ví, khoản 50.000đ tiền mặt khách đưa thêm là tiền boa và tiền gửi xe ngoài cước ứng dụng."
                            why_ref = "Giao dịch ví đã quyết toán bình thường, nhưng không có tin nhắn thỏa thuận và phiếu khiếu nại của khách chưa nêu rõ số tiền hay mục đích đưa tiền mặt."
                            evidence_refs = [f"payment_transaction:TXN_NEW20_{sc}_I1", f"support_case:SC_NEW20_{sc}_I1"]
                            missing_info = ["Xác nhận của khách hàng về số tiền mặt đã đưa và thỏa thuận phụ phí/tiền boa"]

                            insert_row(con, "payment_transaction", {
                                "txn_id": f"TXN_NEW20_{sc}_I1", "driver_ref": driver_ref, "txn_type": "PAYMENT",
                                "amount": 95000.0, "currency": "VND", "status": "SETTLED", "method": "WALLET",
                                "created_at": dt_db(day, 8, 34), "settled_at": dt_db(day, 8, 34, 2),
                                "ref_trip_id": trip_id, "counterpart_ref": cust_ref,
                            })
                            insert_row(con, "trip_fare", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "quoted_fare": 95000.0, "final_fare": 95000.0, "currency": "VND",
                                "payment_method": "WALLET", "receipt_id": f"RC_NEW20_{sc}_I1",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_I1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 9, 15),
                                "created_by": "CUSTOMER", "status": "OPEN",
                                "summary": "Khách báo có đưa thêm tiền mặt lúc xuống xe nhưng chưa cung cấp chi tiết thỏa thuận.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 34, d_lat, d_lon, 0.0),
                            ])

                    # ============================================================
                    # 9. PARCEL_THEFT_TAMPERING
                    # ============================================================
                    elif code == "PARCEL_THEFT_TAMPERING":
                        order_id = f"{ORDER_PREFIX}{sc}_{variant}"
                        if variant == "S1":
                            flag_reason = "Người nhận phản ánh kiện hàng bị rách băng keo góc hộp khi giao tới"
                            ref_reason_id = "PARCEL_THEFT_TAMPERING.1"
                            explanation_text = "Kiện hàng đã bị rách băng keo từ lúc tôi nhận tại shop, tôi đã chụp ảnh ghi nhận tại điểm lấy hàng và báo tổng đài ngay trước khi di chuyển."
                            why_ref = "Ảnh trip_media chụp lúc 08:14 tại đúng tọa độ shop (edit_flag=0), delivery_order ghi DAMAGED_ON_PICKUP và phiếu báo sự cố đã được tạo lúc 08:15 trước khi đi giao."
                            evidence_refs = [f"delivery_order:{order_id}", f"trip_media:MED_NEW20_{sc}_S1", f"support_case:SC_NEW20_{sc}_S1"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_P_S1",
                                "event_type": "DELIVERED", "event_time": dt_db(day, 8, 35),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "proof_type": "PHOTO", "proof_ref": f"MED_NEW20_{sc}_S1",
                                "package_scan_result": "DAMAGED_ON_PICKUP",
                            })
                            insert_row(con, "trip_media", {
                                "media_id": f"MED_NEW20_{sc}_S1", "trip_id": trip_id, "driver_ref": driver_ref,
                                "media_type": "PICKUP_PHOTO", "uploaded_by": "DRIVER",
                                "uploaded_at": dt_db(day, 8, 14, 30), "exif_time": dt_db(day, 8, 14),
                                "exif_lat": p_lat, "exif_lon": p_lon, "device_model": "Samsung A55",
                                "file_hash": f"hash_new20_{sc}_s1", "edit_flag": 0,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_S1", "case_type": "INCIDENT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 15),
                                "created_by": "DRIVER", "status": "RESOLVED",
                                "summary": "Tài xế báo kiện hàng bị rách băng keo góc hộp ngay tại điểm lấy hàng, đã đính kèm ảnh chụp.",
                                "outcome": "VERIFIED_PREEXISTING_DAMAGE",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 14, p_lat, p_lon, 0.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Khách khiếu nại bị rạch niêm phong mất 1 tai nghe trong kiện hàng điện tử"
                            ref_reason_id = "PARCEL_THEFT_TAMPERING.1"
                            explanation_text = "Kiện hàng bị rách niêm phong sẵn từ lúc shop giao cho tôi chứ tôi không hề mở hàng."
                            why_ref = "Ảnh bàn giao của shop lúc 08:12 cho thấy niêm phong nguyên vẹn (SEAL_INTACT_OK), GPS ghi nhận tài xế dừng bất thường 11 phút trong hẻm giữa đường và ảnh tài xế nộp bị gắn cờ chỉnh sửa (edit_flag=1)."
                            evidence_refs = [f"delivery_order:{order_id}", f"trip_media:MED_NEW20_{sc}_C1_M", f"trip_media:MED_NEW20_{sc}_C1_D", f"driver_gps_ping:{trip_id}"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_P_C1",
                                "event_type": "DELIVERED", "event_time": dt_db(day, 8, 42),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "package_scan_result": "SEAL_INTACT_OK",
                                "merchant_complaint_ref": f"MC_NEW20_{sc}_C1",
                            })
                            insert_row(con, "trip_media", {
                                "media_id": f"MED_NEW20_{sc}_C1_M", "trip_id": trip_id, "driver_ref": driver_ref,
                                "media_type": "HANDOVER_PHOTO", "uploaded_by": "MERCHANT",
                                "uploaded_at": dt_db(day, 8, 12, 20), "exif_time": dt_db(day, 8, 12),
                                "exif_lat": p_lat, "exif_lon": p_lon, "device_model": "iPhone 14",
                                "file_hash": f"hash_new20_{sc}_c1_m", "edit_flag": 0,
                            })
                            insert_row(con, "trip_media", {
                                "media_id": f"MED_NEW20_{sc}_C1_D", "trip_id": trip_id, "driver_ref": driver_ref,
                                "media_type": "DELIVERY_PHOTO", "uploaded_by": "DRIVER",
                                "uploaded_at": dt_db(day, 10, 20), "exif_time": dt_db(day, 10, 15),
                                "exif_lat": d_lat, "exif_lon": d_lon, "device_model": "Xiaomi 13",
                                "file_hash": f"hash_new20_{sc}_c1_d", "edit_flag": 1,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 50),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Kiện hàng bị dán lại băng keo khác màu và thiếu 1 hộp tai nghe; shop cung cấp ảnh lúc giao còn nguyên tem.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 12, p_lat, p_lon, 0.0), (8, 20, 10.7885, 106.7065, 0.0),
                                (8, 31, 10.7885, 106.7065, 0.0), (8, 42, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Người nhận phản ánh mở hộp ra thiếu 1 sản phẩm bên trong kiện hàng"
                            ref_reason_id = "PARCEL_THEFT_TAMPERING.3"
                            explanation_text = "Kiện hàng được shop dán kín trước khi giao, tôi chỉ chở thẳng tới người nhận, khả năng do shop đóng gói thiếu món."
                            why_ref = "Chỉ có ảnh mặt ngoài hộp lúc giao, thiếu video đóng gói từ shop và biên bản đồng kiểm nên chưa đủ căn cứ xác định lỗi do shop hay tài xế."
                            evidence_refs = [f"delivery_order:{order_id}", f"trip_media:MED_NEW20_{sc}_I1", f"support_case:SC_NEW20_{sc}_I1"]
                            missing_info = ["Video đóng gói từ người gửi hoặc biên bản đồng kiểm lúc bàn giao"]

                            insert_row(con, "delivery_order", {
                                "order_id": order_id, "driver_ref": driver_ref, "merchant_id": "MER_NEW20_P_I1",
                                "event_type": "DELIVERED", "event_time": dt_db(day, 8, 35),
                                "driver_lat": d_lat, "driver_lon": d_lon,
                                "address_original": "85 Điện Biên Phủ, Bình Thạnh, TP.HCM",
                                "package_scan_result": "OK",
                            })
                            insert_row(con, "trip_media", {
                                "media_id": f"MED_NEW20_{sc}_I1", "trip_id": trip_id, "driver_ref": driver_ref,
                                "media_type": "DELIVERY_PHOTO", "uploaded_by": "DRIVER",
                                "uploaded_at": dt_db(day, 8, 35, 20), "exif_time": dt_db(day, 8, 35),
                                "exif_lat": d_lat, "exif_lon": d_lon, "device_model": "Oppo Reno 11",
                                "file_hash": f"hash_new20_{sc}_i1", "edit_flag": 0,
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_I1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 9, 5),
                                "created_by": "CUSTOMER", "status": "OPEN",
                                "summary": "Khách báo thiếu 1 món bên trong hộp; shop chưa gửi lại video đóng gói.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 12, p_lat, p_lon, 18.0), (8, 35, d_lat, d_lon, 0.0),
                            ])

                    # ============================================================
                    # 10. UNAUTHORIZED_TRIP_POOLING
                    # ============================================================
                    elif code == "UNAUTHORIZED_TRIP_POOLING":
                        if variant == "S1":
                            flag_reason = "Xe dừng giữa chuyến 2 phút và cảm biến cửa sau mở, nghi ghép thêm khách ngoài luồng"
                            ref_reason_id = "UNAUTHORIZED_TRIP_POOLING.1"
                            explanation_text = "Chính khách hàng nhắn trên ứng dụng nhờ tôi ghé đầu ngõ 45 Võ Văn Tần dừng 2 phút đón thêm bạn đi chung."
                            why_ref = "Tin nhắn từ khách hàng lúc 08:18 yêu cầu ghé đón bạn và phiếu hỗ trợ ghi nhận khách xác nhận điểm dừng này theo yêu cầu của khách."
                            evidence_refs = [f"communication_log:{trip_id}", f"vehicle_door_sensor:{trip_id}", f"support_case:SC_NEW20_{sc}_S1"]

                            insert_row(con, "communication_log", {
                                "driver_ref": driver_ref, "trip_id": trip_id, "customer_ref": cust_ref,
                                "channel": "CHAT", "direction": "IN", "via_masked": 1,
                                "started_at": dt_db(day, 8, 18), "sender_role": "CUSTOMER",
                                "message_text": "Anh ghé đầu ngõ 45 Võ Văn Tần dừng 2 phút đón thêm bạn em đi chung luôn nha",
                                "device_id": device_id,
                            })
                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 6400.0, "actual_duration_sec": 1560,
                                "deviation_metrics_json": J({"distance_diff_pct": 6.5, "detour_segments": 1}),
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 21), "door_position": "REAR_LEFT",
                                "action": "OPEN", "duration_sec": 15.0, "lat": 10.7840, "lon": 106.7040,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_S1", "case_type": "MANUAL_VERIFY",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 55),
                                "created_by": "SYSTEM", "status": "RESOLVED",
                                "summary": "Khách xác nhận có nhờ tài xế dừng đón thêm bạn đi chung.",
                                "outcome": "CUSTOMER_CONFIRMED",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 21, 10.7840, 106.7040, 0.0), (8, 36, d_lat, d_lon, 0.0),
                            ])

                        elif variant == "C1":
                            flag_reason = "Xe rẽ vòng 1.8 km khỏi lộ trình chính, dừng 2 lần mở cửa sau và bị khách khiếu nại ghép người lạ"
                            ref_reason_id = "UNAUTHORIZED_TRIP_POOLING.3"
                            explanation_text = "Tôi chỉ dừng xe giữa đường do tắc đường và xuống kiểm tra lốp xe chứ không hề ghép thêm khách nào."
                            why_ref = "Lộ trình đi vòng 34% (2 đoạn lệch), map_context cho thấy đường thông thoáng, cảm biến cửa sau mở ở 2 điểm ngoài tuyến và khách khiếu nại tài xế tự ý đón thêm người lạ."
                            evidence_refs = [f"trip_route:{trip_id}", f"vehicle_door_sensor:{trip_id}", f"map_context:{case_id}", f"support_case:SC_NEW20_{sc}_C1"]

                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 8200.0, "actual_duration_sec": 2100,
                                "deviation_metrics_json": J({"distance_diff_pct": 34.0, "detour_segments": 2}),
                            })
                            insert_row(con, "map_context", {
                                "context_type": "TRAFFIC", "area_name": "Trục Điện Biên Phủ - Xô Viết Nghệ Tĩnh (DEMO)",
                                "valid_from": dt_db(day, 7, 0), "valid_to": dt_db(day, 10, 0),
                                "severity": "LOW", "source": f"seed_new10:{case_id}",
                                "accessibility_note": "Giao thông bình thường, không ùn tắc",
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 22), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 22.0, "lat": 10.7930, "lon": 106.7180,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}:1",
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 36), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 18.0, "lat": 10.7990, "lon": 106.7160,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}:2",
                            })
                            insert_row(con, "support_case", {
                                "support_case_id": f"SC_NEW20_{sc}_C1", "case_type": "COMPLAINT",
                                "driver_ref": driver_ref, "trip_id": trip_id, "created_at": dt_db(day, 8, 52),
                                "created_by": "CUSTOMER", "status": "ESCALATED",
                                "summary": "Khách khiếu nại tài xế tự ý rẽ vào bến xe đón thêm 1 người lạ đi ghép làm khách trễ họp.",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 24.0), (8, 22, 10.7930, 106.7180, 0.0),
                                (8, 36, 10.7990, 106.7160, 0.0), (8, 45, d_lat, d_lon, 0.0),
                            ])

                        else:  # I1
                            flag_reason = "Xe dừng 3 phút dọc đường và mở cửa sau giữa chuyến"
                            ref_reason_id = "UNAUTHORIZED_TRIP_POOLING.1"
                            explanation_text = "Khách nhờ dừng nhanh ven đường 3 phút để mua cà phê rồi đi tiếp, không hề ghép thêm khách."
                            why_ref = "Xe không đi vòng nhưng có mở cửa sau 20 giây; không có tin nhắn hay phản hồi từ khách hàng để xác nhận là dừng theo yêu cầu khách."
                            evidence_refs = [f"driver_gps_ping:{trip_id}", f"vehicle_door_sensor:{trip_id}"]
                            missing_info = ["Xác nhận của khách hàng về việc nhờ dừng mua đồ giữa chuyến"]

                            insert_row(con, "trip_route", {
                                "trip_id": trip_id, "driver_ref": driver_ref,
                                "actual_distance_m": 6150.0, "actual_duration_sec": 1620,
                                "deviation_metrics_json": J({"distance_diff_pct": 2.1, "detour_segments": 0}),
                            })
                            insert_row(con, "vehicle_door_sensor", {
                                "driver_ref": driver_ref, "plate": plate, "trip_id": trip_id,
                                "event_time": dt_db(day, 8, 24), "door_position": "REAR_RIGHT",
                                "action": "OPEN", "duration_sec": 20.0, "lat": 10.7880, "lon": 106.7065,
                                "vehicle_speed_kmh": 0.0, "source_ref": f"seed_new10:{case_id}",
                            })
                            add_gps_track(con, driver_ref, trip_id, device_id, day, [
                                (8, 10, p_lat, p_lon, 20.0), (8, 24, 10.7880, 106.7065, 0.0), (8, 37, d_lat, d_lon, 0.0),
                            ])

                    # ── Insert core rows: trips, cases, case_trips, explanations, tickets ──
                    insert_row(con, "trips", {
                        "trip_id": trip_id,
                        "driver_ref": driver_ref,
                        "started_at": dt_db(day, start_h, start_m),
                        "ended_at": dt_db(day, end_h, end_m),
                        "planned_dropoff_lat": d_lat,
                        "planned_dropoff_lon": d_lon,
                        "recorded_dropoff_lat": rec_d_lat,
                        "recorded_dropoff_lon": rec_d_lon,
                        "status": trip_status,
                        "source_ref": f"seed_new10:{trip_id}",
                    })
                    new_trips_jsonl.append({
                        "trip_id": trip_id,
                        "driver_ref": driver_ref,
                        "started_at": dt_iso(day, start_h, start_m),
                        "ended_at": dt_iso(day, end_h, end_m),
                        "planned_dropoff": {"lat": d_lat, "lon": d_lon},
                        "recorded_dropoff": {"lat": rec_d_lat, "lon": rec_d_lon},
                        "status": trip_status,
                        "source_ref": f"seed_new10:{trip_id}",
                    })
                    for et in extra_trips:
                        insert_row(con, "trips", {
                            "trip_id": et["trip_id"],
                            "driver_ref": et["driver_ref"],
                            "started_at": et["started_at"],
                            "ended_at": et["ended_at"],
                            "planned_dropoff_lat": et["planned_dropoff_lat"],
                            "planned_dropoff_lon": et["planned_dropoff_lon"],
                            "recorded_dropoff_lat": et["recorded_dropoff_lat"],
                            "recorded_dropoff_lon": et["recorded_dropoff_lon"],
                            "status": et["status"],
                            "source_ref": et["source_ref"],
                        })
                        new_trips_jsonl.append({
                            "trip_id": et["trip_id"],
                            "driver_ref": et["driver_ref"],
                            "started_at": et["started_iso"],
                            "ended_at": et["ended_iso"],
                            "planned_dropoff": {"lat": et["planned_dropoff_lat"], "lon": et["planned_dropoff_lon"]},
                            "recorded_dropoff": {"lat": et["recorded_dropoff_lat"], "lon": et["recorded_dropoff_lon"]},
                            "status": et["status"],
                            "source_ref": et["source_ref"],
                        })

                    insert_row(con, "cases", {
                        "case_id": case_id,
                        "trip_id": trip_id,
                        "driver_ref": driver_ref,
                        "tenant_id": "DEMO_TENANT",
                        "market": "VN",
                        "use_case_code": "DEMO_TRIP_ROUTE_REVIEW",
                        "occurred_at": dt_db(day, start_h, start_m),
                        "flagged_at": dt_db(day, 10, 20),
                        "flag_reason": flag_reason,
                        "flag_source": "dispatch_desk",
                        "case_version": 1,
                        "explanation_version": 1,
                        "gps_availability": "AVAILABLE",
                        "status": "PENDING_REVIEW",
                        "violation_type": code,
                        "violation_from": dt_db(day, 6, 0),
                        "violation_to": dt_db(day, 10, 30),
                        "order_id": order_id,
                        "account_id": None,
                    })
                    insert_row(con, "case_trips", {
                        "case_id": case_id,
                        "trip_id": trip_id,
                        "order_id": order_id,
                    })
                    insert_row(con, "explanations", {
                        "explanation_id": exp_id,
                        "case_id": case_id,
                        "version": 1,
                        "submitted_at": dt_db(day, 11, 0),
                        "text": explanation_text,
                        "reason_code": ref_reason_id,
                        "evidence_ids_json": "[]",
                    })
                    insert_row(con, "tickets", {
                        "ticket_id": tkt_id,
                        "case_id": case_id,
                        "driver_ref": driver_ref,
                        "status": "PENDING",
                        "appeal_text": explanation_text,
                        "evidence_ids": "[]",
                        "decision": None,
                        "reviewer_ref": None,
                        "created_at": dt_db(day, 11, 0),
                        "resolved_at": None,
                    })

                    # Build JSONL entries
                    new_cases_jsonl.append({
                        "case_id": case_id,
                        "trip_id": trip_id,
                        "driver_ref": driver_ref,
                        "tenant_id": "DEMO_TENANT",
                        "market": "VN",
                        "use_case_code": "DEMO_TRIP_ROUTE_REVIEW",
                        "occurred_at": dt_iso(day, start_h, start_m),
                        "flagged_at": dt_iso(day, 10, 20),
                        "flag_reason": flag_reason,
                        "flag_source": "dispatch_desk",
                        "case_version": 1,
                        "explanation_version": 1,
                        "gps_availability": "AVAILABLE",
                        "status": "PENDING_REVIEW",
                        "violation_type": code,
                        "violation_from": dt_iso(day, 6, 0),
                        "violation_to": dt_iso(day, 10, 30),
                    })
                    new_exps_jsonl.append({
                        "case_id": case_id,
                        "explanation_id": exp_id,
                        "version": 1,
                        "submitted_at": dt_iso(day, 11, 0),
                        "text": explanation_text,
                        "evidence_ids": [],
                    })
                    ref_reason_label, reason_labels = build_reason_labels(
                        catalog, code, ref_reason_id, verdict, why_ref,
                    )
                    new_gold_jsonl.append({
                        "case_id": case_id,
                        "case_version": 1,
                        "label": verdict,
                        "reasons": [why_ref],
                        "evidence_refs": evidence_refs,
                        "applicable_clause_ids": [],
                        "missing_information": missing_info,
                        "annotator_ref": "DEMO_MENTOR",
                        "rubric_version": "DEMO_1.0",
                        "synthetic": True,
                        "reference_reason_id": ref_reason_id,
                        "reference_reason": ref_reason_label,
                        "reason_labels": reason_labels,
                    })

        # Sync JSONL files idempotently
        counts = {}
        counts["cases.jsonl"] = sync_jsonl(TEST_DIR / "cases.jsonl", "case_id", PREFIX, new_cases_jsonl)
        counts["explanations.jsonl"] = sync_jsonl(TEST_DIR / "explanations.jsonl", "case_id", PREFIX, new_exps_jsonl)
        counts["gold_labels.jsonl"] = sync_jsonl(TEST_DIR / "gold_labels.jsonl", "case_id", PREFIX, new_gold_jsonl)
        counts["trips.jsonl"] = sync_jsonl(TEST_DIR / "trips.jsonl", "trip_id", TRIP_PREFIX, new_trips_jsonl)

        # Gather DB counts
        for tbl in [
            "cases", "trips", "case_trips", "explanations", "tickets",
            "vehicle_door_sensor", "cabin_occupancy_sensor", "vehicle_telemetry",
            "driver_incentive_progress", "cod_settlement", "delivery_order", "payment_transaction",
        ]:
            counts[f"db.{tbl}"] = con.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
        return counts
    finally:
        con.close()


def sync_jsonl(path: Path, key_field: str, prefix: str, new_rows: list[dict[str, Any]]) -> int:
    kept: list[str] = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            if str(obj.get(key_field, "")).startswith(prefix):
                continue
            kept.append(line)
    for row in new_rows:
        kept.append(json.dumps(row, ensure_ascii=False))
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")
    return len(kept)


if __name__ == "__main__":
    summary = seed_all()
    print("=== SEED NEW 10 CODES COMPLETE ===")
    for k, v in summary.items():
        print(f"  {k:32s}: {v}")
