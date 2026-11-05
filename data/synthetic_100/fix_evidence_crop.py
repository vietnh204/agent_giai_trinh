"""Regenerate evidence images with proper text wrapping (no right-crop).

Preserves all existing manifest metadata (uploaded_at, claimed_captured_at,
uploader_role, etc.) and only rewrites the PNG image bytes, sha256 and
size_bytes. Also rewrites expected_ocr.jsonl with the same field values.
NOT committing — waiting for human check.
"""
import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))

OUT = Path(__file__).resolve().parent
EVID_DIR = OUT / "evidence"


def _font(size=22):
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except Exception:
        return ImageFont.load_default()


def wrap_text(draw, text, font, max_width):
    """Wrap text into lines that fit within max_width (in pixels)."""
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = words[0]
    for w in words[1:]:
        trial = current + " " + w
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


FOOTER = "Dữ liệu giả lập - chỉ dùng cho demo"

CATEGORY_BY_REASON = {
    "Rà soát lý do hư hỏng xe (giả lập)": "vehicle_breakdown",
    "Rà soát lịch sử bảo trì xe (giả lập)": "maintenance_visit",
    "Rà soát ghép kho/xuất kho (giả lập)": "depot_visit",
    "Rà soát chỉ thị điều phối (giả lập)": "dispatch_instruction",
    "Rà soát penyebab đơn giao thông (giả lập)": "traffic_disruption",
    "Rà soát đóng đường (giả lập)": "road_closure",
    "Rà soát sự cố va chạm (giả lập)": "accident",
    "Rà soát biến đổi thời tiết (giả lập)": "weather_event",
    "Rà soát mua nhiên liệu / sac dien (giả lập)": "fuel_charging",
    "Rà soát thay đổi điểm giao (giả lập)": "customer_change",
    "Rà soát kho hàng (giả lập)": "warehouse_operation",
    "Rà soát ngoại lệ giao hàng (giả lập)": "delivery_exception",
    "Rà soát nghỉ ngơi tai xế (giả lập)": "driver_wellness_rest",
    "Rà soát thiết bị / GPS / mang (giả lập)": "device_gps_network",
    "Rà soát khẩn cấp (giả lập)": "emergency",
    "Rà soát an toàn ninh (giả lập)": "safety_security",
}

LABEL_BY_CAT = {
    "vehicle_breakdown": "Ảnh minh họa hư hỏng xe - xe hỏng giữa đường, đã dừng bên đường đợi cứu hộ.",
    "maintenance_visit": "Ảnh minh họa bảo trì xe - xe đã đưa đến xưởng bảo trì theo lịch định kỳ.",
    "depot_visit": "Ảnh minh họa ghép kho/xuất kho - đã đến kho để giao hàng và nhận chuyến mới.",
    "dispatch_instruction": "Ảnh minh họa chỉ thị điều phối - bộ điều phối yêu cầu thay đổi tuyến đường.",
    "traffic_disruption": "Ảnh minh họa sự cố giao thông - ô tắc giao thông lớn, đã chọn tuyến khác.",
    "road_closure": "Ảnh minh họa đóng đường - đường bị đóng vì công trình, đã đi đường dự phòng.",
    "accident": "Ảnh minh họa sự cố va chạm - va chạm nhẹ, đã dừng và gọi hỗ trợ.",
    "weather_event": "Ảnh minh họa thời tiết - mưa to giảm tầm nhìn, đã dừng an toàn bên đường.",
    "fuel_charging": "Ảnh minh họa nhiên liệu/sạc điện - đã dừng xăng/sạc điện theo lịch trình.",
    "customer_change": "Ảnh minh họa yêu cầu khách hàng - khách yêu cầu đổi điểm giao hàng.",
    "warehouse_operation": "Ảnh minh họa kho hàng - đang chờ hàng hóa trong kho trước khi giao.",
    "delivery_exception": "Ảnh minh họa ngoại lệ giao hàng - khách không ở nhà, đã để hàng tại nơi an toàn.",
    "driver_wellness_rest": "Ảnh minh họa nghỉ ngơi tài xế - đã nghỉ ngơi theo quy định sức lao động.",
    "device_gps_network": "Ảnh minh họa thiết bị/GPS/mạng - thiết bị bị gián đoạn GPS trong khoảng thời gian ngắn.",
    "emergency": "Ảnh minh họa khẩn cấp - tình huống khẩn cấp trên đường, đã dừng hỗ trợ.",
    "safety_security": "Ảnh minh họa an toàn ninh - sự cố an toàn ninh nhỏ, đã báo cho bộ điều phối.",
}

