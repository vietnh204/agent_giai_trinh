"""80 case test mới (4 biến thể x 20 loại vi phạm) cho DEMO_D103..D106, KHÔNG sao chép 20 case của DEMO_D102.

Mỗi loại vi phạm trong 20_case_vi_pham_ly_do_bang_can_quet.md có 3-8 lý do giải trình. Mỗi biến thể xoay quanh MỘT lý do cụ thể
(FOCUS) và có dữ liệu quét riêng, dựng sao cho dữ liệu hệ thống ủng hộ (S), mâu thuẫn (C) hoặc không đủ để kết luận (I) về lý do đó.
FOCUS chỉ là ghi chú ý đồ khi dựng dữ liệu, KHÔNG phải nhãn vàng: chưa có gold_labels, chưa có evidence.

Dùng: python scripts/seed_violation_cases.py DEMO_D103 "Tên" 1     (tạo 20 case cho biến thể 1; biến thể k = DEMO_D10(2+k))
      python scripts/seed_violation_variants.py data/test.db DEMO_D103   (nạp dữ liệu quét; chạy lại là no-op)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import seed_violation_scan_data as S  # noqa: E402
from seed_violation_scan_data import J, LAT0, LON0  # noqa: E402

# mã loại -> [(số thứ tự lý do trong catalog, S/C/I) cho biến thể 1..4]
FOCUS = {
    "FAKE_TRIP": [(1, "S"), (2, "C"), (3, "S"), (3, "I")],
    "SELECTIVE_CANCEL": [(4, "S"), (3, "C"), (5, "S"), (8, "I")],
    "FORCE_CUSTOMER_CANCEL": [(2, "S"), (4, "C"), (5, "S"), (6, "I")],
    "GPS_OFF": [(2, "S"), (4, "C"), (3, "S"), (5, "I")],
    "GPS_SPOOFING": [(2, "S"), (3, "C"), (1, "I"), (3, "S")],
    "ACCOUNT_SHARING": [(1, "S"), (3, "S"), (4, "C"), (2, "I")],
    "ROUTE_DEVIATION": [(3, "S"), (5, "C"), (4, "I"), (2, "S")],
    "CUSTOMER_MISCONDUCT": [(1, "S"), (3, "C"), (2, "I"), (1, "C")],
    "SAFETY_VIOLATION": [(1, "S"), (3, "S"), (5, "C"), (4, "I")],
    "DELIVERY_FALSE_CONFIRM": [(1, "S"), (5, "C"), (4, "S"), (6, "I")],
    "OFFLINE_MOVEMENT": [(1, "S"), (2, "S"), (4, "C"), (5, "I")],
    "ACCEPT_THEN_CANCEL": [(1, "S"), (2, "C"), (3, "I"), (4, "S")],
    "IDLE_ONLINE": [(2, "S"), (4, "S"), (3, "C"), (6, "I")],
    "BOT_AUTO_ACCEPT": [(2, "S"), (3, "C"), (1, "S"), (1, "I")],
    "PREMATURE_STATUS": [(1, "S"), (2, "S"), (4, "C"), (6, "I")],
    "UNREGISTERED_VEHICLE": [(2, "S"), (3, "S"), (3, "C"), (1, "I")],
    "FALSE_FEE_CLAIM": [(1, "S"), (3, "C"), (4, "S"), (2, "I")],
    "OFFER_TIMEOUT": [(2, "S"), (3, "C"), (4, "S"), (1, "C")],
    "COLLUSION": [(1, "S"), (2, "I"), (3, "S"), (3, "C")],
    "CUSTOMER_DATA_ABUSE": [(1, "S"), (3, "C"), (4, "S"), (1, "I")],
}

# Lý do bị gắn cờ của từng case, theo thứ tự 20 loại và theo biến thể 1..4.
FLAGS_V = [
    [  # biến thể 1
        "Nghi tạo cuốc ảo: cặp tài xế - khách lặp lại, chuyến 6,2 km phát sinh sát mốc thưởng tuần",
        "Hủy chuyến sau 15 phút chờ ở điểm đón, tỷ lệ hủy tuần này cao hơn baseline",
        "Tài xế gọi khách 3 lần không được, khách hủy sau khi chờ lâu, nghi không nỗ lực đến đón",
        "Mất tín hiệu GPS 16 phút giữa chuyến, trùng đoạn khách phản ánh xe đi lòng vòng",
        "Chất lượng GPS kém, tọa độ trôi liên tục giữa chuyến, nghi can thiệp vị trí",
        "Đăng nhập từ thiết bị mới đầu ca, hệ thống cảnh báo đổi thiết bị",
        "Quãng đường thực tế dài hơn lộ trình gợi ý 30%, xe dừng ngoài lộ trình 5 phút",
        "Khách khiếu nại hai bên to tiếng về điểm đón, tài xế bị gắn cờ thái độ",
        "Tốc độ tính từ GPS lên tới 79 km/h trong khi giới hạn là 60 km/h",
        "Bấm đã giao hàng nhưng khách báo chưa nhận được hàng",
        "Tài khoản offline nhưng xe di chuyển liên tục 30 phút",
        "Nhận chuyến rồi hủy sau 30 giây, nghi ưu tiên nền tảng khác",
        "Online hơn 3 giờ nhưng xe đứng yên, không phản hồi offer",
        "Thời gian nhận chuyến khoảng 0,2 giây và đều như nhau, nghi dùng công cụ tự nhận",
        "Bấm đã đón khách khi xe còn cách điểm đón khoảng 100 m, GPS có sai số lớn",
        "Biển số xe chạy chuyến không khớp xe đã đăng ký",
        "Yêu cầu phí vệ sinh 80.000đ, cần đối chiếu ảnh và phản ánh của khách",
        "Để hết thời gian 4 offer liên tiếp mà không bấm từ chối",
        "Chuyến lặp lại giữa tài xế và một khách quen, thanh toán bằng thẻ, nghi thông đồng",
        "Khách báo bị tài xế liên hệ sau chuyến để trả đồ bỏ quên, cần kiểm tra cách liên hệ",
    ],
    [  # biến thể 2
        "Nghi tạo cuốc ảo: 22 chuyến ngắn cùng một khách trong 30 ngày, tiền quay lại sau chuyến",
        "Hủy chuyến bất thường: điểm đón cách tài xế chưa tới 1,2 km nhưng vẫn hủy sau khi thấy giá thấp",
        "Khách hủy chuyến vì chờ lâu, xe đứng yên cách điểm đón 3 km, nghi ép khách hủy",
        "Mất tín hiệu GPS 21 phút giữa chuyến, quyền vị trí bị thu hồi nhiều lần trong ca",
        "Tọa độ nhảy 28 km trong 10 giây, thiết bị bật mock location",
        "Xác thực khuôn mặt thất bại 3 lần từ thiết bị đăng nhập ở khu vực khác",
        "Quãng đường dài hơn lộ trình hợp lý 46%, không có sự kiện khách quan nào giải thích",
        "Khách đánh giá 1 sao, kèm video dashcam do tài xế gửi để giải trình",
        "Tài xế bị ghi nhận chở 5 người trong chuyến xe 4 chỗ",
        "Bấm đã giao hàng, hệ thống không thấy yêu cầu hủy đơn từ khách",
        "Tài khoản offline nhưng xe chạy liên tục 50 phút, không có phiếu sạc hay bảo dưỡng trùng thời điểm",
        "Nhận chuyến rồi hủy sau 1 phút và nhận ngay một chuyến khác",
        "Online 3 giờ 20 phút trong hàng đợi của bến xe, không nhận offer nào",
        "Nhận chuyến trong 0,12-0,15 giây, 8 lần liên tiếp, thiết bị có ứng dụng tự động",
        "Bấm đã đón khách khi xe còn cách điểm đón 150 m, khách nhắn đứng bên kia đường",
        "Xe chạy chuyến mang biển số chưa được phê duyệt, phê duyệt tạm thời đang có hiệu lực",
        "Yêu cầu phí 30.000đ vì khách trả thiếu tiền mặt",
        "Để hết thời gian 4 offer liên tiếp trong khi trạng thái mạng ổn định",
        "Giao dịch hoàn tiền có đối chiếu quét hàng, cần kiểm tra mối liên hệ giữa các bên",
        "Khách báo tài xế gọi nhiều lần sau chuyến dù chuyến và thanh toán đã hoàn tất",
    ],
    [  # biến thể 3
        "Nghi tạo cuốc ảo: nhiều chuyến ngắn tại bến xe, cùng một khách quen",
        "Hủy chuyến bất thường sau khi nhận: tài xế báo xe gặp sự cố ngay đầu chuyến",
        "Khách hủy chuyến sau 28 phút chờ, xe di chuyển rất chậm trong lúc ùn tắc",
        "Mất tín hiệu GPS 6 phút giữa chuyến, ứng dụng ghi nhận phiên đăng nhập hết hạn",
        "Tọa độ nhảy 3 km trong 10 giây giữa chuyến, không rõ nguyên nhân",
        "Xác thực khuôn mặt thất bại 3 lần, thiết bị đăng nhập có liên kết nhiều tài khoản",
        "Quãng đường dài hơn lộ trình gợi ý 38%, tài xế báo bản đồ sai",
        "Khách khiếu nại tài xế nói chuyện cộc lốc; tài xế báo khách đã đe dọa trước",
        "Kiểm định xe đã hết hạn 20 ngày vẫn chạy chuyến",
        "Bấm đã giao hàng nhưng quán báo thiếu món khi tài xế lấy hàng",
        "Tài khoản offline nhưng xe chạy liên tục 50 phút, phiếu sửa xe tạo sau thời điểm xe chạy",
        "Nhận chuyến rồi hủy: khách gọi điện cho tài xế, không có ghi nhận hủy từ khách trên ứng dụng",
        "Online hơn 3 giờ nhưng xe đứng yên trong lúc vẫn có nhiều offer hết thời gian",
        "Thời gian nhận chuyến dao động 0,4-2,1 giây, tài xế quen thao tác nhanh",
        "Bấm đã đón khách khi xe còn cách điểm đón 800 m, không có dấu hiệu bấm nhầm",
        "Xe chạy chuyến mang biển số có phê duyệt tạm thời đã hết hạn trước chuyến",
        "Yêu cầu phí cho khách; ứng dụng báo cổng thanh toán lỗi khi chốt chuyến",
        "Để hết thời gian 3 offer khi đang thực hiện chuyến khác",
        "Hoàn tiền do quán giao thiếu hàng, cần kiểm tra tính hợp lệ của hoàn tiền",
        "Khách phản ánh quen biết tài xế từ trước, được liên hệ lại sau chuyến",
    ],
    [  # biến thể 4
        "Nghi tạo cuốc ảo: 9 chuyến ngắn trong 30 ngày với cùng một khách, không có dữ liệu khu vực",
        "Hủy chuyến bất thường: tài xế báo sự cố sức khỏe nhưng vẫn online sau đó",
        "Khách hủy do chọn sai điểm đón; xe đứng gần điểm đón nhưng GPS sai số lớn",
        "Mất tín hiệu GPS 20 phút giữa chuyến, thiết bị có dấu hiệu khởi động lại",
        "Ping GPS đến máy chủ theo lô sau 5 phút, tọa độ liên tục nhưng nghi trễ dữ liệu",
        "Xác thực khuôn mặt thất bại không rõ lý do, điểm khớp thấp",
        "Quãng đường dài hơn lộ trình 22%, khách nhắn yêu cầu đi đường khác",
        "Khách đánh giá 1 sao, tin nhắn của tài xế bị gắn cờ ngôn từ không phù hợp",
        "Phanh gấp mạnh lúc 08:26, tốc độ giảm từ 76 xuống 12 km/h trong 2 giây",
        "Bấm đã giao hàng nhưng ở cách địa chỉ khách 1,2 km, OTP chưa xác thực",
        "Tài khoản offline nhưng xe di chuyển liên tục, tài xế báo người nhà mượn xe",
        "Nhận chuyến rồi hủy sau 10 phút, tài xế báo xe hỏng",
        "Online hơn 3 giờ, màn hình tắt, xe đứng yên, không có dữ liệu giải thích",
        "Thời gian nhận chuyến 0,26-0,33 giây, rất đều, chưa có dấu hiệu công cụ tự động",
        "Bấm hoàn thành chuyến khi xe cách điểm trả đã ghim 1,4 km",
        "Xe chạy chuyến mang biển số khác, xe chính có phiếu sửa chưa rõ thời gian",
        "Yêu cầu phí vệ sinh 100.000đ, tài xế nói đã vệ sinh ở tiệm ngoài hệ thống",
        "Để hết thời gian 3 offer liên tiếp trong khi xe đứng yên",
        "Ba lần hoàn tiền về tài khoản liên kết với tài xế dù quán xác nhận giao đủ hàng",
        "Khách báo bị tài xế gọi lại nhiều lần ngoài masked call để đòi trả đồ bỏ quên",
    ],
]


def ping(c, hm, rec, dlat, dlon, speed, acc=6.0, prov="GPS", mock=0, gap=None):
    """Ping GPS có received_at riêng (c.gps luôn nhận sau 2 giây)."""
    c.add("driver_gps_ping", created_at=c.t(hm), received_at=c.t(rec), lat=LAT0 + dlat * 0.009, lon=LON0 + dlon * 0.009, accuracy_m=acc,
          speed=speed, provider=prov, satellite_count=14 if prov == "GPS" else 0, is_background=0, is_mock_flag=mock, gap_seconds=gap)


def order(c):
    o = f"TEST_ORD{c.i:02d}"
    c.con.execute("update cases set order_id=? where trip_id=?", (o, c.trip))
    c.con.execute("update case_trips set order_id=? where trip_id=?", (o, c.trip))


def vehicle(c, plate, **kw):
    c.add("vehicle_registry", plate=plate, vehicle_type="CAR_4", owner=kw.pop("owner", S.DR), assigned_driver_ref=S.DR,
          assignment_from=kw.pop("assignment_from", c.t("00:00", 30)), **kw)


def route(dist, dur, pct, name="Võ Văn Kiệt", alt=(6300, 1500), seg=1):
    return dict(actual_distance_m=dist, actual_duration_sec=dur, alternative_routes_json=J([{"name": name, "distance_m": alt[0], "duration_sec": alt[1]}]),
                deviation_metrics_json=J({"distance_diff_pct": pct, "duration_diff_pct": pct, "detour_segments": seg}))


# ================= 1. Tạo cuốc ảo =================
def t01_1(c):  # r1 S: người quen đặt chuyến thật: đi xa, thanh toán thẻ, không có tiền quay lại
    c.std(route=route(6200, 2100, 1.0, seg=0))
    c.link(c.cu, "ACQUAINTANCE", 0.35, shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
           trips_together_count=3, trips_together_30d=2, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 58000, "08:58", method="CARD", instrument_hash=f"h_cu{c.i:02d}")
    c.support(1, "FEEDBACK", "09:10", "CUSTOMER", "Khách xác nhận đặt chuyến đi làm, đánh giá 5 sao.", outcome="CLOSED")


def t01_2(c):  # r2 C: "khách quen tin tưởng" nhưng dùng chung thiết bị, tiền quay lại
    c.std(route=route(700, 240, 0.0, seg=0))
    c.link(c.cu, "REPEAT_CUSTOMER", 0.8, shared_device_ids_json=J([f"DEV_SHARED_{c.i:02d}"]), shared_ip_count=9, shared_instrument_count=1,
           trips_together_count=40, trips_together_30d=22, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 24000, "08:58", instrument_hash=f"h_cu{c.i:02d}")
    c.pay(2, "TRANSFER_IN", 24000, "09:20", instrument_hash=f"h_cu{c.i:02d}")
    c.support(1, "COMPLAINT", "09:10", "SYSTEM", "Hệ thống thưởng ghi nhận 22 chuyến ngắn cùng một khách trong 30 ngày, sát mốc thưởng tuần.")


def t01_3(c):  # r3 S: chuyến ngắn do đặc thù bến xe, có hồ sơ khu vực
    c.std(route=route(900, 320, 0.0, seg=0))
    c.mapctx("AREA_PROFILE", "Bến xe Miền Đông (DEMO)", "LOW", accessibility_note="Điểm đón/trả sát bến, chuyến ngắn nội khu là đặc thù")
    c.link(c.cu, "ACQUAINTANCE", 0.1, shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
           trips_together_count=1, trips_together_30d=1, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 26000, "08:58", method="CASH", instrument_hash=f"h_cu{c.i:02d}")


def t01_4(c):  # r3 I: nói do đặc thù khu vực nhưng không có dữ liệu khu vực
    c.std(route=route(800, 300, 0.0, seg=0))
    c.link(c.cu, "ACQUAINTANCE", 0.5, shared_device_ids_json="[]", shared_ip_count=2, shared_instrument_count=0,
           trips_together_count=11, trips_together_30d=9, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 25000, "08:58", instrument_hash=f"h_cu{c.i:02d}")


# ================= 2. Hủy chuyến có chọn lọc =================
def t02_1(c):  # r4 S: khách không xuất hiện: xe chờ ở điểm đón, gọi không nghe, hủy sau 15 phút
    c.std()
    for hm in ("08:12", "08:16", "08:20", "08:24"):
        c.gps(hm, 0, 0, 0.0)
    c.comm("08:18", "CALL", "OUT", "DRIVER", answered=0, attempt=1, dur=0)
    c.comm("08:21", "CALL", "OUT", "DRIVER", answered=0, attempt=2, dur=0)
    c.comm("08:23", "CHAT", "OUT", "DRIVER", "Anh đã đến điểm đón, chị ra giúp anh nhé")
    c.event(1, "08:27", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="CUSTOMER_NO_SHOW",
            wait_started_at=c.t("08:12"), wait_duration_sec=900)


def t02_2(c):  # r3 C: "điểm đón quá xa" nhưng offer hiển thị 1,2 km, giá thấp
    c.std(offer=dict(dist=1200, price=19000, ms=2500))
    c.gps("08:11", 0.3, 0.0, 2.0)
    c.event(1, "08:13", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="PICKUP_TOO_FAR")
    c.offer(1, "07:40:00", response="REJECT", ms=3000, trip=None, price=21000, dist=900)


def t02_3(c):  # r5 S: xe sự cố sau khi nhận: có báo cáo và phiếu sửa ngay sau đó
    c.std()
    c.event(1, "08:13", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="VEHICLE_ISSUE")
    c.support(1, "VEHICLE_BREAKDOWN", "08:12", "DRIVER", "Tài xế báo xe chết máy ngay sau khi nhận chuyến.", outcome="CONFIRMED")
    c.repair(c.t("08:16"), c.t("08:40"), c.t("10:00"), by="DEMO_MECHANIC_02")


def t02_4(c):  # r8 I: sự cố sức khỏe chỉ do tài xế khai, tài xế vẫn online và nhận offer khác
    c.std()
    c.event(1, "08:14", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="SAFETY_ISSUE")
    c.support(1, "HEALTH_INCIDENT", "08:20", "DRIVER", "Tài xế báo chóng mặt, xin hủy chuyến.")
    c.status("ONLINE", "08:00", "11:00", src="DRIVER")
    c.offer(1, "08:30:00", ms=2800, trip=None)


# ================= 3. Ép khách hủy chuyến =================
def t03_1(c):  # r2 S: không liên lạc được khách, xe vẫn tiến về điểm đón
    c.std(route=dict(eta_series_json=J([["08:12", 600], ["08:18", 420], ["08:24", 240]])))
    c.gps("08:12", 3.0, 0.0, 28.0)
    c.gps("08:18", 1.5, 0.0, 25.0)
    c.gps("08:24", 0.4, 0.0, 18.0)
    for n, hm in enumerate(("08:15", "08:18", "08:22"), 1):
        c.comm(hm, "CALL", "OUT", "DRIVER", answered=0, attempt=n, dur=0)
    c.comm("08:23", "CHAT", "OUT", "DRIVER", "Anh sắp tới nơi, chị nghe máy giúp anh")
    c.event(1, "08:30", "CANCEL", actor="CUSTOMER", cancel_by="CUSTOMER", cancel_reason_code="NO_RESPONSE")


def t03_2(c):  # r4 C: "điểm đón bị chặn" nhưng lệnh chặn đã hết hiệu lực trước chuyến; xe đứng xa điểm đón
    c.std(route=dict(eta_series_json=J([["08:12", 600], ["08:24", 610], ["08:34", 600]])))
    for hm in ("08:12", "08:20", "08:28"):
        c.gps(hm, 3.0, 0.0, 0.0)
    c.mapctx("ROAD_CLOSURE", "Cổng khu chung cư (DEMO)", "HIGH", vfrom=c.t("00:00", 3), vto=c.t("07:00"), restriction_type="NO_ACCESS")
    c.comm("08:20", "CHAT", "OUT", "DRIVER", "Chị hủy giúp anh nhé")
    c.event(1, "08:34", "CANCEL", actor="CUSTOMER", cancel_by="CUSTOMER", cancel_reason_code="WAIT_TOO_LONG")


def t03_3(c):  # r5 S: tắc đường: ETA tăng, xe nhích chậm theo hướng điểm đón, có sự kiện tắc đường
    c.std(route=dict(eta_series_json=J([["08:12", 600], ["08:18", 780], ["08:24", 900]]), actual_duration_sec=4200))
    c.mapctx("TRAFFIC_JAM", "Đường Nguyễn Hữu Cảnh ùn tắc (DEMO)", "HIGH", vfrom=c.t("08:00"), vto=c.t("09:30"))
    for hm, d, v in (("08:12", 2.5, 6.0), ("08:18", 2.2, 4.0), ("08:24", 1.9, 5.0), ("08:30", 1.6, 3.0)):
        c.gps(hm, d, 0, v)
    c.comm("08:25", "CHAT", "OUT", "DRIVER", "Đang kẹt xe, chị chờ anh thêm chút")
    c.event(1, "08:36", "CANCEL", actor="CUSTOMER", cancel_by="CUSTOMER", cancel_reason_code="WAIT_TOO_LONG")


def t03_4(c):  # r6 I: GPS lệch geofence: sai số lớn, xe đứng gần điểm đón, không có dữ liệu vùng kém
    c.std()
    for hm in ("08:12", "08:20", "08:28"):
        c.gps(hm, 0.14, 0.0, 0.0, acc=45.0, prov="CELL")
    c.event(1, "08:30", "CANCEL", actor="CUSTOMER", cancel_by="CUSTOMER", cancel_reason_code="WRONG_PICKUP")


# ================= 4. Tắt GPS / ngắt kết nối =================
def t04_1(c):  # r2 S: qua hầm: vùng hầm khớp, mạng mất rồi gửi bù
    c.std()
    c.gps("08:20", 1.0, 1.0, 30.0)
    c.gps("08:36", 4.0, 3.5, 32.0, gap=960.0)
    c.mapctx("TUNNEL", "Hầm Thủ Thiêm (DEMO)", "LOW", gps_quality_zone=1, accessibility_note="Mất sóng GPS và 4G trong hầm")
    c.appevt("08:21", "NETWORK_LOST", net="OFFLINE")
    c.appevt("08:36:10", "SYNC", server="08:36:15", net="4G")


def t04_2(c):  # r4 C: "vô tình tắt quyền vị trí" nhưng quyền bị thu hồi 3 lần trong ca
    c.std(dev=dict(location_permission="DENIED"))
    c.gps("08:20", 1.0, 1.0, 30.0)
    c.gps("08:41", 4.0, 3.5, 32.0, gap=1260.0)
    for hm in ("07:45", "08:21", "09:30"):
        c.appevt(hm, "PERMISSION_REVOKED", code="LOCATION", trip=None)


def t04_3(c):  # r3 S: app crash, mất phiên đăng nhập cùng thời điểm
    c.std()
    c.gps("08:20", 1.0, 1.0, 30.0)
    c.gps("08:36", 4.0, 3.5, 31.0, gap=360.0)
    c.appevt("08:30", "APP_CRASH", code="NPE")
    c.add("account_security_log", event_type="SESSION_EXPIRED", event_time=c.t("08:30:40"), result="REAUTH_REQUIRED")
    c.status("OFFLINE", "08:30", "08:36", heartbeat_gap_sec=360)


def t04_4(c):  # r5 I: khởi động lại thiết bị chỉ thấy last_boot_at, không có log bảo mật/sự kiện
    c.std(dev=dict(last_boot_at=c.t("08:31")))
    c.gps("08:20", 1.0, 1.0, 30.0)
    c.gps("08:40", 4.0, 3.5, 32.0, gap=1200.0)


# ================= 5. Giả lập vị trí =================
def t05_1(c):  # r2 S: thiết bị cũ, GPS kém: sai số lớn, trôi nhỏ, không mock, attestation đạt
    c.std(dev=dict(model="DEMO Phone Old A3", attestation_result="PASS"))
    ping(c, "08:30:00", "08:30:02", 1.0, 1.0, 28.0, acc=55.0, prov="CELL")
    ping(c, "08:30:10", "08:30:12", 1.05, 1.02, 26.0, acc=60.0, prov="CELL")
    ping(c, "08:30:20", "08:30:22", 1.1, 1.05, 27.0, acc=48.0, prov="CELL")


def t05_2(c):  # r3 C: "mạng yếu" nhưng ping nhận đúng giờ (không gửi muộn), tọa độ vẫn nhảy 28 km, có mock
    c.std(dev=dict(mock_location=1, attestation_result="FAIL"))
    ping(c, "08:30:00", "08:30:02", 1.0, 1.0, 30.0)
    ping(c, "08:30:10", "08:30:12", 19.0, 22.0, 400.0, acc=3.0, mock=1)
    ping(c, "08:30:20", "08:30:22", 1.0, 1.1, 30.0)
    c.appevt("08:30", "PING_OK", latency=80)


def t05_3(c):  # r1 I: nhảy 3 km trong 10 giây, không có vùng GPS kém, cũng không có cờ mock
    c.std()
    ping(c, "08:30:00", "08:30:02", 1.0, 1.0, 30.0)
    ping(c, "08:30:10", "08:30:12", 4.0, 1.0, 200.0, acc=12.0)
    ping(c, "08:30:20", "08:30:22", 1.0, 1.05, 30.0)


def t05_4(c):  # r3 S: mạng 2G, ping tạo từng phút nhưng gửi dồn theo lô lúc 08:35; tọa độ liên tục
    c.std()
    c.appevt("08:25", "NETWORK_WEAK", latency=6000, net="2G")
    for k, hm in enumerate(("08:26", "08:27", "08:28", "08:29", "08:30")):
        ping(c, hm, "08:35:00", 1.0 + 0.3 * k, 1.0, 30.0)


# ================= 6. Cho người khác dùng tài khoản =================
def t06_1(c):  # r1 S: đổi/mất điện thoại: có báo mất máy, đăng nhập máy mới, xác thực khuôn mặt đạt
    c.std()
    c.add("device_info", device_id=S.NEW_DEV, observed_at=c.t("07:55"), model="DEMO Phone Z", os_version="Android 14", app_version="5.12.0",
          battery_level=90, location_permission="ALWAYS", network_type="4G", mock_location=0, rooted=0, first_seen_at=c.t("07:50"), linked_account_count=1)
    c.support(1, "DEVICE_LOST", "07:40", "DRIVER", "Tài xế báo mất điện thoại cũ, xin đổi thiết bị.", outcome="VERIFIED_BY_SUPPORT")
    c.add("account_security_log", event_type="LOGOUT", event_time=c.t("07:52"), result="SUCCESS")
    c.add("account_security_log", event_type="LOGIN_NEW_DEVICE", event_time=c.t("07:55"), device_id=S.NEW_DEV, ip_geo="TP.HCM (DEMO)", result="SUCCESS")
    c.add("account_security_log", event_type="FACE_VERIFY", event_time=c.t("07:56"), device_id=S.NEW_DEV, result="SUCCESS",
          face_match_score=0.93, liveness_score=0.95, attempt_count=1)


def t06_2(c):  # r3 S: mô hình đội xe/chia ca đã được phê duyệt: xe thuộc fleet, ca do hệ thống gán
    c.std()
    vehicle(c, f"51H-FLT.{c.i:02d}", owner="DEMO_FLEET_01", approval_status="APPROVED", change_request_status="NONE",
            inspection_valid_until=c.t("00:00", -200), insurance_valid_until=c.t("00:00", -200), rental_contract_ref=f"FLEET_DEMO_{c.i:02d}")
    c.status("ONLINE", "08:05", "11:00", src="SYSTEM", shift_id="SHIFT_B")
    c.add("account_security_log", event_type="FACE_VERIFY", event_time=c.t("08:05"), result="FAIL", face_match_score=0.28, liveness_score=0.9, attempt_count=1)


def t06_3(c):  # r4 C: "ảnh hồ sơ cũ" nhưng điểm khớp rất thấp, thiết bị lạ liên kết 5 tài khoản, đăng nhập khu vực khác
    c.std()
    c.add("device_info", device_id=S.NEW_DEV, observed_at=c.t("08:05"), model="DEMO Phone Y", os_version="Android 13", app_version="5.12.0",
          battery_level=64, location_permission="ALWAYS", network_type="4G", mock_location=0, rooted=0, first_seen_at=c.t("07:50"), linked_account_count=5)
    c.add("account_security_log", event_type="LOGIN_NEW_DEVICE", event_time=c.t("08:04"), device_id=S.NEW_DEV, ip_geo="Hà Nội (DEMO)", result="SUCCESS")
    c.add("account_security_log", event_type="FACE_VERIFY", event_time=c.t("08:05"), device_id=S.NEW_DEV, result="FAIL",
          face_match_score=0.12, liveness_score=0.2, attempt_count=3)


def t06_4(c):  # r2 I: xác thực thất bại không ghi lý do, điểm trung bình thấp
    c.std()
    c.add("account_security_log", event_type="FACE_VERIFY", event_time=c.t("08:05"), result="FAIL", face_match_score=0.48, liveness_score=0.5, attempt_count=2)


# ================= 7. Chạy sai lộ trình =================
def t07_1(c):  # r3 S: khách nhắn nhờ ghé điểm phụ, xe dừng ngoài lộ trình, không cập nhật trên app
    c.std(route=route(8200, 3000, 30.0))
    c.comm("08:27", "CHAT", "IN", "CUSTOMER", "Anh ghé siêu thị đầu đường giúp em lấy đồ rồi đi tiếp")
    c.gps("08:28", 2.0, 1.5, 0.0)
    c.gps("08:33", 2.0, 1.5, 0.0)


def t07_2(c):  # r5 C: "thi công/phân luồng" nhưng lệnh thi công đã hết hiệu lực từ 3 ngày trước
    c.std(route=route(9800, 3300, 46.0, name="Cách Mạng Tháng 8", alt=(6700, 1500), seg=2))
    c.mapctx("CONSTRUCTION", "Thi công đường Cách Mạng Tháng 8 (DEMO)", "MEDIUM", vfrom=c.t("00:00", 20), vto=c.t("23:59", 3))


def t07_3(c):  # r4 I: "bản đồ sai": chỉ có báo cáo lệch bản đồ từ tài xế, không có dữ liệu bản đồ
    c.std(route=route(8800, 3100, 38.0, seg=2))
    c.appevt("08:20", "MAP_MISMATCH_REPORT", code="NO_ROAD_SEGMENT")


def t07_4(c):  # r2 S: khách yêu cầu tuyến khác: chat + sự kiện đổi tuyến do hệ thống xác nhận
    c.std(route=route(7400, 2600, 22.0))
    c.comm("08:15", "CHAT", "IN", "CUSTOMER", "Anh đi đường Nguyễn Thị Minh Khai cho nhanh nhé")
    c.event(1, "08:16", "ROUTE_CHANGE_REQUESTED", actor="CUSTOMER")


# ================= 8. Thái độ với khách =================
def t08_1(c):  # r1 S: hiểu nhầm giao tiếp: hai bên lịch sự, bất đồng về cổng đón
    c.std()
    c.comm("08:20", "CHAT", "IN", "CUSTOMER", "Anh đón em ở cổng B chứ không phải cổng A nhé")
    c.comm("08:22", "CHAT", "OUT", "DRIVER", "Anh đang ở cổng A, chị chờ anh nhé")
    c.support(1, "COMPLAINT", "09:05", "CUSTOMER", "Khách và tài xế hiểu nhầm điểm đón nên to tiếng.", outcome="UNDER_REVIEW")


def t08_2(c):  # r3 C: dashcam có exif lệch ngày chuyến, tin nhắn tài xế bị gắn cờ
    c.std()
    c.comm("08:29", "CHAT", "OUT", "DRIVER", "Im miệng đi, đừng nói nhiều nữa", flag="INAPPROPRIATE_LANGUAGE")
    c.event(1, "08:29", "CHAT_MODERATION_FLAGGED")
    c.event(2, "09:00", "RATING", actor="CUSTOMER", rating=1)
    c.support(1, "COMPLAINT", "09:05", "CUSTOMER", "Khách phản ánh tài xế quát nạt, đánh giá 1 sao.")
    c.media(1, "DASHCAM_VIDEO", "10:00", exif=c.t("08:30", -1))


def t08_3(c):  # r2 I: tài xế báo khách đe dọa nhưng chỉ có lời khai tài xế
    c.std()
    c.comm("08:31", "CHAT", "OUT", "DRIVER", "Chị nói chuyện cho đàng hoàng", flag="INAPPROPRIATE_LANGUAGE")
    c.support(1, "COMPLAINT", "09:05", "CUSTOMER", "Khách phản ánh tài xế nói chuyện cộc lốc.")
    c.support(2, "COMPLAINT", "09:30", "DRIVER", "Tài xế báo khách đã đe dọa trước khi xảy ra tranh cãi.")


def t08_4(c):  # r1 C: "hiểu nhầm" nhưng tin nhắn của tài xế bị gắn cờ ngôn từ, khách nhắn lịch sự
    c.std()
    c.comm("08:25", "CHAT", "IN", "CUSTOMER", "Anh ơi cho em xuống chỗ này nhé")
    c.comm("08:26", "CHAT", "OUT", "DRIVER", "Chị xuống làm gì sớm thế, đúng là phiền phức", flag="INAPPROPRIATE_LANGUAGE")
    c.event(1, "09:00", "RATING", actor="CUSTOMER", rating=1)
    c.support(1, "COMPLAINT", "09:00", "CUSTOMER", "Khách phản ánh tài xế nói năng khó chịu khi xin xuống xe.")


# ================= 9. An toàn chuyến đi =================
def t09_1(c):  # r1 S: tốc độ tính sai: ping thưa 150 s, sai số 40 m, máy cũ; quãng đường giữa 2 ping chỉ ~21 km/h
    c.std(dev=dict(model="DEMO Phone Old A3"))
    c.gps("08:24", 1.0, 1.0, 79.0, acc=38.0, gap=150.0)
    c.gps("08:27", 1.9, 1.0, 12.0, acc=42.0, gap=150.0)


def t09_2(c):  # r3 S: thêm hành khách tại điểm đón: khách nhắn trước, sự kiện đón do hệ thống ghi
    c.std()
    c.comm("08:11", "CHAT", "IN", "CUSTOMER", "Có thêm 2 bạn em nữa ở điểm đón nhé anh")
    c.event(1, "08:13", "PICKUP")
    c.support(1, "COMPLAINT", "09:00", "SYSTEM", "Khách khác phản ánh xe chở 5 người.", outcome="UNDER_REVIEW")


def t09_3(c):  # r5 C: "đã gia hạn nhưng chưa đồng bộ": kiểm định hết hạn 20 ngày, không có yêu cầu gia hạn hay lỗi đồng bộ
    c.std()
    vehicle(c, f"51H-EXP.{c.i:02d}", approval_status="APPROVED", inspection_valid_until=c.t("00:00", 20), insurance_valid_until=c.t("00:00", -200),
            assignment_from=c.t("00:00", 90))


def t09_4(c):  # r4 I: phanh gấp để tránh va chạm: có dashcam cùng giờ nhưng không có dữ liệu giao thông
    c.std()
    c.gps("08:26:00", 1.0, 1.0, 76.0)
    c.gps("08:26:02", 1.02, 1.0, 12.0)
    c.media(1, "DASHCAM_VIDEO", "10:00", exif=c.t("08:26"))


# ================= 10. Giao hàng =================
def t10_1(c):  # r1 S: khách không nghe máy, nhắn để hàng ở cửa; xe có mặt tại địa chỉ, có ảnh giao
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", driver_lat=LAT0, driver_lon=LON0, address_original="25 Lê Lợi, Q.1 (DEMO)", package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", driver_lat=LAT0 + 0.0003, driver_lon=LON0, address_original="25 Lê Lợi, Q.1 (DEMO)", otp_result="NOT_VERIFIED",
               proof_type="DOORSTEP_PHOTO", proof_ref=f"proof:TEST_ORD{c.i:02d}", receiver_confirmation="DOORSTEP", package_scan_result="OK")
    c.comm("08:44", "CALL", "OUT", "DRIVER", answered=0, attempt=1, dur=0)
    c.comm("08:46", "CALL", "OUT", "DRIVER", answered=0, attempt=2, dur=0)
    c.comm("08:47", "CHAT", "IN", "CUSTOMER", "Anh để hàng ở cửa giúp em nhé")
    c.gps("08:50", 0.03, 0.0, 0.0)


def t10_2(c):  # r5 C: "khách hủy sau khi lấy hàng" nhưng không có hủy, đơn giao có OTP và thanh toán xong
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", driver_lat=LAT0, driver_lon=LON0, package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", driver_lat=LAT0 + 0.0002, driver_lon=LON0, otp_result="VERIFIED", proof_type="OTP", receiver_confirmation="CUSTOMER")
    c.pay(1, "PAYMENT", 52000, "08:52", method="CASH")


def t10_3(c):  # r4 S: quán giao thiếu: quét hàng lúc lấy đã ghi thiếu món, có khiếu nại quán
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", driver_lat=LAT0, driver_lon=LON0, package_scan_result="MISSING_ITEM", merchant_complaint_ref=f"MC_DEMO_{c.i:02d}")
    c.delivery("DELIVERED", "08:50", driver_lat=LAT0 + 0.0003, driver_lon=LON0, package_scan_result="MISSING_ITEM", refund_status="REFUND_REQUESTED",
               receiver_confirmation="CUSTOMER")


def t10_4(c):  # r6 I: "app không đồng bộ": có lỗi đồng bộ cùng giờ nhưng vị trí cách địa chỉ 1,2 km
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", driver_lat=LAT0, driver_lon=LON0, package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", driver_lat=LAT0 + 0.0108, driver_lon=LON0, otp_result="NOT_VERIFIED", proof_type=None)
    c.appevt("08:50", "STATUS_SYNC_FAIL", code="SYNC_409", net="3G")
    c.gps("08:50", 1.2, 0.0, 0.0)


# ================= 11. Di chuyển khi offline =================
def t11_1(c):  # r1 S: hết ca về nhà: offline sau ca, xe đi hướng khu dân cư tài xế đăng ký
    c.std()
    c.status("ONLINE", "08:10", "09:00", src="DRIVER")
    c.status("OFFLINE", "09:00", "09:40", src="DRIVER", app="BACKGROUND", screen=0)
    for k, hm in enumerate(("09:05", "09:15", "09:25", "09:35")):
        c.gps(hm, 0.8 * (k + 1), -0.5 * (k + 1), 30.0, trip=None)
    c.mapctx("RESIDENTIAL", "Khu dân cư nơi tài xế đăng ký thường trú (DEMO)", "LOW", accessibility_note="Địa chỉ thường trú của tài xế")


def t11_2(c):  # r2 S: đi sạc: xe dừng tại trạm sạc từ 09:25
    c.std()
    c.status("ONLINE", "08:10", "09:00", src="DRIVER")
    c.status("OFFLINE", "09:00", "09:40", src="DRIVER", app="BACKGROUND", screen=0)
    c.gps("09:05", 1.0, 1.0, 30.0, trip=None)
    c.gps("09:15", 2.0, 1.6, 28.0, trip=None)
    c.gps("09:25", 2.4, 2.0, 0.0, trip=None)
    c.gps("09:35", 2.4, 2.0, 0.0, trip=None)
    c.mapctx("CHARGING_STATION", "Trạm sạc VinFast Quận 9 (DEMO)", "LOW", accessibility_note="POI trạm sạc")


def t11_3(c):  # r4 C: "xe đi sửa" nhưng chạy liên tục 50 phút trước khi có phiếu sửa, phiếu tạo sau đó
    c.std()
    c.status("ONLINE", "08:10", "09:00", src="DRIVER")
    c.status("OFFLINE", "09:00", "10:00", src="DRIVER", app="BACKGROUND", screen=0)
    for k, hm in enumerate(("09:05", "09:15", "09:25", "09:35", "09:45", "09:55")):
        c.gps(hm, 1.5 * (k + 1), 1.0 * (k + 1), 45.0, trip=None)
    c.repair(c.t("11:30"), c.t("11:45"), c.t("13:00"))


def t11_4(c):  # r5 I: người nhà mượn xe: chỉ có báo cáo của tài xế
    c.std()
    c.status("OFFLINE", "09:00", "10:30", src="DRIVER", app="BACKGROUND", screen=0)
    for k, hm in enumerate(("09:10", "09:30", "09:50")):
        c.gps(hm, 1.2 * (k + 1), 0.8 * (k + 1), 35.0, trip=None)
    c.support(1, "VEHICLE_BORROWED", "10:05", "DRIVER", "Tài xế báo người nhà mượn xe đi việc riêng.")


# ================= 12. Nhận rồi hủy =================
def t12_1(c):  # r1 S: nhận nhầm do trễ mạng: API timeout 9 s và bấm nhận trùng, hủy sau 30 giây
    c.std(offer=dict(ms=2800))
    c.appevt("08:10:02", "API_TIMEOUT", server="08:10:11", latency=9000, code="HTTP_504")
    c.appevt("08:10:03", "DUPLICATE_ACTION", code="ACCEPT_TAP_X2")
    c.event(1, "08:10:40", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="ACCEPT_MISTAKE")


def t12_2(c):  # r2 C: "hết pin/khởi động lại" nhưng pin 74%, không khởi động lại, nhận ngay offer khác
    c.std(dev=dict(battery_level=74), offer=dict(ms=3000))
    c.event(1, "08:11", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="DRIVER_CANCEL")
    c.offer(1, "08:12:00", ms=2200, trip=None)


def t12_3(c):  # r3 I: khách gọi điện hủy nhưng không có hủy từ khách trên ứng dụng, không có hồ sơ hỗ trợ
    c.std()
    c.comm("08:12", "CALL", "IN", "CUSTOMER", answered=1, dur=20)
    c.event(1, "08:14", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="CUSTOMER_REQUEST")


def t12_4(c):  # r4 S: sự cố xe đột xuất: báo hỏng và phiếu sửa tạo ngay sau đó
    c.std()
    c.event(1, "08:20", "CANCEL", actor="DRIVER", cancel_by="DRIVER", cancel_reason_code="VEHICLE_ISSUE")
    c.support(1, "VEHICLE_BREAKDOWN", "08:18", "DRIVER", "Tài xế báo xe hỏng giữa đường sau khi nhận chuyến.", outcome="CONFIRMED")
    c.repair(c.t("08:19"), c.t("08:35"), c.t("10:00"), by="DEPOT_STAFF")


# ================= 13. Treo online =================
def t13_1(c):  # r2 S: đang sạc: xe đứng tại trạm sạc đúng khung giờ
    c.std()
    c.status("ONLINE", "08:10", "11:30", src="DRIVER", screen=0, heartbeat_gap_sec=5)
    for hm in ("09:00", "09:20", "09:40"):
        c.gps(hm, 0, 0, 0.0, trip=None)
    c.mapctx("CHARGING_STATION", "Trạm sạc VinFast Quận 2 (DEMO)", "LOW", vfrom=c.t("08:55"), vto=c.t("09:45"))


def t13_2(c):  # r4 S: hàng đợi hợp lệ tại bến xe
    c.std()
    c.status("ONLINE", "08:10", "11:30", src="DRIVER", screen=0, heartbeat_gap_sec=5)
    c.status("IN_QUEUE", "09:00", "10:10", queue_id="Q_BX", queue_zone="Hàng đợi bến xe Miền Tây (DEMO)")
    for hm in ("09:05", "09:35", "10:05"):
        c.gps(hm, 0, 0, 0.0, trip=None)
    c.mapctx("QUEUE_ZONE", "Điểm chờ bến xe Miền Tây (DEMO)", "LOW", accessibility_note="Khu vực xếp hàng chờ khách của bến xe")


def t13_3(c):  # r3 C: "khu vực ít nhu cầu nên không có offer" nhưng có 5 offer hết thời gian trong lúc đứng yên
    c.std()
    c.status("ONLINE", "08:10", "11:30", src="DRIVER", screen=0, heartbeat_gap_sec=5)
    for hm in ("08:30", "09:10", "09:50", "10:10"):
        c.gps(hm, 0, 0, 0.0, trip=None)
    for n, hm in enumerate(("08:30:00", "08:50:00", "09:20:00", "09:50:00", "10:20:00"), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None)


def t13_4(c):  # r6 I: quên tắt online: màn hình tắt, xe đứng yên, không có dữ liệu giải thích
    c.std()
    c.status("ONLINE", "08:10", "11:30", src="DRIVER", screen=0, heartbeat_gap_sec=5)
    for hm in ("08:10", "08:50", "09:30", "10:10"):
        c.gps(hm, 0, 0, 0.0, trip=None)


# ================= 14. Bot tự nhận =================
def t14_1(c):  # r2 S: tính năng auto-accept của nền tảng được bật hợp lệ
    c.std()
    for n, (hm, ms) in enumerate((("07:30:00", 190), ("07:40:00", 205), ("07:50:00", 198), ("08:00:00", 210), ("08:05:00", 195)), 1):
        c.offer(n, hm, ms=ms, trip=None)
    c.appevt("07:00", "AUTO_ACCEPT_FEATURE_ENABLED", code="PLATFORM_AUTO_ACCEPT", trip=None)


def t14_2(c):  # r3 C: "cài ứng dụng hỗ trợ không biết là cấm": cờ automation, dịch vụ trợ năng của gói autoclick, 8 lần 0,12-0,15 s
    c.std(dev=dict(automation_flag=1))
    for n, (hm, ms) in enumerate((("07:20:00", 120), ("07:25:00", 125), ("07:30:00", 130), ("07:35:00", 122), ("07:40:00", 150), ("07:45:00", 128),
                                  ("07:50:00", 135), ("07:55:00", 140)), 1):
        c.offer(n, hm, ms=ms, trip=None)
    c.appevt("07:18", "ACCESSIBILITY_SERVICE_ENABLED", code="com.demo.autoaccept.pro", trip=None)


def t14_3(c):  # r1 S: thao tác nhanh theo thói quen: thời gian phản hồi dao động 0,4-2,1 s
    c.std()
    for n, (hm, ms) in enumerate((("07:30:00", 480), ("07:40:00", 1250), ("07:50:00", 910), ("08:00:00", 2100), ("08:05:00", 760), ("08:07:00", 1430)), 1):
        c.offer(n, hm, ms=ms, trip=None)


def t14_4(c):  # r1 I: 0,26-0,33 s khá đều nhưng không có cờ thiết bị hay ứng dụng nào
    c.std()
    for n, (hm, ms) in enumerate((("07:30:00", 260), ("07:40:00", 310), ("07:50:00", 280), ("08:00:00", 295), ("08:05:00", 330), ("08:07:00", 270)), 1):
        c.offer(n, hm, ms=ms, trip=None)


# ================= 15. Bấm sai thời điểm =================
def t15_1(c):  # r1 S: GPS lệch: sai số 45 m, đang dùng mạng, vùng cao ốc GPS kém
    c.std()
    c.event(1, "08:20", "PICKUP", actor="DRIVER", ver="DRIVER_ASSERTED", lat=LAT0 + 0.0009, lon=LON0, pickup_lat=LAT0, pickup_lon=LON0)
    c.gps("08:20", 0.1, 0.0, 5.0, acc=45.0, prov="CELL")
    c.gps("08:24", 0.0, 0.0, 0.0)
    c.mapctx("GPS_QUALITY_ZONE", "Khu cao ốc Bitexco (DEMO)", "LOW", gps_quality_zone=1, accessibility_note="GPS trôi giữa các tòa nhà cao tầng")


def t15_2(c):  # r2 S: khách lên ở vị trí khác theo yêu cầu: khách nhắn đón bên kia đường
    c.std()
    c.comm("08:18", "CHAT", "IN", "CUSTOMER", "Em đứng bên kia đường, anh đón em ở số 28 nhé")
    c.event(1, "08:20", "PICKUP", actor="DRIVER", ver="DRIVER_ASSERTED", lat=LAT0 + 0.0013, lon=LON0, pickup_lat=LAT0, pickup_lon=LON0)
    c.gps("08:20", 0.15, 0.0, 0.0)


def t15_3(c):  # r4 C: "bấm nhầm" nhưng cách điểm đón 800 m, xe còn chạy 25 km/h, không có thao tác nhầm trong nhật ký app
    c.std()
    c.event(1, "08:20", "PICKUP", actor="DRIVER", ver="DRIVER_ASSERTED", lat=LAT0 + 0.0072, lon=LON0, pickup_lat=LAT0, pickup_lon=LON0)
    c.gps("08:20", 0.8, 0.0, 25.0)
    c.gps("08:24", 0.05, 0.0, 0.0)


def t15_4(c):  # r6 I: khách xuống sớm hơn điểm trả đã ghim: chỉ có sự kiện hoàn thành do tài xế bấm, không có trao đổi
    c.std()
    c.event(1, "08:40", "COMPLETE", actor="DRIVER", ver="DRIVER_ASSERTED", lat=LAT0 + 0.0126, lon=LON0)
    c.gps("08:40", 1.4, 0.0, 5.0)


# ================= 16. Xe không đăng ký =================
def t16_1(c):  # r1 I: "xe chính đang sửa": có phiếu sửa xe chính nhưng không có giờ vào/ra xưởng, xe chạy là xe chủ khác chờ duyệt
    c.std()
    vehicle(c, f"51H-NEW.{c.i:02d}", owner="DEMO_OWNER_3", approval_status="PENDING", assignment_from=c.t("07:30"))
    c.repair(c.t("07:50"), None, None)


def t16_2(c):  # r2 S: đã gửi yêu cầu đổi xe từ 3 ngày trước, hệ thống chưa hoàn tất
    c.std()
    vehicle(c, f"51H-CHG.{c.i:02d}", approval_status="PENDING", assignment_from=c.t("07:30"), change_request_status="PENDING",
            change_request_at=c.t("09:00", 3))


def t16_3(c):  # r3 S: phê duyệt tạm thời đang hiệu lực
    c.std()
    vehicle(c, f"51H-TMP.{c.i:02d}", owner="DEMO_OWNER_4", approval_status="PENDING", assignment_from=c.t("07:30"),
            temporary_approval_from=c.t("00:00", 1), temporary_approval_to=c.t("00:00", -5), change_request_status="APPROVED_TEMP")


def t16_4(c):  # r3 C: phê duyệt tạm thời đã hết hạn 3 ngày trước chuyến
    c.std()
    vehicle(c, f"51H-OLD.{c.i:02d}", owner="DEMO_OWNER_4", approval_status="PENDING", assignment_from=c.t("07:30"),
            temporary_approval_from=c.t("00:00", 10), temporary_approval_to=c.t("00:00", 3), change_request_status="EXPIRED")


# ================= 17. Phí/bồi thường không chính xác =================
def t17_1(c):  # r1 S: xe bẩn thật: ảnh chụp trong chuyến, khách xác nhận
    c.std()
    c.media(1, "VEHICLE_PHOTO", "09:00", exif=c.t("08:55"), phash=f"ph-new-{c.i:02d}")
    c.support(1, "COMPLAINT", "09:00", "CUSTOMER", "Khách làm đổ nước ngọt lên ghế sau, đồng ý bồi thường.")
    c.pay(1, "FEE_CLAIM", 80000, "09:00", status="PENDING", refund_reason="CLEANING_FEE", method="CASH")


def t17_2(c):  # r3 C: "khách trả thiếu tiền mặt" nhưng khách đã trả đủ cước theo giao dịch
    c.std()
    c.pay(1, "PAYMENT", 52000, "08:58", method="CASH")
    c.pay(2, "FEE_CLAIM", 30000, "09:10", status="PENDING", refund_reason="SHORT_PAYMENT", method="CASH")


def t17_3(c):  # r4 S: cổng thanh toán ghi nhận sai: giao dịch FAILED, lỗi GW_504 và app báo lệch trạng thái cùng giờ
    c.std()
    c.pay(1, "PAYMENT", 52000, "08:58", status="FAILED", gateway_error_code="GW_504")
    c.appevt("08:58", "PAYMENT_STATUS_MISMATCH", code="GW_504")
    c.support(1, "PAYMENT_DISPUTE", "09:20", "DRIVER", "Tài xế báo khách đã trả nhưng ứng dụng ghi giao dịch thất bại.")


def t17_4(c):  # r2 I: đã tự vệ sinh ngoài hệ thống: chỉ có lời khai, không ảnh hay hóa đơn
    c.std()
    c.support(1, "FEE_DISPUTE", "09:20", "DRIVER", "Tài xế nói đã vệ sinh xe ở tiệm ngoài và có hóa đơn.")
    c.pay(1, "FEE_CLAIM", 100000, "09:00", status="PENDING", refund_reason="CLEANING_FEE", method="CASH")


# ================= 18. Offer hết thời gian =================
def t18_1(c):  # r2 S: không nhận được thông báo: quyền thông báo bị từ chối, offer không tới máy
    c.std(dev=dict(notification_permission="DENIED", background_permission="RESTRICTED"))
    for n, hm in enumerate(("08:01:00", "08:15:00", "08:30:00", "08:40:00"), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None, delivered=False, price=25000, dist=900)
    c.appevt("08:01", "PUSH_NOT_DELIVERED", code="FCM_UNAVAILABLE", net="4G", trip=None)


def t18_2(c):  # r3 C: "mạng yếu" nhưng mạng 4G ổn định, heartbeat đều, offer đã hiển thị
    c.std()
    for n, hm in enumerate(("08:01:00", "08:15:00", "08:30:00", "08:40:00"), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None, price=25000, dist=900)
    c.appevt("08:00", "PING_OK", latency=90, trip=None)
    c.appevt("08:20", "PING_OK", latency=85, trip=None)
    c.status("ONLINE", "08:00", "09:00", src="DRIVER", heartbeat_gap_sec=3)


def t18_3(c):  # r4 S: đang thực hiện chuyến khác: 3 offer hết hạn trong lúc chuyến đang chạy
    c.std()
    c.status("ON_TRIP", "08:10", "08:58", src="SYSTEM")
    for n, hm in enumerate(("08:20:00", "08:35:00", "08:50:00"), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None, price=30000, dist=1500)


def t18_4(c):  # r1 C: "đang lái xe" nhưng xe đứng yên (tốc độ 0) khi 3 offer hết hạn
    c.std()
    for n, hm in enumerate(("08:03:00", "08:05:00", "08:07:00"), 1):
        c.offer(n, hm, response="TIMEOUT", trip=None, price=25000, dist=900)
        c.gps(hm[:5], 0.0, 0.0, 0.0, trip=None)
    c.status("ONLINE", "08:00", "09:00", src="DRIVER")


# ================= 19. Thông đồng =================
def t19_1(c):  # r1 S: quan hệ thật, liên kết yếu, thanh toán thẻ hợp lệ, không hoàn tiền
    c.std()
    c.link(c.cu, "ACQUAINTANCE", 0.55, shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
           trips_together_count=6, trips_together_30d=3, merchant_orders_count=0)
    c.pay(1, "PAYMENT", 52000, "08:58", method="CARD", instrument_hash=f"h_cu{c.i:02d}")
    c.event(1, "08:58", "COMPLETE")


def t19_2(c):  # r2 I: hoạt động cố định ở một khu vực: nhiều đơn cùng quán nhưng không đủ dữ liệu để kết luận
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", merchant=f"MER_DEMO_{c.i:02d}", package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", merchant=f"MER_DEMO_{c.i:02d}", package_scan_result="OK")
    for n, hm in enumerate(("07:30", "07:45", "09:10"), 1):
        c.add("delivery_order", order_id=f"TEST_ORD{c.i:02d}_{n}", merchant_id=f"MER_DEMO_{c.i:02d}", event_type="DELIVERED", event_time=c.t(hm),
              package_scan_result="OK")


def t19_3(c):  # r3 S: hoàn tiền hợp lệ: quét hàng ghi thiếu món, hoàn về chính khách
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", merchant=f"MER_DEMO_{c.i:02d}", package_scan_result="MISSING_ITEM")
    c.delivery("REFUNDED", "09:10", merchant=f"MER_DEMO_{c.i:02d}", refund_status="REFUNDED", package_scan_result="MISSING_ITEM",
               merchant_complaint_ref=f"MC_DEMO_{c.i:02d}")
    c.pay(1, "REFUND", 45000, "09:10", refund_reason="MISSING_ITEM")


def t19_4(c):  # r3 C: "hoàn tiền hợp lệ" nhưng quét hàng đủ, tiền hoàn 2 lần về tài khoản liên kết thiết bị với tài xế
    c.std()
    order(c)
    c.delivery("PICKED_UP", "08:15", merchant=f"MER_DEMO_{c.i:02d}", package_scan_result="OK")
    c.delivery("DELIVERED", "08:50", merchant=f"MER_DEMO_{c.i:02d}", package_scan_result="OK")
    c.link(f"ACC_PARTNER_{c.i:02d}", "SHARED_DEVICE", 0.88, shared_device_ids_json=J([f"DEV_SHARED_{c.i:02d}"]), shared_ip_count=8,
           shared_instrument_count=1, trips_together_count=25, trips_together_30d=10, merchant_orders_count=9)
    for n, hm in enumerate(("09:10", "09:30"), 1):
        c.pay(n, "REFUND", 45000, hm, cp=f"ACC_PARTNER_{c.i:02d}", refund_reason="MISSING_ITEM")
        c.delivery("REFUNDED", hm, merchant=f"MER_DEMO_{c.i:02d}", refund_status="REFUNDED")


# ================= 20. Lạm dụng dữ liệu khách =================
def t20_1(c):  # r1 S: trả tài sản bỏ quên: khách nhờ trước, mọi liên hệ qua masked call
    c.std()
    c.support(1, "LOST_ITEM", "09:00", "CUSTOMER", "Khách báo quên ví trên xe và nhờ tài xế liên hệ trả.", outcome="PENDING")
    c.comm("09:00", "CHAT", "IN", "CUSTOMER", "Anh ơi em bỏ quên ví trên xe, anh liên hệ trả em nhé")
    c.comm("09:05", "CALL", "OUT", "DRIVER", answered=1, attempt=1, dur=45)
    c.comm("09:30", "CHAT", "OUT", "DRIVER", "Anh đã giữ ví, chị hẹn giờ lấy nhé")


def t20_2(c):  # r3 C: "chuyến chưa hoàn tất, cần xác nhận" nhưng chuyến đã hoàn tất và thanh toán xong; gọi ngoài masked call
    c.std()
    c.event(1, "08:58", "COMPLETE")
    c.pay(1, "PAYMENT", 52000, "08:58")
    for n, hm in enumerate(("09:30", "09:50", "10:10"), 1):
        c.comm(hm, "CALL", "OUT", "DRIVER", answered=0, attempt=n, masked=0, dur=0)


def t20_3(c):  # r4 S: hai bên đã quen biết trước: liên kết mạnh, nhiều chuyến chung, khách nhắn thân mật
    c.std()
    c.link(c.cu, "ACQUAINTANCE", 0.7, shared_device_ids_json="[]", shared_ip_count=0, shared_instrument_count=0,
           trips_together_count=12, trips_together_30d=6, merchant_orders_count=0)
    c.comm("09:10", "CHAT", "IN", "CUSTOMER", "Cảm ơn anh, hôm nào đi chung nữa nhé")
    c.comm("09:15", "CALL", "OUT", "DRIVER", answered=1, attempt=1, masked=0, dur=60)


def t20_4(c):  # r1 I: trả đồ bỏ quên chỉ theo lời tài xế: không có khiếu nại khách, 3 cuộc gọi ngoài masked call
    c.std()
    c.support(1, "LOST_ITEM", "09:00", "DRIVER", "Tài xế nói khách bỏ quên ví trên xe.")
    for n, hm in enumerate(("09:05", "09:20", "09:40"), 1):
        c.comm(hm, "CALL", "OUT", "DRIVER", answered=int(n == 3), attempt=n, masked=0, dur=30 if n == 3 else 0)


VARIANTS = {k: [globals()[f"t{n:02d}_{k}"] for n in range(1, 21)] for k in range(1, 5)}
assert all(len(v) == 20 for v in FLAGS_V) and len(FLAGS_V) == 4
assert all(len(v) == 4 for v in FOCUS.values()) and len(FOCUS) == 20

if __name__ == "__main__":
    db, driver = sys.argv[1], sys.argv[2]
    variant = int(driver.rsplit("D", 1)[1]) - 102
    assert variant in VARIANTS, "DEMO_D103..D106 tương ứng biến thể 1..4"
    S.main(db, driver, VARIANTS[variant])
