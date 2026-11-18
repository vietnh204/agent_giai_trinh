"""Seed case DEMO_C113: GPS mất 52 phút nhưng xe vẫn đi ~16 km; tài xế sẽ giải trình "xe hỏng, vào kho bảo trì".

Dữ liệu 100% giả lập, kho lấy từ depot.jsonl (DEP_MAINT_HCM). Mọi số liệu (giờ, biển số, hạng mục, tiền, tọa độ)
khai báo MỘT lần ở đầu file rồi dùng chung cho DB, JSONL/CSV và ảnh biên lai, nên biên lai luôn khớp dữ liệu.
Case dừng ở AWAITING_EXPLANATION: tài xế tự nộp giải trình + ảnh biên lai qua UI (ảnh sinh ra ở data/samples/).

Dùng: python scripts/seed_gps_repair_case.py [đường_dẫn.db]  (mặc định: DATABASE_URL trong .env). Chạy lại là no-op.
"""
import csv
import json
import math
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url

from backend.config import get_settings

CASE, TRIP, DRIVER, DEV = "DEMO_C113", "DEMO_T113", "DEMO_D101", "DEMO_DEV101"
DAY, PLATE = "2026-11-14", "51H-DEMO.34"
GAP_FROM, GAP_TO = "14:12", "15:04"
DEPOT = {"id": "DEP_MAINT_HCM", "name": "Kho bảo trì TP.HCM", "lat": 10.7986, "lon": 106.6568}  # = data/*/depot.jsonl
CHECK_IN, TICKET_AT, CHECK_OUT = "15:02", "15:06", "16:35"
RO = "RO-DEMO-113"
ITEMS = [  # (hạng mục, SL, đơn giá)
    ("Thay bơm nước làm mát (water pump)", 1, 1_200_000),
    ("Nước làm mát + súc rửa két nước", 1, 280_000),
    ("Công thợ chẩn đoán và sửa chữa", 1, 400_000),
]
TOTAL = sum(q * p for _, q, p in ITEMS)
# (giờ, lat, lon, tốc độ km/h). Không có ping nào trong GAP_FROM..GAP_TO.
PINGS = [("13:20", 10.7769, 106.7009, 8), ("13:28", 10.7905, 106.7142, 36), ("13:36", 10.8050, 106.7290, 40),
         ("13:44", 10.8210, 106.7450, 42), ("13:52", 10.8380, 106.7600, 40), ("14:00", 10.8540, 106.7710, 38),
         ("14:06", 10.8660, 106.7790, 30), ("14:12", 10.8731, 106.7842, 25),
         ("15:04", 10.7987, 106.6569, 3), ("15:30", 10.7986, 106.6568, 0), ("16:36", 10.7986, 106.6568, 0)]
PLANNED = (10.9010, 106.8050)
EXPL_HINT = ("Xe báo nhiệt độ động cơ quá cao, nóng máy nên tôi phải chạy chậm về kho bảo trì để sửa. "
             "Điện thoại của tôi bị ngắt GPS trong lúc đó. Tôi gửi biên lai sửa chữa.")  # tránh từ khóa 'đổi điểm đến' của rule judge


def T(t, day=DAY):
    return f"{day} {t}:00.000000"  # định dạng của DB


def Z(t, day=DAY):
    return f"{day}T{t}:00+07:00"  # định dạng của JSONL/CSV


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


GAP_KM = km(PINGS[7][1:3], PINGS[8][1:3])
assert GAP_KM > 10, "đoạn mất GPS phải đủ dài"
assert km(PINGS[8][1:3], (DEPOT["lat"], DEPOT["lon"])) < 0.05, "ping sau gap phải nằm tại kho"
assert CHECK_IN <= TICKET_AT < CHECK_OUT and CHECK_IN <= GAP_TO, "giờ phải nhất quán"


def append(path: Path, lines: list[str], marker: str) -> None:
    if marker in path.read_text(encoding="utf-8"):
        return
    with path.open("a", encoding="utf-8", newline="") as fh:
        fh.writelines(line + "\r\n" for line in lines)


