"""Tạo tài xế DEMO_D102 và 20 case test (mỗi loại vi phạm trong file 20_case_vi_pham_ly_do_bang_can_quet.md một case).

Chạy: python scripts/seed_violation_cases.py [driver_ref] [tên hiển thị] [biến thể 1-4]   (cần DEMO_USER_PASSWORD trong .env)
Idempotent: nếu tài xế đã có case gắn violation_type thì không tạo thêm.
Lý do giải trình của từng case xổ xuống ở form giải trình, lấy từ backend/violation_catalog.json theo violation_type.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.api import _resolve_data_dir, app  # noqa: E402
from backend.config import get_settings  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402

REVIEWER = "DEMO_MENTOR01"
FLAGS = {  # theo thứ tự 20 mục trong file md
    "FAKE_TRIP": "Nghi tạo cuốc ảo: nhiều chuyến ngắn lặp lại cùng một khách, sát mốc thưởng",
    "SELECTIVE_CANCEL": "Hủy chuyến bất thường: tỷ lệ hủy cao sau khi xem giá và điểm đến",
    "FORCE_CUSTOMER_CANCEL": "Khách hủy chuyến nhưng tài xế không di chuyển về điểm đón, nghi ép khách hủy",
    "GPS_OFF": "Mất tín hiệu GPS giữa chuyến, khoảng trống dữ liệu trùng đoạn khách phản ánh",
    "GPS_SPOOFING": "Tọa độ nhảy với vận tốc phi thực tế, nghi giả lập vị trí",
    "ACCOUNT_SHARING": "Xác thực khuôn mặt không khớp, nghi người khác sử dụng tài khoản",
    "ROUTE_DEVIATION": "Quãng đường thực tế dài hơn lộ trình hợp lý 40%, nghi đi vòng",
    "CUSTOMER_MISCONDUCT": "Khách khiếu nại tài xế có thái độ thô lỗ, đánh giá 1 sao",
    "SAFETY_VIOLATION": "Quá tốc độ giới hạn kéo dài và phanh gấp nhiều lần trong chuyến",
    "DELIVERY_FALSE_CONFIRM": "Bấm đã giao hàng nhưng vị trí cách địa chỉ khách 1,2 km, không có ảnh xác nhận",
    "OFFLINE_MOVEMENT": "Tài khoản offline nhưng xe vẫn di chuyển liên tục theo dữ liệu đồng bộ bù",
    "ACCEPT_THEN_CANCEL": "Nhận rồi hủy chuyến liên tục trong thời gian ngắn, không di chuyển về điểm đón",
    "IDLE_ONLINE": "Online hơn 3 giờ nhưng xe gần như đứng yên, không phản hồi offer",
    "BOT_AUTO_ACCEPT": "Thời gian nhận chuyến cực ngắn và đồng đều, nghi dùng công cụ tự động nhận",
    "PREMATURE_STATUS": "Bấm đã đón khách khi xe còn cách điểm đón 800 m",
    "UNREGISTERED_VEHICLE": "Biển số xe thực hiện chuyến không khớp xe đã đăng ký",
    "FALSE_FEE_CLAIM": "Yêu cầu phí vệ sinh xe nhưng ảnh bằng chứng trùng với yêu cầu trước đó",
    "OFFER_TIMEOUT": "Tỷ lệ để offer hết thời gian cao, tập trung ở cuốc ngắn giá thấp",
    "COLLUSION": "Cụm tài khoản khép kín cùng thiết bị, đơn hoàn tiền lặp lại bất thường",
    "CUSTOMER_DATA_ABUSE": "Khách phản ánh bị tài xế gọi lại nhiều lần sau chuyến, ngoài masked call",
}


def main(driver_ref: str = "DEMO_D102", display_name: str = "Trần Quốc Bảo", variant: str = "0") -> None:
    data_dir = _resolve_data_dir()
    users = data_dir / "users.jsonl"
    rows = read_jsonl(users) if users.exists() else []
    if not any(u["user_ref"] == driver_ref for u in rows):
        with users.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"user_ref": driver_ref, "role": "DRIVER", "display_name": display_name}, ensure_ascii=False) + "\n")

    catalog = json.loads((ROOT / "backend" / "violation_catalog.json").read_text(encoding="utf-8"))
    assert list(FLAGS) == list(catalog), "FLAGS phải khớp catalog"
    flags = FLAGS
    if int(variant):  # biến thể 1-4: lý do gắn cờ riêng, xem scripts/seed_violation_variants.py
        sys.path.insert(0, str(ROOT / "scripts"))
        from seed_violation_variants import FLAGS_V  # noqa: E402
        flags = dict(zip(catalog, FLAGS_V[int(variant) - 1]))

    with TestClient(app) as client:  # startup seed tạo tài khoản từ users.jsonl
        r = client.post("/api/auth/login", json={"user_ref": REVIEWER, "password": get_settings().demo_user_password})
        r.raise_for_status()
        if any(c.get("driver_ref") == driver_ref and c.get("violation_type") for c in read_jsonl(data_dir / "cases.jsonl")):
            print(f"{driver_ref} đã có case theo loại vi phạm, bỏ qua.")
            return
        specs = [{"flag_reason": flags[code], "flag_source": "dispatch_desk", "violation_type": code} for code in catalog]
        r = client.post("/api/test-cases", json={"driver_ref": driver_ref, "cases": specs})
        r.raise_for_status()
        print(r.json()["created"])


if __name__ == "__main__":
    main(*sys.argv[1:4])
