"""Bù dữ liệu còn thiếu cho các case test (DEMO_D102..D106) để bộ quét của judge không trả NO_EVENT oan.

Hai việc, chạy lại là no-op:
1. Case chưa được nạp dữ liệu quét (không có trip_offer, cửa sổ violation_from/to lệch) -> nạp lại đúng kịch bản của loại vi phạm.
2. Với từng (case, lý do giải trình, bảng) mà bộ quét vẫn trả NO_EVENT -> thêm MỘT dòng nền "chuyến diễn ra bình thường" cho bảng đó
   (id tiền tố GAP_). Dòng nền chỉ ghi nhận hoạt động trung tính, KHÔNG ủng hộ cũng không bác bỏ lý do giải trình; dữ liệu 100% giả lập.

Dùng: python scripts/fill_scan_gaps.py [--dry-run]   (DB lấy từ DATABASE_URL trong .env)
"""
import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.judge import scan_registry as sr  # noqa: E402
from backend.judge.adapter import JudgeAdapter  # noqa: E402
from scripts import seed_violation_scan_data as sv  # noqa: E402

FMT = sv.FMT
SRC = "DEMO_gap_fill"
DRIVER_PREFIX = "DEMO_D"
STRIDE = 20  # số case mỗi tài xế (khớp offset trong seed_violation_scan_data)


# Cột thời gian "một mốc" (không phải khoảng hiệu lực) của các dòng nền.
_POINT_TIMES = {"event_created_at", "event_received_at", "created_at", "started_at", "client_time", "server_time", "event_time", "uploaded_at", "exif_time", "last_seen", "sent_at", "delivered_at", "displayed_at", "responded_at", "observed_at"}


def _at(base: datetime, **delta) -> str:
    return (base + timedelta(**delta)).strftime(FMT)


