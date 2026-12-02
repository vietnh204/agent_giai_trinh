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
    "FAKE_TRIP": "Nghi chạy cuốc ảo với cùng một khách ngay trước mốc thưởng",
    "SELECTIVE_CANCEL": "Tài xế hay hủy cuốc sau khi xem giá và điểm đến",
    "FORCE_CUSTOMER_CANCEL": "Tài xế đứng im không tới đón, nghi ép khách tự hủy cuốc",
    "GPS_OFF": "Mất định vị giữa chuyến đúng đoạn đường khách phản ánh",
    "GPS_SPOOFING": "Vị trí xe nhảy cóc bất thường, nghi dùng app giả vị trí",
    "ACCOUNT_SHARING": "Quét mặt không khớp, nghi cho người khác chạy hộ tài khoản",
    "ROUTE_DEVIATION": "Chạy xa hơn đường bình thường nhiều, nghi tài xế đi vòng",
    "CUSTOMER_MISCONDUCT": "Khách phản ánh tài xế thái độ khó chịu, đánh giá 1 sao",
    "SAFETY_VIOLATION": "Tài xế chạy quá tốc độ lâu và thắng gấp nhiều lần",
    "DELIVERY_FALSE_CONFIRM": "Bấm đã giao hàng khi còn cách nhà khách hơn 1 cây số, không có ảnh",
    "OFFLINE_MOVEMENT": "Tài xế tắt app nhưng xe vẫn chạy liên tục ngoài hệ thống",
    "ACCEPT_THEN_CANCEL": "Nhận cuốc rồi lại hủy liên tiếp mà không chạy tới đón khách",
    "IDLE_ONLINE": "Tài xế online nhưng không nhận cuốc",
    "BOT_AUTO_ACCEPT": "Nhận cuốc nhanh bất thường, nghi dùng phần mềm tự nhận cuốc",
    "PREMATURE_STATUS": "Bấm đã đón khách khi xe còn ở xa điểm đón gần 1 cây số",
    "UNREGISTERED_VEHICLE": "Tài xế chạy xe biển số khác với xe đã đăng ký",
    "FALSE_FEE_CLAIM": "Đòi tiền vệ sinh xe nhưng gửi lại ảnh cũ từ lần trước",
    "OFFER_TIMEOUT": "Tài xế hay bỏ trôi các cuốc ngắn, giá thấp",
    "COLLUSION": "Nhóm tài khoản dùng chung máy, hoàn tiền nhiều lần bất thường",
    "CUSTOMER_DATA_ABUSE": "Khách báo bị tài xế gọi điện làm phiền nhiều lần sau chuyến",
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
