"""Seed 1 case hoàn chỉnh: khách khiếu nại tài xế có thái độ thô lỗ (DEMO_C112).

Điền các bảng chính (cases, case_trips, explanations, tickets, analyses, analysis_results,
agent_suggestions) và bảng quét (trip_event, trip_route, trip_fare, driver_gps_ping, driver_status_log,
device_info, communication_log, support_case, trip_media, vehicle_registry, data_source_status).
Dữ liệu 100% giả lập. Không chèn reviewer_decisions: người duyệt chưa quyết định.

Dùng: python scripts/seed_attitude_case.py [đường_dẫn.db]  (mặc định: DATABASE_URL trong .env). Chạy lại là no-op.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy.engine import make_url

from backend.config import get_settings
from schemas.assessment import AssessmentSchema

CASE, TRIP, DRIVER, DEV, CUST = "DEMO_C112", "DEMO_T112", "DEMO_D101", "DEMO_DEV101", "CUST_8e41b7"
D = "2026-11-16 "  # ngày xảy ra
TS = lambda t, day=D: f"{day}{t}.000000"  # noqa: E731 — cùng định dạng với các dòng cases hiện có
EXPL_TEXT = ("Khách cứ chê tôi đi vòng rồi chửi tôi qua điện thoại trước nên tôi mới lỡ lời nói lại. "
             "Tôi có dashcam ghi lại toàn bộ chuyến, xin xem giúp.")
POLICY_REFS = [
    {"policy_id": "DEMO_POLICY_01", "version": "1.0", "clause_id": "R2", "source_ref": "policy:DEMO_POLICY_01:v1.0:R2"},
    {"policy_id": "DEMO_POLICY_01", "version": "1.0", "clause_id": "R3", "source_ref": "policy:DEMO_POLICY_01:v1.0:R3"},
    {"policy_id": "DEMO_POLICY_17", "version": "1.0", "clause_id": "INVEST_01", "source_ref": "policy:DEMO_POLICY_17:v1.0:INVEST_01"},
]
ASSESSMENT = {
    "case_id": CASE, "case_version": 1, "analysis_id": f"DEMO_A_{CASE}_v1", "assessment": "INSUFFICIENT_EVIDENCE",
    "facts": [
        {"text": "Chat 19:20: tài xế nhắn 'Chị không biết đừng nói. Lắm chuyện quá.' (bị gắn cờ INAPPROPRIATE_LANGUAGE).",
         "source_refs": [f"communication_log:{CASE}:19:20"]},
        {"text": "Tin nhắn của khách lúc 19:19 và 19:21 không chứa lời lẽ xúc phạm hay đe dọa.",
         "source_refs": [f"communication_log:{CASE}:19:19", f"communication_log:{CASE}:19:21"]},
        {"text": "Có cuộc gọi khách gọi đến lúc 19:22 (52 giây, đã nghe) nhưng hệ thống không thu thập nội dung cuộc gọi.",
         "source_refs": [f"communication_log:{CASE}:19:22", "data_source_status:call_recording"]},
        {"text": "Tuyến thực tế khớp tuyến đề xuất (lệch 3%), không có dấu hiệu đi vòng.", "source_refs": [f"trip_route:{TRIP}"]},
    ],
    "unverified_claims": [
        {"text": "Khách chửi tài xế qua điện thoại trước.", "source_refs": ["explanation:EXP_DEMO_C112:v2"]},
        {"text": "Dashcam ghi lại toàn bộ chuyến.", "source_refs": ["explanation:EXP_DEMO_C112:v2", "trip_media:DEMO_M112"]},
    ],
    "conflicts": [],
    "missing_information": [
        "Nội dung cuộc gọi 19:22 (không có bản ghi) và nội dung âm thanh dashcam do tài xế tự cung cấp, chưa được xác minh độc lập.",
    ],
    "policy_refs": POLICY_REFS,
    "draft": ("Lời giải trình 'khách chửi trước qua điện thoại' chưa có bằng chứng độc lập: chat của khách không có lời xúc phạm, "
              "cuộc gọi không được ghi âm. Câu nhắn của tài xế bị gắn cờ ngôn từ không phù hợp. Chưa đủ bằng chứng để nhận định; "
              "đề nghị chuyên viên xem dashcam và liên hệ khách. Không áp dụng chế tài tự động."),
    "recommended_action": "HUMAN_REVIEW", "human_approval_required": True, "mode": "SYNTHETIC_RULE_BASELINE",
}
AssessmentSchema.model_validate(ASSESSMENT)  # fail sớm nếu lệch schema


def rows(con, table, cols, data):
    con.executemany(f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", data)


def main(db: str) -> None:
    con = sqlite3.connect(db)
    if con.execute("SELECT 1 FROM cases WHERE case_id=?", (CASE,)).fetchone():
        print(f"{CASE} đã tồn tại trong {db}: bỏ qua")
        return
    with con:  # một transaction: lỗi giữa chừng thì không để dữ liệu dở dang
        rows(con, "cases", "case_id trip_id driver_ref tenant_id market use_case_code occurred_at flagged_at flag_reason flag_source "
             "case_version explanation_version gps_availability status violation_type violation_from violation_to".split(),
             [(CASE, TRIP, DRIVER, "DEMO_TENANT", "VN", "DEMO_TRIP_ROUTE_REVIEW", TS("19:05:00"), TS("19:48:00"),
               "Khách khiếu nại tài xế có thái độ thô lỗ, dùng từ ngữ không phù hợp trong chuyến; đánh giá 1 sao",
               "customer_complaint", 1, 2, "AVAILABLE", "SUBMITTED", "CUSTOMER_MISCONDUCT", TS("19:05:00"), TS("19:34:00"))])
        rows(con, "case_trips", ["case_id", "trip_id", "order_id"], [(CASE, TRIP, None)])
        rows(con, "explanations", "explanation_id case_id version submitted_at text reason_code".split(), [
            ("DEMO_X112", CASE, 1, TS("19:48:00"), "", None),
            ("EXP_DEMO_C112", CASE, 2, TS("11:10:00", "2026-11-17 "), EXPL_TEXT, "OTHER_UNKNOWN")])
        rows(con, "tickets", "ticket_id case_id driver_ref status appeal_text evidence_ids created_at".split(),
             [(f"TKT_{CASE}_v2", CASE, DRIVER, "HUMAN_REVIEW", EXPL_TEXT, "[]", "2026-11-17 11:10:00")])
        rows(con, "analyses", "analysis_id case_id case_version assessment mode created_at status".split(),
             [(ASSESSMENT["analysis_id"], CASE, 1, ASSESSMENT["assessment"], ASSESSMENT["mode"], "2026-11-17 11:11:00", "SUCCEEDED")])
        rows(con, "analysis_results", ["case_id", "result_json", "updated_at"],
             [(CASE, json.dumps(ASSESSMENT, ensure_ascii=False), "2026-11-17 11:11:00")])
        rows(con, "agent_suggestions", "suggestion_id ticket_id policy_refs suggested_flag confidence source_refs created_at".split(),
             [(f"SUG_{CASE}_v2", f"TKT_{CASE}_v2", json.dumps(POLICY_REFS, ensure_ascii=False), "INSUFFICIENT_EVIDENCE", 0.55,
               json.dumps([f"communication_log:{CASE}:19:20", f"support_case:SC_{CASE}"]), "2026-11-17 11:11:00")])

        # ---- bảng quét ----
        rows(con, "trip_event", "event_id driver_ref trip_id customer_ref event_type actor verification event_created_at event_received_at "
             "lat lon pickup_lat pickup_lon pickup_address dropoff_lat dropoff_lon dropoff_address service_type wait_started_at "
             "wait_duration_sec rating".split(), [
            ("DEMO_E112_1", DRIVER, TRIP, CUST, "PICKUP", "DRIVER", "SYSTEM_VERIFIED", TS("19:05:00"), TS("19:05:02"), 20.9996, 105.8082,
             20.9996, 105.8082, "12 Nguyễn Trãi, Thanh Xuân, Hà Nội (DEMO)", 20.9955, 105.8681, "KĐT Times City, Hai Bà Trưng, Hà Nội (DEMO)",
             "CAR_4", None, None, None),
            ("DEMO_E112_2", DRIVER, TRIP, CUST, "STOP", "DRIVER", "SYSTEM_VERIFIED", TS("19:21:00"), TS("19:21:03"), 20.9981, 105.8402,
             None, None, None, None, None, None, "CAR_4", TS("19:21:00"), 240, None),
            ("DEMO_E112_3", DRIVER, TRIP, CUST, "COMPLETE", "SYSTEM", "SYSTEM_VERIFIED", TS("19:34:00"), TS("19:34:01"), 20.9955, 105.8681,
             None, None, None, None, None, None, "CAR_4", None, None, None),
            ("DEMO_E112_4", DRIVER, TRIP, CUST, "RATING", "CUSTOMER", "SYSTEM_VERIFIED", TS("19:36:00"), TS("19:36:01"), None, None,
             None, None, None, None, None, None, "CAR_4", None, None, 1)])
        rows(con, "trip_route", "trip_id driver_ref actual_distance_m actual_duration_sec alternative_routes_json deviation_metrics_json".split(),
             [(TRIP, DRIVER, 5820, 1740, json.dumps([{"name": "Đường vành đai 3", "distance_m": 5650, "duration_sec": 1680}]),
               json.dumps({"distance_diff_pct": 3.0, "duration_diff_pct": 3.6, "detour_segments": 0}))])
        rows(con, "trip_fare", "trip_id driver_ref quoted_fare final_fare payment_method receipt_id".split(),
             [(TRIP, DRIVER, 78000, 78000, "CASH", "DEMO_RC112")])
        gps = [("19:05", 20.9996, 105.8082, 8), ("19:10", 20.9990, 105.8180, 32), ("19:15", 20.9985, 105.8290, 38),
               ("19:21", 20.9981, 105.8402, 0), ("19:24", 20.9981, 105.8402, 0), ("19:28", 20.9970, 105.8520, 30),
               ("19:31", 20.9962, 105.8610, 28), ("19:34", 20.9955, 105.8681, 0)]
        rows(con, "driver_gps_ping", "driver_ref trip_id created_at received_at lat lon accuracy_m speed provider satellite_count "
             "is_background is_mock_flag gap_seconds device_id".split(),
             [(DRIVER, TRIP, TS(t + ":00"), TS(t + ":02"), la, lo, 6.0, sp, "GPS", 14, 0, 0, None if i == 0 else 240.0, DEV)
              for i, (t, la, lo, sp) in enumerate(gps)])
        rows(con, "driver_status_log", "driver_ref status from_time to_time status_source app_state screen_on device_id".split(),
             [(DRIVER, "BUSY", TS("19:05:00"), TS("19:34:00"), "SYSTEM", "FOREGROUND", 1, DEV)])
        rows(con, "device_info", "device_id driver_ref observed_at model os_version app_version battery_level power_saving_mode "
             "location_permission background_permission network_type mock_location rooted".split(),
             [(DEV, DRIVER, TS("19:00:00"), "DEMO Phone X", "Android 14", "5.12.0", 71, 0, "ALWAYS", "ALLOWED", "4G", 0, 0)])
        rows(con, "communication_log", "driver_ref trip_id customer_ref channel direction via_masked started_at duration_sec answered "
             "attempt_no sender_role message_text moderation_flag device_id".split(), [
            (DRIVER, TRIP, CUST, "CALL", "OUT", 1, TS("19:02:00"), 41, 1, 1, "DRIVER", None, None, DEV),
            (DRIVER, TRIP, CUST, "CHAT", "IN", 1, TS("19:19:00"), None, None, None, "CUSTOMER",
             "Sao anh đi đường này, vòng vèo vậy? Anh bật định vị giúp em.", None, DEV),
            (DRIVER, TRIP, CUST, "CHAT", "OUT", 1, TS("19:20:00"), None, None, None, "DRIVER",
             "Đường này nhanh hơn, chị không biết đừng nói. Lắm chuyện quá.", "INAPPROPRIATE_LANGUAGE", DEV),
            (DRIVER, TRIP, CUST, "CHAT", "IN", 1, TS("19:21:00"), None, None, None, "CUSTOMER",
             "Anh nói chuyện kiểu gì vậy? Tôi sẽ báo cáo.", None, DEV),
            (DRIVER, TRIP, CUST, "CALL", "IN", 1, TS("19:22:00"), 52, 1, 1, "CUSTOMER", None, None, DEV)])
        rows(con, "support_case", "support_case_id case_type driver_ref trip_id created_at created_by status summary evidence_refs_json "
             "handler_note".split(),
             [(f"SC_{CASE}", "COMPLAINT", DRIVER, TRIP, TS("19:48:00"), "CUSTOMER", "ESCALATED",
               "Khách phản ánh tài xế nói chuyện cộc lốc, bảo khách 'lắm chuyện' khi khách hỏi về lộ trình; đánh giá 1 sao.",
               json.dumps(["comm:chat:19:20", "rating:DEMO_E112_4"]),
               "Nội dung ngôn từ -> chuyển chuyên viên theo quy trình, không tự động xử lý.")])
        rows(con, "trip_media", "media_id trip_id driver_ref media_type uploaded_by uploaded_at exif_time exif_lat exif_lon device_model "
             "file_hash perceptual_hash edit_flag".split(),
             [("DEMO_M112", TRIP, DRIVER, "DASHCAM_VIDEO", "DRIVER", "2026-11-17 11:05:00", TS("19:04:00"), 20.9996, 105.8082,
               "DEMO Dashcam D1", "demo" + "a1" * 30, "demo-phash-112", 0)])
        rows(con, "vehicle_registry", "plate vehicle_type vehicle_color owner assigned_driver_ref assignment_from approval_status "
             "inspection_valid_until insurance_valid_until".split(),
             [("30A-DEMO.12", "CAR_4", "Trắng", DRIVER, DRIVER, "2026-01-01 00:00:00.000000", "APPROVED",
               "2027-06-30 00:00:00.000000", "2027-06-30 00:00:00.000000")])
        rows(con, "data_source_status", "source_table driver_ref from_time to_time data_status note".split(), [
            ("communication_log", DRIVER, TS("19:00:00"), TS("19:40:00"), "FOUND", None),
            ("trip_media", DRIVER, TS("19:00:00"), TS("19:40:00"), "FOUND", "Video do tài xế tự tải lên sau khi bị khiếu nại"),
            ("call_recording", DRIVER, TS("19:00:00"), TS("19:40:00"), "NOT_COLLECTED", "Hệ thống không ghi âm cuộc gọi")])
    print(f"{db}: đã seed {CASE}")


main(sys.argv[1] if len(sys.argv) > 1 else make_url(get_settings().database_url).database)