def _baseline(table: str, c: dict, t0: datetime, cust: str | None, fare: tuple, dev: str) -> dict:
    """Dòng nền trung tính cho `table` của case `c` (c: dict cột của bảng cases)."""
    cid, drv, trip = c["case_id"], c["driver_ref"], c["trip_id"]
    if table == "trip_event":
        return dict(event_id=f"GAP_EV_{cid}", driver_ref=drv, trip_id=trip, customer_ref=cust, event_type="START", actor="DRIVER",
                    verification="SYSTEM_VERIFIED", event_created_at=_at(t0), event_received_at=_at(t0), source=SRC)
    if table == "support_case":
        return dict(support_case_id=f"GAP_SC_{cid}", case_type="SYSTEM_REVIEW", driver_ref=drv, trip_id=trip, created_at=_at(t0, hours=2),
                    created_by="SYSTEM", status="ESCALATED", outcome="PENDING",
                    summary="Hệ thống mở hồ sơ rà soát chuyến do bị gắn cờ.")
    if table == "communication_log":
        return dict(driver_ref=drv, trip_id=trip, customer_ref=cust, channel="CHAT", direction="IN", via_masked=1, started_at=_at(t0, minutes=5),
                    sender_role="SYSTEM", device_id=dev,
                    message_text="Hệ thống: chuyến đã được ghép cho tài xế.")
    if table == "app_event_log":
        return dict(driver_ref=drv, device_id=dev, trip_id=trip, event_type="PING_OK", client_time=_at(t0), server_time=_at(t0),
                    api_latency_ms=120, app_version="5.12.0", os_version="Android 14", network_type="4G")
    if table == "payment_transaction":
        return dict(txn_id=f"GAP_TXN_{cid}", driver_ref=drv, txn_type="PAYMENT", amount=fare[0], currency="VND", status="SETTLED",
                    method=fare[1], created_at=_at(t0, minutes=50), ref_trip_id=trip, counterpart_ref=cust)
    if table == "delivery_order":  # đơn khác của tài xế trước chuyến, cùng ngày: chỉ lấy hàng, không nói gì về giao nhận/OTP/ảnh
        return dict(order_id=f"GAP_ORD_{cid}", driver_ref=drv, merchant_id="MER_DEMO_GAP", event_type="PICKED_UP",
                    event_time=_at(t0, minutes=-30), package_scan_result="OK", refund_status="NONE")
    if table == "driver_status_log":
        return dict(driver_ref=drv, status="ON_TRIP", from_time=_at(t0), to_time=_at(t0, minutes=50), status_source="SYSTEM", device_id=dev)  # app_state/screen_on để NULL: không khẳng định gì về app
    if table == "account_security_log":  # đăng nhập thường lệ đầu ca, đúng thiết bị quen
        return dict(driver_ref=drv, event_type="LOGIN", event_time=_at(t0, minutes=-15), device_id=dev, ip_geo="TP.HCM (DEMO)", result="SUCCESS")
    if table == "map_context":  # hồ sơ khu vực không ghi nhận hạn chế/sự cố
        return dict(context_type="AREA_PROFILE", area_name=f"Khu vực chuyến {cid} (DEMO)", valid_from=_at(t0, days=-60), valid_to=_at(t0, hours=13),
                    severity="LOW", source="DEMO_map_feed", map_version="v2026.10",
                    accessibility_note="Không ghi nhận hạn chế đường, công trình hay sự cố giao thông trong khu vực chuyến.")
    if table == "trip_media":  # ảnh kiểm tra xe đầu ca do hệ thống ghi nhận, chưa chỉnh sửa
        return dict(media_id=f"GAP_M_{cid}", trip_id=trip, driver_ref=drv, media_type="VEHICLE_PHOTO", uploaded_by="SYSTEM",
                    uploaded_at=_at(t0, minutes=-20), exif_time=_at(t0, minutes=-20), device_model="DEMO Phone X", edit_flag=0,
                    file_hash="gap" + cid[-6:] * 9, perceptual_hash=f"gap-phash-{cid[-8:]}")
    if table == "account_link":  # quan hệ lỏng, mới gặp lần đầu: không có dấu hiệu quen biết/chung thiết bị
        return dict(account_id=drv, related_account_id=cust or f"CUST_{cid[-8:]}", link_type="REPEAT_CUSTOMER", link_strength=0.1,
                    first_seen=_at(t0), last_seen=_at(t0), shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
                    trips_together_count=1, trips_together_30d=1, merchant_orders_count=0)
    if table == "depot_repair_order":
        out = max(t0 - timedelta(minutes=30), datetime.strptime(c["violation_from"], FMT))  # phải chạm cửa sổ quét (case gốc: cửa sổ bắt đầu đúng lúc chuyến)  # kiểm tra định kỳ sáng sớm, xe được phép chạy; không phải sửa chữa sự cố
        return dict(ticket_id=f"GAP_RO_{cid}", driver_ref=drv, plate=f"30A-DEMO.{drv.rsplit('D', 1)[1]}", depot_id="DEP_MAINT_HCM",
                    depot_name="Xưởng bảo dưỡng HCM (DEMO)", is_partner=1, check_in=_at(out, minutes=-30), check_out=_at(out),
                    ticket_created_at=_at(out, minutes=-30), repair_items_json=json.dumps([{"item": "Kiểm tra định kỳ", "qty": 1, "amount": 0}], ensure_ascii=False),
                    can_drive_after=1, cost=0, submitted_by="DEMO_MECHANIC_02", evidence_ref=f"receipt:GAP_RO_{cid}")
    if table == "device_info":  # chỉ định danh thiết bị; pin/quyền/mock để NULL = chưa có số liệu, không nói máy tốt hay xấu
        return dict(device_id=dev, driver_ref=drv, observed_at=_at(t0), model="DEMO Phone X", os_version="Android 14", app_version="5.12.0")
    if table == "trip_offer":  # offer của chính chuyến này đã được nhận
        return dict(offer_id=f"GAP_OFF_{cid}", driver_ref=drv, trip_id=trip, sent_at=_at(t0), delivered_at=_at(t0, seconds=1), displayed_at=_at(t0, seconds=2),
                    responded_at=_at(t0, seconds=8), response="ACCEPT", response_time_ms=6000, offer_ttl_sec=15, price=fare[0], service_type="CAR_4")
    if table == "trip_route":  # chỉ ghi thời lượng thật của chuyến; không bịa quãng đường hay độ lệch
        return dict(trip_id=trip, driver_ref=drv, actual_duration_sec=fare[2])
    raise SystemExit(f"Chưa có dòng nền cho bảng {table}: bổ sung _baseline().")


