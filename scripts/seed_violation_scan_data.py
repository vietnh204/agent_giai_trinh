"""Nạp dữ liệu bảng quét cho 20 case test của tài xế DEMO_D102 (scripts/seed_violation_cases.py tạo case).

Mỗi case được dời sang một ngày riêng (case 1 = 2026-10-25 ... case 20 = 2026-11-13) để dữ liệu theo tài xế + cửa sổ thời gian
không lẫn giữa các case, rồi điền các bảng quét theo các lý do của loại vi phạm đó (20_case_vi_pham_ly_do_bang_can_quet.md).
Mỗi kịch bản có cả dữ kiện ủng hộ lẫn dữ kiện mâu thuẫn cho các lý do khác nhau, nên kết quả đối chiếu không một chiều. Dữ liệu 100% giả lập.

Dùng: python scripts/seed_violation_scan_data.py [đường_dẫn.db] [driver_ref]  (mặc định: DATABASE_URL trong .env, DEMO_D102). Chạy lại là no-op.
Tài xế khác (DEMO_D103...) dùng cùng 20 kịch bản; id bản ghi lấy theo số thứ tự toàn cục (D102 = 1..20, D103 = 21..40, ...), mỗi case một ngày riêng.
"""
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402

DR, DEV, PLATE, NEW_DEV = "DEMO_D102", "DEMO_DEV102", "30A-DEMO.102", "DEMO_DEV_X102"  # main() đổi theo driver_ref
BASE = date(2026, 10, 25)
LAT0, LON0 = 10.7769, 106.7009  # tọa độ gốc (TP.HCM), 0.009 độ ~ 1 km
J = lambda o: json.dumps(o, ensure_ascii=False)  # noqa: E731
FMT = "%Y-%m-%d %H:%M:%S.%f"  # cùng định dạng với các dòng hiện có