DEPOT_NAME = {
    "DEP_MAIN_HCM": "Trung tâm chính TP.HCM",
    "DEP_MAINT_HCM": "Kho bảo trì TP.HCM",
    "DEP_FUEL_HCM": "Kho nhiên liệu TP.HCM",
    "DEP_EV_HCM": "Kho sạc điện TP.HCM",
    "DEP_TEMP_HCM": "Kho tạm trú TP.HCM",
    "DEP_INSP_HCM": "Kho kiểm tra TP.HCM",
    "DEP_REG_HN": "Khu vực kho Hanoi",
    "DEP_FUEL_HN": "Kho nhiên liệu Hanoi",
    "DEP_EV_HN": "Kho sạc điện Hanoi",
    "DEP_TEMP_HN": "Kho tạm trú Hanoi",
    "DEP_REG_DN": "Khu vực kho Da Nang",
    "DEP_INSP_DN": "Kho kiểm tra Da Nang",
    "DEP_FUEL_DN": "Kho nhiên liệu Da Nang",
    "DEP_INSP_CTO": "Kho kiểm tra Can Tho",
    "DEP_TEMP_HP": "Kho tạm trú Hai Phong",
    "DEP_FUEL_HP": "Kho nhiên liệu Hai Phong",
    "DEP_TRANSFER_BN": "Kho chuyển tiếp Bien Hoa",
    "DEP_MAINT_BN": "Kho bảo trì Bien Hoa",
    "DEP_TEMP_VL": "Kho tạm trú Vung Tau",
    "DEP_FUEL_VL": "Kho nhiên liệu Vung Tau",
    "DEP_MAINT_THD": "Kho bảo trì Thu Dau Mot",
    "DEP_FUEL_NL": "Kho nhiên liệu Nha Trang",
}


def make_image(evidence_id, lines):
    """Render a demo PNG with wrapped Vietnamese text. Nothing is cropped."""
    w, h = 640, 480
    img = Image.new("RGB", (w, h), (240, 240, 245))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=(60, 90, 130), width=5)
    max_text_w = w - 60  # 30 left + 30 right margin
    y = 30
    for text, size, color in lines:
        f = _font(size)
        for line in wrap_text(d, text, f, max_text_w):
            d.text((30, y), line, fill=color, font=f)
            y += size + 12
            if y > h - 50:  # stop before footer area
                break
    d.text((30, h - 40), FOOTER, fill=(120, 120, 120), font=_font(16))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def main():
    cases = [json.loads(l) for l in (OUT / "cases.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    events = [json.loads(l) for l in (OUT / "events.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    manifest = [json.loads(l) for l in (EVID_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    case_by_id = {c["case_id"]: c for c in cases}
    depot_by_case = {}
    for e in events:
        sr = e.get("source_ref", "")
        if sr.startswith("depot:"):
            depot_by_case[e["case_id"]] = sr.split(":", 1)[1]

    new_manifest = []
    new_ocr = []

    for m in manifest:
        eid = m["evidence_id"]
        cid = m["case_id"]
        case = case_by_id.get(cid)
        reason = case["flag_reason"] if case else ""
        cat = CATEGORY_BY_REASON.get(reason, "vehicle_breakdown")

        depot_id = depot_by_case.get(cid)
        if depot_id:
            lines = [
                ("ẢNH MINH HỌA KHO HÀNG", 26, (20, 50, 90)),
                (eid, 24, (220, 180, 0)),
                (depot_id, 22, (255, 255, 255)),
                (DEPOT_NAME.get(depot_id, depot_id), 20, (220, 220, 220)),
                ("Đã ghép kho theo quy trình", 18, (200, 200, 200)),
            ]
            ocr_fields = [
                {"field": "case_reference", "value": cid, "bbox": [0.03, 0.15, 0.8, 0.3], "page": 1, "source_ref": f"evidence:{eid}:page1"},
                {"field": "depot_id", "value": depot_id, "bbox": [0.03, 0.32, 0.65, 0.42], "page": 1, "source_ref": f"evidence:{eid}:page1"},
                {"field": "depot_name", "value": DEPOT_NAME.get(depot_id, depot_id), "bbox": [0.03, 0.42, 0.9, 0.52], "page": 1, "source_ref": f"evidence:{eid}:page1"},
            ]
        else:
            lines = [
                ("CHỨNG TỪ VẬN HÀNH", 26, (20, 50, 90)),
                (eid, 24, (220, 180, 0)),
                (LABEL_BY_CAT[cat], 20, (40, 40, 40)),
                ("Tài xế nộp kèm giải trình", 18, (80, 80, 80)),
            ]
            ocr_fields = [
                {"field": "case_reference", "value": cid, "bbox": [0.03, 0.15, 0.8, 0.3], "page": 1, "source_ref": f"evidence:{eid}:page1"},
                {"field": "category", "value": cat, "bbox": [0.03, 0.32, 0.9, 0.42], "page": 1, "source_ref": f"evidence:{eid}:page1"},
                {"field": "description", "value": LABEL_BY_CAT[cat], "bbox": [0.03, 0.42, 0.92, 0.52], "page": 1, "source_ref": f"evidence:{eid}:page1"},
            ]

        payload = make_image(eid, lines)
        storage_ref = f"{eid}.png"
        (EVID_DIR / storage_ref).write_bytes(payload)
        sha = hashlib.sha256(payload).hexdigest()

        new_manifest.append({**m, "size_bytes": len(payload), "sha256": sha, "storage_ref": storage_ref})
        new_ocr.append({
            "evidence_id": eid,
            "status": "OK",
            "fields": ocr_fields,
            "quality_flags": [],
            "synthetic": True,
        })

    with (EVID_DIR / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for m in new_manifest:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")
    with (EVID_DIR / "expected_ocr.jsonl").open("w", encoding="utf-8") as f:
        for o in new_ocr:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")

    print(f"regenerated {len(new_manifest)} evidence images (wrapped text, no right-crop)")


if __name__ == "__main__":
    main()
