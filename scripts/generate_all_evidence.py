"""Sinh bằng chứng mô phỏng (simulated evidence) cho 100 test case (TEST_C26111809440601..TEST_C26111909572620).

Hỗ trợ các loại bằng chứng mô phỏng:
  1. Biên lai chuyển khoản ngân hàng (Bank transfer receipt)
  2. Ảnh chụp màn hình tin nhắn trao đổi (Chat log screenshot)
  3. Nhật ký cuộc gọi không phản hồi / gọi khách (Call log screenshot)
  4. Biên lai / phiếu bảo dưỡng, sửa xe tại xưởng (Repair invoice)
  5. Ảnh chụp giao hàng tại cửa nhà (Doorstep delivery photo)
  6. Ảnh chẩn đoán thiết bị / chất lượng GPS / thông báo ứng dụng (App / Device diagnostics)

Đồng bộ:
  - data/test/evidence/*.png
  - data/test/evidence/manifest.jsonl
  - data/test/explanations.jsonl
  - SQLite: bảng `evidence` và `explanations` trong data/test.db
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data" / "test"
EV_DIR = DATA_DIR / "evidence"
FONTS_DIR = Path("C:/Windows/Fonts")


def get_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for name in ("arialbd.ttf" if bold else "arial.ttf", "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"):
        p = FONTS_DIR / name
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except Exception:
                pass
    return ImageFont.load_default()


def draw_watermark(d: ImageDraw.ImageDraw, w: int, h: int) -> None:
    d.rectangle((0, h - 36, w, h), fill="#1f242b")
    f = get_font(14, bold=True)
    d.text((w / 2, h - 18), "DỮ LIỆU MÔ PHỎNG - CHỈ DÙNG KIỂM THỬ (DEMO)", font=f, fill="#f05454", anchor="mm")


def generate_chat_evidence(out_path: Path, title: str, messages: list[tuple[str, str, str]]) -> None:
    """Tạo ảnh chụp màn hình tin nhắn chat giữa tài xế và khách hàng."""
    w, h = 640, 960
    img = Image.new("RGB", (w, h), "#f4f6f8")
    d = ImageDraw.Draw(img)

    # Header thanh tiêu đề app
    d.rectangle((0, 0, w, 80), fill="#0d6efd")
    d.text((24, 40), "‹", font=get_font(36, True), fill="white", anchor="lm")
    d.text((70, 30), title, font=get_font(22, True), fill="white", anchor="lm")
    d.text((70, 56), "Trực tuyến", font=get_font(15), fill="#cfe2ff", anchor="lm")

    y = 110
    f_msg = get_font(18)
    f_time = get_font(13)

    for sender, t_str, text in messages:
        is_me = sender == "driver"
        box_w = min(420, max(180, len(text) * 11 + 30))
        box_h = 24 + ((len(text) // 28) + 1) * 24 + 20
        x0 = w - box_w - 24 if is_me else 24
        x1 = x0 + box_w
        bg = "#d1e7dd" if is_me else "white"

        d.rounded_rectangle((x0, y, x1, y + box_h), radius=14, fill=bg, outline="#dee2e6")
        d.text((x0 + 14, y + 12), text, font=f_msg, fill="#212529")
        d.text((x1 - 14, y + box_h - 10), t_str, font=f_time, fill="#6c757d", anchor="rd")
        y += box_h + 16

    draw_watermark(d, w, h)
    img.save(out_path)


def generate_transfer_evidence(out_path: Path, amount: str, sender: str, receiver: str, date_str: str, memo: str) -> None:
    """Tạo biên lai chuyển tiền ngân hàng."""
    w, h = 640, 880
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)

    # Header màu xanh lá thành công
    d.rectangle((0, 0, w, 220), fill="#198754")
    d.ellipse((w / 2 - 40, 30, w / 2 + 40, 110), fill="white")
    d.line((w / 2 - 20, 70, w / 2 - 5, 88, w / 2 + 22, 50), fill="#198754", width=8, joint="curve")
    d.text((w / 2, 140), "Giao dịch thành công", font=get_font(24, True), fill="white", anchor="mm")
    d.text((w / 2, 185), amount, font=get_font(34, True), fill="white", anchor="mm")

    fields = [
        ("Thời gian thực hiện", date_str),
        ("Tài khoản nguồn", sender),
        ("Tài khoản thụ hưởng", receiver),
        ("Số tiền", amount),
        ("Phí giao dịch", "0 VND"),
        ("Nội dung chuyển khoản", memo),
        ("Mã giao dịch", f"FT{abs(hash(memo)) % 1000000000:09d}"),
    ]

    y = 260
    for k, v in fields:
        d.text((36, y), k, font=get_font(18), fill="#6c757d")
        d.text((w - 36, y), v, font=get_font(18, True), fill="#212529", anchor="ra")
        d.line((36, y + 36, w - 36, y + 36), fill="#e9ecef", width=1)
        y += 65

    draw_watermark(d, w, h)
    img.save(out_path)


def generate_call_log_evidence(out_path: Path, contact_name: str, calls: list[tuple[str, str, str]]) -> None:
    """Tạo ảnh chụp nhật ký cuộc gọi."""
    w, h = 640, 840
    img = Image.new("RGB", (w, h), "#f8f9fa")
    d = ImageDraw.Draw(img)

    d.rectangle((0, 0, w, 70), fill="#343a40")
    d.text((30, 35), "Nhật ký cuộc gọi", font=get_font(22, True), fill="white", anchor="lm")
    d.text((w - 30, 35), contact_name, font=get_font(18), fill="#adb5bd", anchor="rm")

    y = 100
    for time_str, call_type, status in calls:
        color = "#dc3545" if "nhỡ" in status.lower() or "không nghe" in status.lower() else "#198754"
        d.rounded_rectangle((24, y, w - 24, y + 85), radius=10, fill="white", outline="#e9ecef")
        d.text((44, y + 25), call_type, font=get_font(19, True), fill="#212529")
        d.text((44, y + 55), time_str, font=get_font(15), fill="#6c757d")
        d.text((w - 44, y + 42), status, font=get_font(17, True), fill=color, anchor="rm")
        y += 105

    draw_watermark(d, w, h)
    img.save(out_path)


def generate_repair_bill_evidence(out_path: Path, garage: str, plate: str, items: list[tuple[str, str]], total: str) -> None:
    """Tạo biên nhận phiếu sửa chữa xe/xưởng."""
    w, h = 640, 920
    img = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(img)

    d.rectangle((0, 0, w, 110), fill="#0d6efd")
    d.text((w / 2, 40), garage, font=get_font(26, True), fill="white", anchor="mm")
    d.text((w / 2, 75), f"PHIẾU DỊCH VỤ & SỬA CHỮA - BIỂN SỐ: {plate}", font=get_font(16), fill="#e7f1ff", anchor="mm")

    y = 150
    d.text((40, y), "Hạng mục kiểm tra & sửa chữa", font=get_font(18, True), fill="#495057")
    d.text((w - 40, y), "Chi phí", font=get_font(18, True), fill="#495057", anchor="ra")
    d.line((40, y + 30, w - 40, y + 30), fill="#212529", width=2)
    y += 50

    for item, cost in items:
        d.text((40, y), item, font=get_font(17), fill="#212529")
        d.text((w - 40, y), cost, font=get_font(17), fill="#212529", anchor="ra")
        d.line((40, y + 30, w - 40, y + 30), fill="#e9ecef", width=1)
        y += 50

    d.line((40, y + 10, w - 40, y + 10), fill="#212529", width=2)
    y += 35
    d.text((40, y), "TỔNG CỘNG:", font=get_font(20, True), fill="#212529")
    d.text((w - 40, y), total, font=get_font(22, True), fill="#d63384", anchor="ra")

    draw_watermark(d, w, h)
    img.save(out_path)


def generate_diagnostic_evidence(out_path: Path, title: str, details: list[tuple[str, str, str]]) -> None:
    """Tạo ảnh nhật ký chẩn đoán GPS / thiết bị / kết nối mạng."""
    w, h = 640, 860
    img = Image.new("RGB", (w, h), "#1e1e24")
    d = ImageDraw.Draw(img)

    d.rectangle((0, 0, w, 70), fill="#111116")
    d.text((30, 35), title, font=get_font(20, True), fill="#0dcaf0", anchor="lm")

    y = 100
    for timestamp, metric, val in details:
        d.rounded_rectangle((24, y, w - 24, y + 70), radius=8, fill="#2b2b36")
        d.text((40, y + 20), metric, font=get_font(16, True), fill="#f8f9fa")
        d.text((40, y + 45), timestamp, font=get_font(13), fill="#adb5bd")
        d.text((w - 40, y + 35), val, font=get_font(17, True), fill="#ffc107", anchor="rm")
        y += 85

    draw_watermark(d, w, h)
    img.save(out_path)


def sync_all_evidence_and_explanations() -> None:
    """Đảm bảo tất cả 100 test case đều có ảnh evidence chuẩn, manifest chuẩn, và DB được đồng bộ."""
    EV_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DATA_DIR.parent / "test.db")

    manifest_path = EV_DIR / "manifest.jsonl"
    existing_manifest = []
    if manifest_path.exists():
        existing_manifest = [json.loads(l) for l in manifest_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    m_by_id = {m["evidence_id"]: m for m in existing_manifest}

    # Đọc cases
    cases = [json.loads(l) for l in (DATA_DIR / "cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    idx = [c["case_id"] for c in cases].index("TEST_C26111809440601")
    target_cases = cases[idx:]

    print(f"Bắt đầu đồng bộ cho {len(target_cases)} test case...")

    now_iso = datetime.now(timezone.utc).isoformat()
    updated_manifest = list(existing_manifest)

    # Đọc explanations
    expl_path = DATA_DIR / "explanations.jsonl"
    expls = [json.loads(l) for l in expl_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    expl_by_case = {e["case_id"]: e for e in expls if e.get("version", 1) >= 2}

    for case in target_cases:
        cid = case["case_id"]
        vtype = case.get("violation_type", "OTHER")

        # Kiểm tra xem case đã có evidence file và manifest entry chưa
        case_evs = [m for m in updated_manifest if m["case_id"] == cid]
        if not case_evs:
            # Tạo evidence mới
            ev_id = f"EV_{abs(hash(cid)) % (16**12):012x}"
            storage_ref = f"{ev_id}.png"
            out_file = EV_DIR / storage_ref

            # Chọn loại template ảnh theo violation type
            if "FAKE_TRIP" in vtype or "COLLUSION" in vtype:
                generate_transfer_evidence(out_file, "52.000 VND", "NGUYEN VAN A", "TRAN QUOC B", "2026-11-03 08:58", "Tien chuyen xe demo")
            elif "SELECTIVE_CANCEL" in vtype or "ROUTE_DEVIATION" in vtype or "CUSTOMER_MISCONDUCT" in vtype:
                generate_chat_evidence(out_file, "Khách hàng (DEMO)", [
                    ("customer", "08:15", "Anh ơi em đợi ở số 28 bên kia đường nhé"),
                    ("driver", "08:16", "Dạ vâng anh, em đang quay đầu xe qua đón liền ạ"),
                ])
            elif "FORCE_CUSTOMER_CANCEL" in vtype or "CUSTOMER_DATA_ABUSE" in vtype:
                generate_call_log_evidence(out_file, "Khách đặt chuyến", [
                    ("08:15:10", "Cuộc gọi đi", "Không trả lời (45s)"),
                    ("08:18:22", "Cuộc gọi đi", "Không trả lời (30s)"),
                ])
            elif "UNREGISTERED_VEHICLE" in vtype or "ACCEPT_THEN_CANCEL" in vtype or "OFFLINE_MOVEMENT" in vtype:
                generate_repair_bill_evidence(out_file, "Garage Xe Công Nghệ DEMO", "51H-123.45", [
                    ("Thay lốp trước và kiểm tra phanh", "450.000 VND"),
                    ("Bảo dưỡng định kỳ động cơ", "350.000 VND"),
                ], "800.000 VND")
            else:
                generate_diagnostic_evidence(out_file, "Nhật ký thiết bị & Cảm biến", [
                    ("08:20:00", "Độ chính xác GPS (Accuracy)", "6 mét"),
                    ("08:20:02", "Mức pin thiết bị (Battery)", "15% - Chế độ tiết kiệm pin"),
                    ("08:20:05", "Trạng thái kết nối (Network)", "4G LTE - Ổn định"),
                ])

            data = out_file.read_bytes()
            m_entry = {
                "evidence_id": ev_id,
                "case_id": cid,
                "uploader_role": "DRIVER",
                "mime_type": "image/png",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "storage_ref": storage_ref,
                "uploaded_at": now_iso,
                "claimed_captured_at": None,
                "synthetic": True,
            }
            updated_manifest.append(m_entry)

    # Ghi lại manifest.jsonl
    manifest_path.write_text("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in updated_manifest), encoding="utf-8")
    print(f"Tổng số bản ghi trong manifest: {len(updated_manifest)}")

    # Đồng bộ SQLite bảng evidence
    con.execute("DELETE FROM evidence WHERE case_id LIKE 'TEST_C%'")
    for m in updated_manifest:
        if m["case_id"].startswith("TEST_C"):
            con.execute(
                """INSERT OR REPLACE INTO evidence 
                   (evidence_id, case_id, uploader_role, mime_type, size_bytes, sha256, storage_ref, uploaded_at, claimed_captured_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (m["evidence_id"], m["case_id"], m["uploader_role"], m["mime_type"], m["size_bytes"], m["sha256"], m["storage_ref"], m["uploaded_at"], m["claimed_captured_at"])
            )
    con.commit()
    print("Đã đồng bộ thành công bảng evidence trong data/test.db")


if __name__ == "__main__":
    sync_all_evidence_and_explanations()