def seed_files(d: Path) -> None:
    j = lambda o: json.dumps(o, ensure_ascii=False)  # noqa: E731
    append(d / "cases.jsonl", [j({
        "case_id": CASE, "trip_id": TRIP, "driver_ref": DRIVER, "tenant_id": "DEMO_TENANT", "market": "VN",
        "use_case_code": "DEMO_TRIP_ROUTE_REVIEW", "occurred_at": Z("13:20"), "flagged_at": Z("16:50"),
        "flag_reason": f"Rà soát lý do hư hỏng xe: mất GPS {GAP_FROM}-{GAP_TO} nhưng xe vẫn di chuyển ~{GAP_KM:.0f} km",
        "flag_source": "gps_anomaly_detector", "case_version": 1, "explanation_version": 1,
        "gps_availability": "PARTIAL", "status": "AWAITING_EXPLANATION"})], f'"{CASE}"')
    append(d / "trips.jsonl", [j({
        "trip_id": TRIP, "driver_ref": DRIVER, "started_at": Z("13:20"), "ended_at": Z(GAP_TO),
        "planned_dropoff": {"lat": PLANNED[0], "lon": PLANNED[1]}, "recorded_dropoff": {"lat": DEPOT["lat"], "lon": DEPOT["lon"]},
        "status": "INTERRUPTED", "source_ref": f"demo_trip:{TRIP}"})], f'"{TRIP}"')
    append(d / "events.jsonl", [j({
        "event_id": f"DEMO_EV113_{i}", "case_id": CASE, "trip_id": TRIP, "type": typ, "occurred_at": Z(t), "actor": actor,
        "source": "maintenance_system", "verification": "SYSTEM_VERIFIED", "source_ref": f"demo_event:DEMO_EV113_{i}"})
        for i, (typ, t, actor) in enumerate([("MAINTENANCE_VISIT_CONFIRMED", CHECK_IN, "DEMO_DEPOT"),
                                             ("VEHICLE_BREAKDOWN_CONFIRMED", TICKET_AT, "DEMO_MECHANIC")], 1)], f'"{CASE}"')
    append(d / "explanations.jsonl", [j({
        "case_id": CASE, "explanation_id": "DEMO_X113", "version": 1, "submitted_at": Z("16:50"), "text": "", "evidence_ids": []})],
        f'"{CASE}"')
    gps = d / "gps.csv"
    if f",{TRIP}," not in gps.read_text(encoding="utf-8"):
        with gps.open("a", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\r\n")
            for i, (t, la, lo, _) in enumerate(PINGS, 1):
                w.writerow([f"G113_{i}", TRIP, Z(t), la, lo, 8, f"demo_gps:G113_{i}"])


def rows(con, table, cols, data):
    con.executemany(f"INSERT INTO {table} ({','.join(cols.split())}) VALUES ({','.join('?' * len(cols.split()))})", data)


def seed_db(db: str) -> None:
    con = sqlite3.connect(db)
    if con.execute("SELECT 1 FROM cases WHERE case_id=?", (CASE,)).fetchone():
        print(f"{CASE} đã có trong {db}: bỏ qua")
        return
    with con:
        rows(con, "cases", "case_id trip_id driver_ref tenant_id market use_case_code occurred_at flagged_at flag_reason flag_source "
             "case_version explanation_version gps_availability status violation_type violation_from violation_to",
             [(CASE, TRIP, DRIVER, "DEMO_TENANT", "VN", "DEMO_TRIP_ROUTE_REVIEW", T("13:20"), T("16:50"),
               f"Rà soát lý do hư hỏng xe: mất GPS {GAP_FROM}-{GAP_TO} nhưng xe vẫn di chuyển ~{GAP_KM:.0f} km",
               "gps_anomaly_detector", 1, 1, "PARTIAL", "AWAITING_EXPLANATION", "GPS_OFF_DURING_TRIP", T(GAP_FROM), T(GAP_TO))])
        rows(con, "case_trips", "case_id trip_id order_id", [(CASE, TRIP, None)])
        rows(con, "explanations", "explanation_id case_id version submitted_at text", [("DEMO_X113", CASE, 1, T("16:50"), "")])

        rows(con, "trip_event", "event_id driver_ref trip_id event_type actor verification event_created_at event_received_at "
             "event_synced_at lat lon cancel_by cancel_reason_code service_type", [
            ("DEMO_E113_1", DRIVER, TRIP, "START", "DRIVER", "SYSTEM_VERIFIED", T("13:20"), T("13:20"), T("13:20"),
             PINGS[0][1], PINGS[0][2], None, None, "DISPATCH"),
            # tài xế bấm dừng chuyến lúc 14:15 nhưng máy offline, tới 15:04 mới đồng bộ; đây là lời khai (DRIVER_ASSERTED)
            ("DEMO_E113_2", DRIVER, TRIP, "CANCEL", "DRIVER", "DRIVER_ASSERTED", T("14:15"), T(GAP_TO), T(GAP_TO),
             None, None, "DRIVER", "VEHICLE_BREAKDOWN", "DISPATCH")])
        rows(con, "trip_route", "trip_id driver_ref actual_distance_m actual_duration_sec deviation_metrics_json",
             [(TRIP, DRIVER, round(GAP_KM * 1000 * 1.25), 44 * 60,
               json.dumps({"gap_straight_km": round(GAP_KM, 1), "gps_gap": [GAP_FROM, GAP_TO]}))])
        rows(con, "driver_gps_ping", "driver_ref trip_id created_at received_at lat lon accuracy_m speed provider satellite_count "
             "is_background is_mock_flag gap_seconds device_id", [
            (DRIVER, TRIP, T(t), T(t), la, lo, 8.0, sp, "GPS", 12, 0, 0,
             None if i == 0 else (PINGS_T[i] - PINGS_T[i - 1]) * 60.0, DEV) for i, (t, la, lo, sp) in enumerate(PINGS)])
        rows(con, "driver_status_log", "driver_ref status from_time to_time status_source app_state screen_on device_id", [
            (DRIVER, "BUSY", T("13:20"), T("14:15"), "SYSTEM", "FOREGROUND", 1, DEV),
            (DRIVER, "OFFLINE", T("14:15"), T(GAP_TO), "DRIVER", "BACKGROUND", 0, DEV),
            (DRIVER, "OFFLINE", T(GAP_TO), T(CHECK_OUT), "DRIVER", "FOREGROUND", 1, DEV)])
        rows(con, "device_info", "device_id driver_ref observed_at model os_version app_version battery_level power_saving_mode "
             "location_permission background_permission network_type mock_location rooted", [
            (DEV, DRIVER, T("13:20"), "DEMO Phone X", "Android 14", "5.12.0", 88, 0, "ALWAYS", "ALLOWED", "4G", 0, 0),
            (DEV, DRIVER, T(GAP_FROM), "DEMO Phone X", "Android 14", "5.12.0", 74, 0, "OFF", "ALLOWED", "4G", 0, 0),
            (DEV, DRIVER, T(GAP_TO), "DEMO Phone X", "Android 14", "5.12.0", 61, 0, "ALWAYS", "ALLOWED", "4G", 0, 0)])
        rows(con, "app_event_log", "driver_ref device_id trip_id event_type client_time server_time error_code app_version os_version "
             "network_type", [(DRIVER, DEV, TRIP, "SYNC", T("14:15"), T(GAP_TO), None, "5.12.0", "Android 14", "OFFLINE")])
        rows(con, "vehicle_registry", "plate vehicle_type vehicle_color owner assigned_driver_ref assignment_from approval_status "
             "inspection_valid_until insurance_valid_until",
             [(PLATE, "CAR_4", "Bạc", DRIVER, DRIVER, "2026-01-01 00:00:00.000000", "APPROVED",
               "2027-05-31 00:00:00.000000", "2027-05-31 00:00:00.000000")])
        rows(con, "depot_repair_order", "ticket_id driver_ref plate depot_id depot_name is_partner depot_lat depot_lon check_in "
             "check_out ticket_created_at repair_items_json can_drive_after cost submitted_by evidence_ref", [
            (RO, DRIVER, PLATE, DEPOT["id"], DEPOT["name"], 1, DEPOT["lat"], DEPOT["lon"], T(CHECK_IN), T(CHECK_OUT), T(TICKET_AT),
             json.dumps([{"item": n, "qty": q, "unit_price": p, "amount": q * p} for n, q, p in ITEMS], ensure_ascii=False),
             1, TOTAL, "DEMO_MECHANIC_07", f"receipt:{RO}")])
        rows(con, "data_source_status", "source_table driver_ref from_time to_time data_status note", [
            ("driver_gps_ping", DRIVER, T(GAP_FROM), T(GAP_TO), "NOT_COLLECTED",
             "Không có ping trong cửa sổ; chưa rõ do thiết bị hay mạng, không có sự cố nền tảng cùng thời điểm"),
            ("depot_repair_order", DRIVER, T("13:00"), T("17:00"), "FOUND", None),
            ("app_event_log", DRIVER, T("13:00"), T("17:00"), "FOUND", None)])


def make_receipt(out: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    f = lambda s, b=False: ImageFont.truetype(f"C:/Windows/Fonts/arial{'bd' if b else ''}.ttf", s)  # noqa: E731
    img = Image.new("RGB", (900, 1180), "white")
    d = ImageDraw.Draw(img)
    y = 40
    d.text((450, y), DEPOT["name"].upper(), font=f(38, True), fill="black", anchor="mt"); y += 56
    d.text((450, y), f"Mã kho: {DEPOT['id']}  |  Đối tác bảo trì  |  Tọa độ: {DEPOT['lat']}, {DEPOT['lon']}", font=f(22), fill="black", anchor="mt"); y += 60
    d.text((450, y), "PHIẾU SỬA CHỮA / BIÊN LAI THANH TOÁN", font=f(32, True), fill="black", anchor="mt"); y += 70
    day = "14/11/2026"
    for label, val in [("Số phiếu", RO), ("Ngày", day), ("Biển số xe", PLATE), ("Tài xế", "Nguyễn Văn Hùng (DEMO_D101)"),
                       ("Giờ nhận xe", f"{CHECK_IN} {day}"), ("Giờ trả xe", f"{CHECK_OUT} {day}"),
                       ("Lập phiếu lúc", f"{TICKET_AT} {day}"),
                       ("Lý do vào kho", "Động cơ quá nhiệt (nóng máy)")]:
        d.text((50, y), f"{label}:", font=f(26, True), fill="black")
        d.text((290, y), val, font=f(26), fill="black"); y += 46
    y += 20
    d.line((50, y, 850, y), fill="black", width=2); y += 14
    for x, h in [(50, "Hạng mục"), (560, "SL"), (620, "Thành tiền (đ)")]:
        d.text((x, y), h, font=f(24, True), fill="black")
    y += 44
    d.line((50, y, 850, y), fill="black", width=1); y += 16
    for n, q, p in ITEMS:
        d.text((50, y), n, font=f(24), fill="black"); d.text((570, y), str(q), font=f(24), fill="black")
        d.text((850, y), f"{q * p:,}", font=f(24), fill="black", anchor="ra"); y += 48
    d.line((50, y, 850, y), fill="black", width=2); y += 20
    d.text((50, y), "TỔNG CỘNG", font=f(30, True), fill="black")
    d.text((850, y), f"{TOTAL:,} đ", font=f(30, True), fill="black", anchor="ra"); y += 60
    d.text((50, y), "Tình trạng sau sửa: xe chạy bình thường  |  Đã thanh toán", font=f(24), fill="black"); y += 56
    d.text((50, y), "Kỹ thuật viên: DEMO_MECHANIC_07", font=f(24), fill="black"); y += 80
    d.text((450, y), "DỮ LIỆU GIẢ LẬP - CHỈ DÙNG KIỂM THỬ (DEMO)", font=f(20), fill="gray", anchor="mt")
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)


PINGS_T = [int(t[:2]) * 60 + int(t[3:]) for t, *_ in PINGS]  # phút trong ngày, để tính gap_seconds

if __name__ == "__main__":
    seed_db(sys.argv[1] if len(sys.argv) > 1 else make_url(get_settings().database_url).database)
    seed_files(Path(get_settings().data_dir))
    make_receipt(ROOT / "data" / "test" / "samples" / "DEMO_C113_bien_lai_sua_chua.png")
    print(f"gap GPS {GAP_FROM}-{GAP_TO}: ~{GAP_KM:.1f} km đường chim bay; tổng biên lai {TOTAL:,} đ")