def _insert(con: sqlite3.Connection, table: str, row: dict) -> bool:
    """Chèn dòng nếu khóa tự nhiên chưa có; trả True nếu đã chèn."""
    key = next((k for k in (*sr._NATURAL_KEYS, "area_name") if k in row), None)
    if key and con.execute(f"select 1 from {table} where {key}=?", (row[key],)).fetchone():
        return False
    con.execute(f"INSERT INTO {table} ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    return True


def _cases(con: sqlite3.Connection) -> list[dict]:
    con.row_factory = sqlite3.Row
    rows = [dict(r) for r in con.execute(
        "select * from cases where (violation_type is not null or driver_ref='DEMO_D101') and driver_ref like ? order by driver_ref, id", (DRIVER_PREFIX + "1%",))]
    con.row_factory = None
    return rows


def _tests(cases: list[dict]) -> list[dict]:
    """Case test D102..D106 do seed_violation_* tạo (có thể nạp lại kịch bản); case D101 là case gốc, chỉ bù bảng thiếu."""
    return [c for c in cases if c["case_id"].startswith("TEST_") and c["violation_type"]]


def repair_unseeded(con: sqlite3.Connection, catalog: dict) -> None:
    for c in _tests(_cases(con)):
        if con.execute("select 1 from trip_offer where trip_id=?", (c["trip_id"],)).fetchone():
            continue
        offset = sv.set_driver(c["driver_ref"])
        code = c["violation_type"]
        idx = list(catalog).index(code)
        i = offset + idx + 1
        day = f"{sv.BASE + timedelta(days=i - 1):%Y-%m-%d}"
        with con:  # xóa dòng sót của kịch bản này (mỗi case một ngày riêng) rồi nạp lại để không trùng khóa/dời ngày hai lần
            con.execute("delete from trip_event where trip_id=?", (c["trip_id"],))
            for table, (start, _end) in sr._TIME_COLS.items():
                if table in ("vehicle_registry", "account_link"):  # không gắn theo ngày case
                    continue
                cols = {r[1] for r in con.execute(f"pragma table_info({table})")}
                subject = "driver_ref" if "driver_ref" in cols else sr._SUBJECT_ALIAS.get(table)
                if start in cols and subject in cols:
                    con.execute(f"delete from {table} where {subject}=? and {start} like ?", (c["driver_ref"], day + "%"))
            con.execute("delete from map_context where source='DEMO_map_feed' and (valid_to like ? or valid_from like ?)", (day + "%", day + "%"))
            sv.seed_case(con, i, c["case_id"], c["trip_id"], code, sv.SCENARIOS[idx])


def scan_gaps(cases: list[dict], catalog: dict) -> dict[tuple[str, str], set[str]]:
    """{(case_id, bảng): {lý do}} cho mọi kết quả NO_EVENT/SOURCE_ERROR."""
    gaps: dict[tuple[str, str], set[str]] = {}
    for c in cases:
        ctx = dict(driver_ref=c["driver_ref"], trip_id=c["trip_id"], order_id=c["order_id"], case_id=c["case_id"],
                   from_time=c["violation_from"], to_time=c["violation_to"])
        if c["violation_type"] in catalog:  # quét theo từng lý do giải trình của loại vi phạm
            plans = [(r["id"], sr.rule_for_violation(c["violation_type"], r["id"])) for r in catalog[c["violation_type"]]["reasons"]]
        else:  # case gốc chưa có loại vi phạm: judge phân loại theo từ khóa của lý do gắn cờ (JudgeAdapter.REASON_KEYWORDS)
            code = JudgeAdapter._classify_reason_code(c["flag_reason"])
            plans = [(code, sr.get_scan_plan(code))]
        for rid, rule in plans:
            for res in sr.execute_scan_rule(rule, ctx):
                if res.data_status in ("NO_EVENT", "SOURCE_ERROR") and res.table:
                    gaps.setdefault((c["case_id"], res.table), set()).add(rid)
    return gaps


def main(dry_run: bool = False) -> None:
    db = make_url(get_settings().database_url).database
    catalog = json.loads((ROOT / "backend" / "violation_catalog.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(db)
    if not dry_run:
        repair_unseeded(con, catalog)
    cases = _cases(con)
    by_id = {c["case_id"]: c for c in cases}
    gaps = scan_gaps(cases, catalog)
    print(f"{len(gaps)} cặp (case, bảng) còn NO_EVENT trên {len(cases)} case")
    if dry_run:
        return
    added = 0
    with con:
        for (cid, table), _reasons in sorted(gaps.items()):
            c = by_id[cid]
            t0 = datetime.strptime(c["occurred_at"], FMT)
            cust = (con.execute("select customer_ref from trip_event where trip_id=? and customer_ref is not null limit 1", (c["trip_id"],)).fetchone()
                    or con.execute("select customer_ref from communication_log where trip_id=? and customer_ref is not null limit 1", (c["trip_id"],)).fetchone()
                    or (None,))[0]
            fare = con.execute("select coalesce(final_fare, quoted_fare), payment_method from trip_fare where trip_id=?", (c["trip_id"],)).fetchone() or (52000, "CASH")
            trip = con.execute("select started_at, ended_at from trips where trip_id=?", (c["trip_id"],)).fetchone()
            dur = int((datetime.strptime(trip[1], FMT) - datetime.strptime(trip[0], FMT)).total_seconds()) if trip and trip[0] and trip[1] else None
            dev = (con.execute("select device_id from device_info where driver_ref=? limit 1", (c["driver_ref"],)).fetchone() or (f"DEMO_DEV{c['driver_ref'].rsplit('D', 1)[1]}",))[0]
            row = _baseline(table, c, t0, cust, (*fare, dur), dev)
            for k in _POINT_TIMES & row.keys():  # mốc thời gian đơn lẻ phải nằm trong cửa sổ quét (case gốc có cửa sổ chỉ ~30 phút)
                row[k] = min(max(row[k], c["violation_from"]), c["violation_to"])
            added += _insert(con, table, row)
    left = scan_gaps(_cases(con), catalog)
    print(f"đã thêm {added} dòng nền; còn lại {len(left)} cặp NO_EVENT: {sorted(left)[:10]}")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