class Ctx:
    def __init__(self, con, i, trip):
        self.con, self.i, self.trip = con, i, trip
        self.day = BASE + timedelta(days=i - 1)  # i toàn cục: mỗi case một ngày riêng (map_context chỉ lọc theo thời gian)
        self.cu = f"CUST_T{i:02d}"
        self.cols: dict[str, set[str]] = {}

    def t(self, hm: str, back_days: int = 0) -> str:  # "08:20" hoặc "08:20:30"
        hm = hm if hm.count(":") == 2 else hm + ":00"
        return f"{self.day - timedelta(days=back_days):%Y-%m-%d} {hm}.000000"

    def add(self, table: str, **kw) -> None:
        if table not in self.cols:
            self.cols[table] = {r[1] for r in self.con.execute(f"pragma table_info({table})")}
        for k, v in (("driver_ref", DR), ("trip_id", self.trip), ("device_id", DEV)):
            if k in self.cols[table] and k not in kw:
                kw[k] = v
        self.con.execute(f"INSERT INTO {table} ({','.join(kw)}) VALUES ({','.join('?' * len(kw))})", list(kw.values()))

    def gps(self, hm, dlat_km, dlon_km, speed, acc=6.0, prov="GPS", mock=0, gap=None, trip="__trip__"):
        self.add("driver_gps_ping", trip_id=self.trip if trip == "__trip__" else trip, created_at=self.t(hm),
                 received_at=self.t(hm if hm.count(":") == 2 else hm + ":02"), lat=LAT0 + dlat_km * 0.009, lon=LON0 + dlon_km * 0.009,
                 accuracy_m=acc, speed=speed, provider=prov, satellite_count=14 if prov == "GPS" else 0, is_background=0,
                 is_mock_flag=mock, gap_seconds=gap)

    def comm(self, hm, channel, direction, role, text=None, answered=None, attempt=1, masked=1, flag=None, dur=None):
        self.add("communication_log", customer_ref=self.cu, channel=channel, direction=direction, via_masked=masked, started_at=self.t(hm),
                 duration_sec=dur, answered=answered, attempt_no=attempt, sender_role=role, message_text=text, moderation_flag=flag)

    def trip_fields(self) -> dict:
        """Điểm đón/trả và loại dịch vụ cho PICKUP/COMPLETE: lấy từ offer đã nhận của chuyến; chuyến có đơn giao hàng là DISPATCH."""
        row = self.con.execute(
            "select pickup_lat, pickup_lon, dropoff_lat, dropoff_lon, service_type from trip_offer "
            "where trip_id=? and response='ACCEPT' order by sent_at limit 1", (self.trip,)).fetchone()
        if not row:
            return {}
        fields = dict(zip(("pickup_lat", "pickup_lon", "dropoff_lat", "dropoff_lon", "service_type"), row))
        if self.con.execute("select 1 from cases where trip_id=? and order_id is not null", (self.trip,)).fetchone():
            fields["service_type"] = "DISPATCH"
        return fields

    def event(self, n, hm, etype, actor="SYSTEM", ver="SYSTEM_VERIFIED", **kw):
        if etype in ("PICKUP", "COMPLETE"):  # đón/trả cần điểm đón, điểm trả và loại dịch vụ; kw truyền tay vẫn được ưu tiên
            kw = {**self.trip_fields(), **kw}
        self.add("trip_event", event_id=f"TEST_EV{self.i:02d}_{n}", customer_ref=self.cu, event_type=etype, actor=actor, verification=ver,
                 event_created_at=self.t(hm), event_received_at=kw.pop("received", self.t(hm)), case_id=kw.pop("case_id", None), **kw)

    def offer(self, n, hm, response="ACCEPT", ms=6000, trip="__trip__", displayed=True, delivered=True, **kw):
        s = hm if hm.count(":") == 2 else hm + ":00"
        d = lambda sec: self.t(f"{s[:6]}{int(s[6:]) + sec:02d}")  # noqa: E731
        self.add("trip_offer", offer_id=f"TEST_OFF{self.i:02d}_{n}", trip_id=self.trip if trip == "__trip__" else trip, sent_at=self.t(s),
                 delivered_at=d(1) if delivered else None, displayed_at=d(2) if displayed and delivered else None,
                 responded_at=d(2 + ms // 1000) if response != "TIMEOUT" else None, response=response,
                 response_time_ms=ms if response != "TIMEOUT" else None, offer_ttl_sec=15, price=kw.pop("price", 52000),
                 pickup_lat=LAT0, pickup_lon=LON0, dropoff_lat=LAT0 + 0.05, dropoff_lon=LON0 + 0.02,
                 distance_to_pickup_m=kw.pop("dist", 1100), service_type="CAR_4", **kw)

    def appevt(self, hm, etype, server=None, latency=None, code=None, net="4G", trip="__trip__", **kw):
        self.add("app_event_log", trip_id=self.trip if trip == "__trip__" else trip, event_type=etype, client_time=self.t(hm),
                 server_time=self.t(server or hm), api_latency_ms=latency, error_code=code, app_version="5.12.0",
                 os_version="Android 14", network_type=net, **kw)

    def std(self, dev=None, offer=None, route=None):
        """Dòng nền cho mọi case: thiết bị, offer đã nhận, giá cước, lộ trình."""
        d = dict(observed_at=self.t("08:00"), model="DEMO Phone X", os_version="Android 14", app_version="5.12.0",
                 battery_level=80, power_saving_mode=0, location_permission="ALWAYS", background_permission="ALLOWED",
                 notification_permission="ALLOWED", network_type="4G", last_boot_at=self.t("06:00", 1), mock_location=0, rooted=0,
                 first_seen_at=self.t("08:00", 200), linked_account_count=1)
        d.update(dev or {})
        self.add("device_info", **d)
        self.offer(0, "08:09:50", **(offer or {}))
        self.add("trip_fare", quoted_fare=52000, final_fare=52000, currency="VND", payment_method="CASH", receipt_id=f"TEST_RC{self.i:02d}")
        r = dict(actual_distance_m=5200, actual_duration_sec=2880,
                 alternative_routes_json=J([{"name": "Đường Nguyễn Văn Linh", "distance_m": 5100, "duration_sec": 2700}]),
                 deviation_metrics_json=J({"distance_diff_pct": 2.0, "duration_diff_pct": 6.7, "detour_segments": 0}))
        r.update(route or {})
        self.add("trip_route", **r)

    def mapctx(self, ctype, area, severity=None, vfrom=None, vto=None, **kw):
        self.add("map_context", context_type=ctype, area_name=area, severity=severity, valid_from=vfrom or self.t("00:00", 60), valid_to=vto or self.t("23:59"),
                 source="DEMO_map_feed", map_version="v2026.10", **kw)

    def status(self, status, f, to, src="SYSTEM", app="FOREGROUND", screen=1, **kw):
        self.add("driver_status_log", status=status, from_time=self.t(f), to_time=self.t(to) if to else None, status_source=src,
                 app_state=app, screen_on=screen, **kw)

    def support(self, n, ctype, hm, by, summary, outcome=None, **kw):
        self.add("support_case", support_case_id=f"TEST_SC{self.i:02d}_{n}", case_type=ctype, created_at=self.t(hm), created_by=by,
                 status="ESCALATED", summary=summary, outcome=outcome, **kw)

    def pay(self, n, ttype, amount, hm, status="SETTLED", cp=None, **kw):
        self.add("payment_transaction", txn_id=f"TEST_TXN{self.i:02d}_{n}", txn_type=ttype, amount=amount, currency="VND", status=status,
                 method=kw.pop("method", "WALLET"), created_at=self.t(hm), ref_trip_id=self.trip, counterpart_ref=cp or self.cu, **kw)

    def link(self, other, ltype, strength, **kw):
        self.add("account_link", account_id=DR, related_account_id=other, link_type=ltype, link_strength=strength,
                 first_seen=self.t("00:00", 120), last_seen=self.t("08:00"), **kw)

    def media(self, n, mtype, hm, **kw):
        self.add("trip_media", media_id=f"TEST_M{self.i:02d}_{n}", media_type=mtype, uploaded_by="DRIVER", uploaded_at=self.t(hm),
                 exif_time=kw.pop("exif", self.t("08:20")), exif_lat=LAT0, exif_lon=LON0, device_model="DEMO Dashcam D1", edit_flag=0,
                 file_hash="demo" + f"{self.i:02x}" * 30, perceptual_hash=kw.pop("phash", f"demo-phash-t{self.i:02d}{n}"), **kw)

    def delivery(self, etype, hm, **kw):
        self.add("delivery_order", order_id=f"TEST_ORD{self.i:02d}", merchant_id=kw.pop("merchant", "MER_DEMO_10"), event_type=etype,
                 event_time=self.t(hm), **kw)

    def repair(self, ticket_created, check_in, check_out, plate=PLATE, depot="DEP_MAINT_HCM", items=None, by="DEMO_MECHANIC_02", n=1):
        d = self.con.execute("select name,lat,lon from depot where depot_id=?", (depot,)).fetchone() or (depot, LAT0, LON0)
        self.add("depot_repair_order", ticket_id=f"TEST_RO{self.i:02d}_{n}", plate=plate, depot_id=depot, depot_name=d[0], is_partner=1,
                 depot_lat=d[1], depot_lon=d[2], check_in=check_in, check_out=check_out, ticket_created_at=ticket_created,
                 repair_items_json=J(items or [{"item": "Kiểm tra, sửa chữa theo phiếu", "qty": 1, "amount": 600000}]), can_drive_after=1,
                 cost=600000, submitted_by=by, evidence_ref=f"receipt:TEST_RO{self.i:02d}_{n}")


# ---- 20 kịch bản theo thứ tự trong violation_catalog.json ----
def s01_fake_trip(c):
    c.std(route=dict(actual_distance_m=850, actual_duration_sec=300, deviation_metrics_json=J({"distance_diff_pct": 0.0, "detour_segments": 0})))
    c.link(c.cu, "ACQUAINTANCE", 0.62, shared_device_ids_json="[]", shared_ip_count=3, shared_instrument_count=0,
           trips_together_count=17, trips_together_30d=14, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 26000, "08:58", instrument_hash="h_cu01")
    c.pay(2, "TRANSFER_IN", 26000, "09:30", instrument_hash="h_cu01")  # tiền quay lại ngay sau chuyến
    c.mapctx("AREA_PROFILE", "Khu công nghiệp Tân Bình (DEMO)", "LOW", accessibility_note="Nhiều chuyến ngắn nội khu do đặc thù khu công nghiệp")
    c.support(1, "COMPLAINT", "09:10", "SYSTEM", "Hệ thống thưởng ghi nhận 14 chuyến ngắn cùng một khách trong 30 ngày, sát mốc thưởng tuần.")


def s02_selective_cancel(c):
    c.std(offer=dict(dist=6200, price=24000))
    c.event(1, "08:24", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="CUSTOMER_REQUEST")
    c.comm("08:21", "CHAT", "IN", "CUSTOMER", "Anh ơi em đổi điểm đón sang đường khác, anh hủy chuyến giúp em nhé")
    c.mapctx("RESTRICTION", "Phố đi bộ Nguyễn Huệ (DEMO)", "MEDIUM", restriction_type="NO_STOPPING", accessibility_note="Cấm dừng đón xe giờ cao điểm")
    c.gps("08:12", 0, 0, 0.0)
    c.appevt("08:09:57", "DUPLICATE_ACTION", server="08:09:58", latency=900, code="ACCEPT_TAP_X2")
    c.offer(1, "07:50:00", response="REJECT", ms=4000, trip=None, price=30000, dist=800)  # cùng ngày từ chối nhiều offer khác
    c.offer(2, "07:55:00", response="REJECT", ms=3500, trip=None, price=28000, dist=700)


def s03_force_customer_cancel(c):
    c.std(route=dict(eta_series_json=J([["08:12", 600], ["08:18", 640], ["08:24", 610], ["08:30", 620]])))  # ETA không giảm
    c.event(1, "08:34", "CANCEL", actor="CUSTOMER", cancel_by="CUSTOMER", cancel_reason_code="WAIT_TOO_LONG")
    for hm in ("08:12", "08:18", "08:24", "08:30"):
        c.gps(hm, 0, 0, 0.0)  # đứng yên, không tiến về điểm đón
    c.comm("08:20", "CALL", "OUT", "DRIVER", answered=0, attempt=1, dur=0)
    c.comm("08:22", "CALL", "OUT", "DRIVER", answered=0, attempt=2, dur=0)
    c.comm("08:28", "CHAT", "OUT", "DRIVER", "Anh đang kẹt xe, chị hủy chuyến giúp anh nhé")
    c.mapctx("ROAD_CLOSURE", "Cổng chung cư bị chặn (DEMO)", "HIGH", vfrom=c.t("08:00"), vto=c.t("09:00"), restriction_type="NO_ACCESS")


def s04_gps_off(c):
    c.std(dev=dict(battery_level=3, last_boot_at=c.t("08:42")))
    c.gps("08:20", 1.0, 1.0, 30.0)
    c.gps("08:41", 4.0, 3.5, 32.0, gap=1260.0)  # khoảng trống 21 phút
    c.status("OFFLINE", "08:26", "08:41", app="BACKGROUND", screen=0, heartbeat_gap_sec=900)  # máy sập nguồn: không thể bật màn hình
    # chuyến gốc có ping rải đều; trong khoảng mất GPS 08:20→08:41 không được còn ping nào
    c.con.execute("delete from driver_gps_ping where trip_id=? and created_at > ? and created_at < ?", (c.trip, c.t("08:20"), c.t("08:41")))
    c.appevt("08:41:30", "APP_CRASH", code="OOM", net="OFFLINE")
    c.add("account_security_log", event_type="SESSION_EXPIRED", event_time=c.t("08:41:40"), result="REAUTH_REQUIRED")
    c.event(1, "08:41", "GPS_SIGNAL_LOSS_CONFIRMED")
    c.mapctx("TUNNEL", "Hầm Thủ Thiêm (DEMO)", "LOW", gps_quality_zone=1, accessibility_note="Mất sóng GPS và 4G trong hầm")


def s05_gps_spoofing(c):
    c.std(dev=dict(mock_location=1, rooted=1, attestation_result="FAIL", model="DEMO Phone Old A5"))
    c.gps("08:30:00", 1.0, 1.0, 30.0)
    c.gps("08:30:02", 19.0, 22.0, 420.0, acc=3.0, mock=1)  # nhảy ~28 km trong 2 giây
    c.gps("08:30:04", 1.0, 1.1, 30.0)
    c.mapctx("GPS_QUALITY_ZONE", "Cụm nhà cao tầng Landmark (DEMO)", "LOW", gps_quality_zone=1, accessibility_note="GPS trôi giữa các tòa nhà cao tầng")


def s06_account_sharing(c):
    c.std()
    c.add("device_info", device_id=NEW_DEV, observed_at=c.t("08:05"), model="DEMO Phone Y", os_version="Android 13",
          app_version="5.12.0", battery_level=64, location_permission="ALWAYS", network_type="4G", mock_location=0, rooted=0,
          first_seen_at=c.t("07:50"), linked_account_count=3)
    c.add("account_security_log", event_type="LOGIN_NEW_DEVICE", event_time=c.t("08:04"), device_id=NEW_DEV, ip="10.20.30.40",
          ip_geo="Bình Dương (DEMO)", result="SUCCESS")
    c.add("account_security_log", event_type="FACE_VERIFY", event_time=c.t("08:05"), device_id=NEW_DEV, result="FAIL",
          failure_reason="LOW_LIGHT", face_match_score=0.31, liveness_score=0.88, attempt_count=3)
    c.status("ONLINE", "08:05", "11:00", src="DRIVER", shift_id="SHIFT_B", device_id=NEW_DEV)


def s07_route_deviation(c):
    c.std(route=dict(actual_distance_m=9400, actual_duration_sec=2700,
                     alternative_routes_json=J([{"name": "Điện Biên Phủ", "distance_m": 6700, "duration_sec": 1500}]),
                     deviation_metrics_json=J({"distance_diff_pct": 40.3, "duration_diff_pct": 80.0, "detour_segments": 2})))
    c.mapctx("ROAD_CLOSURE", "Đường Điện Biên Phủ ngập (DEMO)", "HIGH", vfrom=c.t("07:30"), vto=c.t("10:00"))
    c.event(1, "08:25", "ROAD_CLOSURE_CONFIRMED")
    c.comm("08:27", "CHAT", "IN", "CUSTOMER", "Anh ghé tiệm thuốc đầu đường giúp em rồi đi tiếp nha")
    c.gps("08:28", 2.5, 2.0, 0.0)  # dừng ngoài lộ trình, khách đòi ghé điểm phụ
    c.gps("08:31", 2.5, 2.0, 0.0)
    c.appevt("08:20", "MAP_MISMATCH_REPORT", code="NO_ROAD_SEGMENT")


def s08_customer_misconduct(c):
    c.std()
    c.comm("08:29", "CHAT", "IN", "CUSTOMER", "Tài xế kiểu gì mà lái ẩu, tôi sẽ cho 1 sao rồi báo cáo, liệu hồn")
    c.comm("08:31", "CHAT", "OUT", "DRIVER", "Chị nói chuyện cho đàng hoàng, đừng có lắm chuyện", flag="INAPPROPRIATE_LANGUAGE")
    c.event(1, "08:31", "CHAT_MODERATION_FLAGGED")
    c.event(2, "09:00", "RATING", actor="CUSTOMER", rating=1)
    c.support(1, "COMPLAINT", "09:05", "CUSTOMER", "Khách phản ánh tài xế nói chuyện cộc lốc; tài xế báo khách đã đe dọa trước. Đánh giá 1 sao.",
              evidence_refs_json=J([f"comm:chat:08:31", f"rating:TEST_EV{c.i:02d}_2"]))
    c.media(1, "DASHCAM_VIDEO", "10:00")


def s09_safety_violation(c):
    c.std(dev=dict(model="DEMO Phone Old A5"))
    c.gps("08:24", 1.0, 1.0, 78.0, gap=90.0)
    c.gps("08:26", 1.9, 2.0, 81.0, gap=120.0)  # ping thưa (90-120 s) nên tốc độ tính ra không chắc chắn
    c.gps("08:28", 2.8, 3.0, 76.0, gap=120.0)
    c.mapctx("SPEED_ZONE", "Đại lộ Trường Chinh (DEMO)", "LOW", vfrom=c.t("00:00", 3), speed_limit_kmh=60,
             accessibility_note="Giới hạn mới 80 km/h từ 3 ngày trước, bản đồ phiên bản v2026.10 vẫn ghi 60 km/h")
    c.add("vehicle_registry", plate="51H-DEMO.09", vehicle_type="CAR_4", owner=DR, assigned_driver_ref=DR, assignment_from=c.t("00:00", 30),
          approval_status="APPROVED", inspection_valid_until=c.t("00:00", 1), insurance_valid_until=c.t("00:00", -300),
          document_submitted_at=c.t("10:00", 2), change_request_status="RENEWAL_PENDING")
    c.appevt("08:00", "DOC_SYNC_FAIL", code="INSPECTION_RENEWAL_NOT_SYNCED", trip=None)
    c.comm("08:23", "CHAT", "IN", "CUSTOMER", "Em đi 4 người nha anh, có thêm bạn em ở điểm đón")
    c.media(1, "DASHCAM_VIDEO", "10:00", exif=c.t("08:27"))


def s10_delivery_false_confirm(c):
    c.std()
    ord_ = f"TEST_ORD{c.i:02d}"
    c.con.execute("update cases set order_id=? where trip_id=?", (ord_, c.trip))
    c.con.execute("update case_trips set order_id=? where trip_id=?", (ord_, c.trip))
    c.delivery("PICKED_UP", "08:15", driver_lat=LAT0, driver_lon=LON0, address_original="25 Lê Lợi, Q.1 (DEMO)", package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", driver_lat=LAT0 + 0.0108, driver_lon=LON0, address_original="25 Lê Lợi, Q.1 (DEMO)",
               address_changed="40 Pasteur, Q.1 (DEMO)", address_changed_at=c.t("08:30"), otp_result="NOT_VERIFIED", proof_type=None,
               receiver_confirmation="THIRD_PARTY", package_scan_result="MISSING_ITEM", refund_status="NONE", merchant_complaint_ref="MC_DEMO_10")
    c.comm("08:48", "CALL", "OUT", "DRIVER", answered=0, attempt=1, dur=0)
    c.comm("08:49", "CALL", "OUT", "DRIVER", answered=0, attempt=2, dur=0)
    c.comm("08:47", "CHAT", "IN", "CUSTOMER", "Anh để hàng ở bảo vệ giúp em, tòa nhà không cho xe vào")
    c.gps("08:50", 1.2, 0.0, 0.0)
    c.mapctx("RESTRICTION", "Tòa nhà không cho xe vào (DEMO)", "MEDIUM", restriction_type="NO_ACCESS")
    c.support(1, "COMPLAINT", "10:00", "CUSTOMER", "Khách báo chưa nhận được hàng dù trạng thái đã giao.")


def s11_offline_movement(c):
    c.std()
    c.status("ONLINE", "08:10", "09:00", src="DRIVER")
    c.status("OFFLINE", "09:00", "09:40", src="DRIVER", app="BACKGROUND", screen=0)
    for k, hm in enumerate(("09:05", "09:15", "09:25", "09:35")):
        c.gps(hm, 1.0 + k * 1.2, 1.0 + k * 0.8, 35.0, trip=None)  # xe vẫn chạy khi đang offline
    c.mapctx("CHARGING_STATION", "Trạm sạc VinFast Quận 7 (DEMO)", "LOW", accessibility_note="POI trạm sạc")
    c.repair(c.t("09:32"), c.t("09:30"), c.t("10:10"), depot="DEP_EV_HCM", items=[{"item": "Sạc pin", "qty": 1, "amount": 120000}])
    c.appevt("09:00", "SESSION_LOST", code="TOKEN_REFRESH_FAIL")
    c.add("account_security_log", event_type="FORCED_LOGOUT", event_time=c.t("09:00"), result="SESSION_REVOKED")


def s12_accept_then_cancel(c):
    c.std(dev=dict(battery_level=9, last_boot_at=c.t("08:12")), offer=dict(ms=3000))
    c.event(1, "08:11", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="DRIVER_CANCEL")
    c.appevt("08:10:02", "API_TIMEOUT", server="08:10:09", latency=7000, code="HTTP_504")
    c.add("account_security_log", event_type="SESSION_RESTART", event_time=c.t("08:12"), result="SUCCESS")
    c.repair(c.t("08:40"), c.t("08:30"), c.t("09:15"), by="DRIVER", n=1)  # phiếu tạo sau sự kiện
    c.support(1, "VEHICLE_BREAKDOWN", "08:35", "DRIVER", "Tài xế báo xe hỏng sau khi nhận chuyến.")
    for n, hm in enumerate(("08:14", "08:20", "08:26"), 1):  # nhận rồi hủy lặp lại trong thời gian ngắn
        c.offer(n, hm + ":00", ms=2500, trip=None)
        c.event(n + 1, hm, "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="DRIVER_CANCEL", trip_id=None)


def s13_idle_online(c):
    c.std()
    c.status("ONLINE", "08:10", "11:30", src="DRIVER", screen=0, heartbeat_gap_sec=5)
    c.status("IN_QUEUE", "09:00", "09:30", queue_id="Q_TSN", queue_zone="Hàng đợi sân bay Tân Sơn Nhất (DEMO)")
    for hm in ("08:10", "08:40", "09:10", "09:40", "10:10"):
        c.gps(hm, 0, 0, 0.0, trip=None)
    c.offer(1, "08:20:00", response="TIMEOUT", trip=None)  # có offer hiển thị mà không phản hồi
    c.offer(2, "09:45:00", response="TIMEOUT", trip=None, displayed=False, delivered=False)
    c.appevt("10:15", "FOREGROUND_KEPT_AWAKE", trip=None)


def s14_bot_auto_accept(c):
    c.std(dev=dict(automation_flag=1))
    for n, (hm, ms) in enumerate((("07:30:00", 182), ("07:40:00", 185), ("07:50:00", 190), ("08:00:00", 181), ("08:05:00", 188), ("08:07:00", 184)), 1):
        c.offer(n, hm, ms=ms, trip=None)  # phản hồi ~0,18 s, rất đồng đều
    c.appevt("07:28", "ACCESSIBILITY_SERVICE_ENABLED", code="com.demo.autoclick", trip=None)


def s15_premature_status(c):
    c.std()
    c.event(1, "08:20", "PICKUP", actor="DRIVER", ver="DRIVER_ASSERTED", received=c.t("08:20:05"), event_synced_at=c.t("08:45"),
            lat=LAT0 + 0.0072, lon=LON0, pickup_lat=LAT0, pickup_lon=LON0)  # bấm đã đón khi còn cách ~800 m
    c.gps("08:20", 0.8, 0.0, 5.0, acc=38.0)
    c.gps("08:24", 0.0, 0.0, 0.0)
    c.comm("08:21", "CHAT", "IN", "CUSTOMER", "Em đứng ở đầu ngõ, anh chờ em ở cổng nhé")
    c.appevt("08:20", "SYNC", server="08:45", net="OFFLINE")
    c.appevt("08:20:01", "MISCLICK_STATUS", code="PICKUP_TAP")
    c.mapctx("ACCESS_NOTE", "Ngõ hẹp 12 Nguyễn Trãi (DEMO)", "LOW", accessibility_note="Xe không vào được, đón ở đầu ngõ", gps_quality_zone=1)


def s16_unregistered_vehicle(c):
    c.std()
    c.add("vehicle_registry", plate="51H-DEMO.77", vehicle_type="CAR_4", owner="DEMO_OWNER_2", assigned_driver_ref=DR,
          assignment_from=c.t("07:30"), approval_status="PENDING", temporary_approval_from=c.t("07:30"), temporary_approval_to=c.t("07:30", -2),
          change_request_status="PENDING", change_request_at=c.t("09:00", 1), rental_contract_ref="RENT_DEMO_77")
    c.repair(c.t("17:10", 1), c.t("17:00", 1), c.t("11:00"))  # xe chính vào xưởng từ hôm trước
    c.appevt("07:20", "VEHICLE_CHANGE_SUBMITTED", code="PLATE_51H-DEMO.77", trip=None)


def s17_false_fee_claim(c):
    c.std()
    prev = f"TEST_PREV_CLEAN_{c.i:02d}"  # media_id là khóa duy nhất: phải riêng cho từng case
    c.media(1, "VEHICLE_PHOTO", "09:00", phash="ph-clean-17", similar_media_ids_json=J([prev]))
    c.add("trip_media", media_id=prev, trip_id=None, media_type="VEHICLE_PHOTO", uploaded_by="DRIVER", uploaded_at=c.t("09:00", 12),
          exif_time=c.t("08:30", 12), perceptual_hash="ph-clean-17", edit_flag=0, file_hash="demo" + "17" * 30)
    c.pay(1, "FEE_CLAIM", 150000, "09:00", status="PENDING", refund_reason="CLEANING_FEE", method="CASH")
    c.pay(2, "PAYMENT", 52000, "08:58", status="FAILED", gateway_error_code="GW_504")
    c.con.execute("update trip_fare set adjustments_json=? where trip_id=?",
                  (J([{"type": "CLEANING_FEE", "amount": 150000, "status": "CLAIMED"}]), c.trip))
    c.support(1, "FEE_DISPUTE", "09:20", "DRIVER", "Tài xế yêu cầu phí vệ sinh 150.000đ; khách phản đối, nói xe không bẩn.")
    c.appevt("08:58", "PAYMENT_STATUS_MISMATCH", code="GW_504")


def s18_offer_timeout(c):
    c.std(dev=dict(notification_permission="DENIED", background_permission="RESTRICTED"))
    for n, (hm, delivered) in enumerate((("08:01:00", False), ("08:03:00", True), ("08:05:00", True), ("08:30:00", False), ("08:40:00", True)), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None, delivered=delivered, price=25000, dist=900, expired_at=c.t(f"{hm[:6]}{int(hm[6:]) + 15:02d}"))
    c.gps("08:03", 0.5, 0.5, 55.0, trip=None)  # offer hiển thị khi đang chạy 55 km/h
    c.status("ONLINE", "08:00", "09:00", src="DRIVER")
    c.appevt("08:01", "PUSH_NOT_DELIVERED", code="FCM_UNAVAILABLE", net="3G", trip=None)


def s19_collusion(c):
    c.std()
    for other in (c.cu, "ACC_PARTNER_19"):
        c.link(other, "SHARED_DEVICE", 0.91, shared_device_ids_json=J(["DEV_SHARED_19"]), shared_ip_count=12, shared_instrument_count=2,
               trips_together_count=40, trips_together_30d=18, merchant_orders_count=15)
    for n in (1, 2, 3):
        c.pay(n, "REFUND", 45000, f"09:{n * 10:02d}", cp="ACC_PARTNER_19", refund_reason="MISSING_ITEM")
        c.delivery("REFUNDED", f"09:{n * 10:02d}", merchant="MER_DEMO_19", refund_status="REFUNDED", package_scan_result="MISSING_ITEM")
    c.event(1, "08:58", "COMPLETE")


def s20_customer_data_abuse(c):
    c.std()
    c.comm("09:00", "CHAT", "IN", "CUSTOMER", "Anh ơi em bỏ quên cái ví trên xe, anh gọi lại giúp em")
    for n, hm in enumerate(("09:05", "09:20", "09:40", "10:00"), 1):
        c.comm(hm, "CALL", "OUT", "DRIVER", answered=int(n % 2), attempt=n, masked=0, dur=30 if n % 2 else 0)  # gọi trực tiếp ngoài masked call
    c.comm("09:42", "CHAT", "OUT", "DRIVER", "Chị cho anh xin số Zalo nhé", masked=0)
    c.support(1, "LOST_ITEM", "09:00", "CUSTOMER", "Khách báo quên ví trên xe và nhờ tài xế liên hệ lại.", outcome="PENDING")
    c.link(c.cu, "ACQUAINTANCE", 0.2, shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
           trips_together_count=1, trips_together_30d=1, merchant_orders_count=0)


SCENARIOS = [s01_fake_trip, s02_selective_cancel, s03_force_customer_cancel, s04_gps_off, s05_gps_spoofing, s06_account_sharing,
             s07_route_deviation, s08_customer_misconduct, s09_safety_violation, s10_delivery_false_confirm, s11_offline_movement,
             s12_accept_then_cancel, s13_idle_online, s14_bot_auto_accept, s15_premature_status, s16_unregistered_vehicle,
             s17_false_fee_claim, s18_offer_timeout, s19_collusion, s20_customer_data_abuse]


def shift(con, table, cols, where, args, delta):
    """Dời các cột thời gian của dòng khớp where đi delta."""
    for rid, *vals in con.execute(f"select id,{','.join(cols)} from {table} where {where}", args).fetchall():
        new = [(datetime.strptime(v, FMT) + delta).strftime(FMT) if v else v for v in vals]
        con.execute(f"update {table} set {','.join(c + '=?' for c in cols)} where id=?", new + [rid])


def set_driver(driver_ref: str) -> int:
    """Đặt tài xế đang nạp (các hằng DR/DEV/... là global); trả về offset số thứ tự case toàn cục."""
    global DR, DEV, PLATE, NEW_DEV
    num = int(driver_ref.rsplit("D", 1)[1])  # DEMO_D103 -> 103
    DR, DEV, PLATE, NEW_DEV = driver_ref, f"DEMO_DEV{num}", f"30A-DEMO.{num}", f"DEMO_DEV_X{num}"
    return (num - 102) * 20


def seed_case(con, i: int, case_id: str, trip: str, code: str, fn) -> None:
    """Dời dữ liệu của một case sang ngày riêng (số thứ tự toàn cục i) rồi điền kịch bản `fn`."""
    c = Ctx(con, i, trip)
    started = datetime.strptime(con.execute("select started_at from trips where trip_id=?", (trip,)).fetchone()[0], FMT)
    delta = datetime.combine(c.day, started.time()) - started
    shift(con, "trips", ["started_at", "ended_at"], "trip_id=?", (trip,), delta)
    shift(con, "trip_event", ["event_created_at", "event_received_at", "event_synced_at", "wait_started_at"], "trip_id=?", (trip,), delta)
    shift(con, "driver_gps_ping", ["created_at", "received_at"], "trip_id=?", (trip,), delta)
    # occurred_at = giờ sự việc thật (lúc bắt đầu chuyến); cửa sổ quét của judge là violation_from..violation_to,
    # gói đúng trong ngày của case.
    con.execute("update cases set occurred_at=?, flagged_at=?, violation_from=?, violation_to=? where case_id=?",
                ((started + delta).strftime(FMT), c.t("10:20"), c.t("07:00"), c.t("10:20"), case_id))
    fn(c)
    print(f"{i:3d} {code:<24} {case_id} -> {c.day}")


def main(db: str, driver_ref: str = "DEMO_D102", scenarios=None) -> None:
    scenarios = scenarios or SCENARIOS
    offset = set_driver(driver_ref)
    catalog = json.loads((ROOT / "backend" / "violation_catalog.json").read_text(encoding="utf-8"))
    assert len(catalog) == len(scenarios), "kịch bản phải khớp 20 loại vi phạm trong catalog"
    con = sqlite3.connect(db)
    cases = {r[2]: (r[0], r[1]) for r in con.execute(
        "select case_id,trip_id,violation_type from cases where driver_ref=? and violation_type is not null order by id", (DR,))}
    if set(cases) != set(catalog):
        sys.exit(f"{DR} chưa có đủ 20 case theo loại vi phạm: chạy scripts/seed_violation_cases.py trước.")
    if con.execute("select 1 from device_info where driver_ref=? and device_id=?", (DR, DEV)).fetchone():
        print(f"{DR} đã có dữ liệu quét trong {db}: bỏ qua")
        return
    with con:  # một transaction: lỗi giữa chừng thì không để dữ liệu dở dang
        Ctx(con, offset + 1, "").add("vehicle_registry", plate=PLATE, vehicle_type="CAR_4", vehicle_color="Trắng", owner=DR, assigned_driver_ref=DR,
                            assignment_from="2026-01-01 00:00:00.000000", approval_status="APPROVED",
                            inspection_valid_until="2027-06-30 00:00:00.000000", insurance_valid_until="2027-06-30 00:00:00.000000")
        for i, (code, fn) in enumerate(zip(catalog, scenarios), 1):
            case_id, trip = cases[code]
            seed_case(con, offset + i, case_id, trip, code, fn)
    print(f"{db}: đã nạp dữ liệu quét cho 20 case của {DR}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else make_url(get_settings().database_url).database, *sys.argv[2:3])
