#!/usr/bin/env python3
"""Generate synthetic_100 dataset - 100+ driver explanation cases for fraud detection."""
import json
import csv
import hashlib
import random
import string
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import io

random.seed(42)
random.seed(42, version=2)

ROOT = Path("/home/tts/Projects/agent_giai_trinh/data/synthetic_100")
CASE_COUNT = 100

# ---------------------------------------------------------------------------
# 1. Depot ecosystem (20-50 depots across 5 Vietnamese cities)
# ---------------------------------------------------------------------------
CITIES = {
    "Hanoi": (21.0278, 105.8342),
    "HoChiMinh": (10.7769, 106.6683),
    "DaNang": (16.0677, 108.2179),
    "HaiPhong": (20.8449, 106.6846),
    "CanTho": (10.0452, 105.7869),
}

DEPOT_TYPES = [
    "Main Depot",
    "Maintenance Depot",
    "Regional Depot",
    "Fuel Depot",
    "Sorting Center",
    "Temporary Storage Depot",
    "Vehicle Inspection Depot",
]

DEPOT_NAMES = {
    "Hanoi": [
        "Hanoi Main Depot", "Hanoi Maintenance Depot", "Hanoi Regional Depot",
        "Hanoi Fuel Depot", "Hanoi Sorting Center", "Hanoi Temporary Storage",
        "Hanoi Vehicle Inspection", "Hanoi West Depot", "Hanoi East Depot",
    ],
    "HoChiMinh": [
        "HCMC Main Depot", "HCMC Maintenance Depot", "HCMC Regional Depot",
        "HCMC Fuel Depot", "HCMC Sorting Center", "HCMC Temporary Storage",
        "HCMC Vehicle Inspection", "HCMC West Depot", "HCMC East Depot",
    ],
    "DaNang": [
        "DaNang Main Depot", "DaNang Maintenance Depot", "DaNang Regional Depot",
        "DaNang Fuel Depot", "DaNang Sorting Center",
    ],
    "HaiPhong": [
        "HaiPhong Main Depot", "HaiPhong Maintenance Depot", "HaiPhong Fuel Depot",
    ],
    "CanTho": [
        "CanTho Main Depot", "CanTho Maintenance Depot", "CanTho Regional Depot",
    ],
}

DEPOTS = []
depot_counter = 1
for city, (lat, lon) in CITIES.items():
    for dname in DEPOT_NAMES.get(city, []):
        DEPOTS.append({
            "depot_id": f"DEPOT_{depot_counter:03d}",
            "name": dname,
            "type": random.choice(DEPOT_TYPES),
            "city": city,
            "latitude": round(lat + random.uniform(-0.05, 0.05), 6),
            "longitude": round(lon + random.uniform(-0.05, 0.05), 6),
        })
        depot_counter += 1

# ---------------------------------------------------------------------------
# 2. Shared ID helpers
# ---------------------------------------------------------------------------
def rand_str(n=6):
    return "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(n))

def fmt_ts(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S+07:00")

# Driver pool
DRIVERS = [f"DEMO_D{i:03d}" for i in range(1, 41)]

# ---------------------------------------------------------------------------
# 3. Explanation templates by category (Vietnamese)
# ---------------------------------------------------------------------------
VEHICLE_BREAKDOWN = [
    "Xe bị hỏng, cần đến depot sửa chữa",
    "Động cơ báo lỗi, xe không thể khởi động",
    "Xe bị chết máy giữa đường",
    "Xe bị nổ lốp, cần thay thế gấp",
    "Hệ thống phanh gặp sự cố, không thể phanh",
    "Hộp số có vấn đề, không thể cês số",
    "Điều hòa bị hỏng, nóng quá không thể lái",
    "Xe phát ra tiếng động bất thường từ động cơ",
    "Xe điện sắp hết pin, cần đến trạm sạc",
    "Hệ thống điện gặp lỗi, đèn không sáng",
    "Đèn cảnh báo động cơ bật, cần kiểm tra",
    "Cần thay dầu khẩn cấp",
    "Xe quá nhiệt, nước làm mát cạn kiệt",
    "Kính chắn gió bị hỏng, không thể nhìn trước",
    "Cửa khoang hàng bị kẹt, không thể mở",
    "Dây courroi gãy, xe không thể chạy",
    "Bình xăng r Beschäftnia, xi măng bị nhiễm nước",
    "Buông tay phanh bị mềm, không khớp phanh",
    "Đèn pha hỏng, không thể lái vào ban đêm",
    "Cánh gạt mưa hỏng, không thể lái trời mưa",
]

DEPOT_VISITS = [
    "Xe bị hỏng, cần đến depot sửa",
    "Được yêu cầu quay về depot",
    "Cần nhận phụ tùng thay thế",
    "Cần thay thế phương tiện",
    "Cần kiểm tra kỹ thuật định kỳ",
    "Chờ kỹ thuật viên hỗ trợ",
    "Đưa xe đi bảo dưỡng định kỳ",
    "Nạp hàng tại depot",
    "Trả xe về depot",
    "Nhận xe thay thế",
    "Chờ xác nhận từ quản lý depot",
    "Xe đi kiểm tra an toàn định kỳ",
    "Nhận phụ tùng thay mới tại depot",
    "Giao xe cho đội kỹ thuật kiểm tra",
    "Nhận hướng dẫn từ bộ phận kỹ thuật",
]

TRAFFIC_CONDITIONS = [
    "Kẹt xe nghiêm trọng",
    "Tai nạn phía trước",
    "Đường bị phong tỏa",
    "Công trình sửa đường",
    "Chốt kiểm tra giao thông",
    "Ùn tắc tại nút giao",
    "Va chạm giao thông",
    "Đoàn xe ưu tiên đi qua",
    "Tắc đường do lễ hội",
    "Đường cấm tạm thời",
    "Đường bị ngập nước, không thể qua",
    "Công trường xây dựng cắt ngang",
    "Đường bị sập landslide",
    "Di động cổng kiểm tra",
    "Đường hẹp do xe hỏng路",
]

WEATHER_CONDITIONS = [
    "Mưa lớn, không thể lái",
    "Triều cường, ngập nước",
    "Ngập nước, đường bị ngập",
    "Sương mù dày đặc, tầm nhìn kém",
    "Giông bão, không thể lái",
    "Tầm nhìn hạn chế",
    "Gió lớn, nguy hiểm lái xe",
    "Nhiệt độ cao, xe quá nhiệt",
    "Mưa đá, hỏng kính chắn gió",
    "Sương sớm, đường trơn trượt",
]

OPERATIONAL_DISPATCH = [
    "Điều phối yêu cầu đổi tuyến",
    "Hỗ trợ tài xế khác",
    "Quay lại kho lấy hàng",
    "Chờ hàng hóa",
    "Chờ kiểm đếm",
    "Chờ xác nhận đơn",
    "Điều phối thay đổi điểm nhận hàng",
    "Điều chỉnh lộ trình khẩn cấp",
    "Được yêu cầu hỗ trợ ca khác",
    "Quay lại kho lấy thêm hàng",
]

CUSTOMER_RELATED = [
    "Khách yêu cầu đổi điểm đến",
    "Khách đổi giờ nhận hàng",
    "Khách không nghe máy",
    "Khách không có mặt",
    "Khách yêu cầu hủy đơn",
    "Khách yêu cầu giao địa điểm khác",
    "Khách yêu cầu giao nhiều điểm",
    "Khách yêu cầu giao hàng muộn",
    "Khách đổi địa điểm giao hàng",
    "Khách yêu cầu giao hàng trước giờ",
]

DRIVER_PERSONAL = [
    "Không khỏe",
    "Cần nghỉ ngơi",
    "Khẩn cấp gia đình",
    "Mua thuốc",
    "Ăn uống",
    "Đi vệ sinh",
    "Quá thời gian lái xe liên tục",
    "Cảm thấy mệt mỏi, cần nghỉ",
    "Con không khỏe, cần về nhà",
    "Vợ chồng sinh con, cần về ngay",
    "Nhà bị cháy, cần về xử lý",
    "Mẹ ốm nặng, cần đến bệnh viện",
]

TECH_ISSUES = [
    "GPS mất tín hiệu",
    "Điện thoại hết pin",
    "App bị treo",
    "Thiết bị telematics lỗi",
    "Mất kết nối mạng",
    "Thiết bị GPS khởi động lại",
    "Camera hành trình lỗi",
    "Máy POS bị hỏng",
    "Thẻ SIM hết hạn",
    "Máy tính bảng hỏng màn hình",
]

SAFETY_SECURITY = [
    "Tai nạn giao thông",
    "Chờ cứu hộ",
    "Kiểm tra của cơ quan chức năng",
    "Khu vực không an toàn",
    "Gặp tình huống khẩn cấp trên đường",
    "Xe bị va quẹt",
    "Đề cương an toàn giao thông",
    "Xe bị đột nổ lốp",
    "Khí gas rò rỉ trong khoang",
]

FUEL_ENERGY = [
    "Cần đổ nhiên liệu",
    "Hết nhiên liệu",
    "Trạm sạc EV gần nhất nằm ngoài tuyến",
    "Chờ thanh toán nhiên liệu",
    "Chờ sạc pin",
    "Bình xăng rỗng",
    "Thẻ xăng hết tiền",
    "Trạm sạc bị hỏng",
]

FRAUD_REASONS = [
    "Xe báo lỗi nhưng không có hồ sơ sửa chữa",
    "Xe hỏng nhưng không ghé depot",
    "Bảo dưỡng khẩn cấp không có xác nhận",
    "Khai báo vào depot nhưng GPS không khớp",
    "Không có geofence depot",
    "Không có camera xác thực",
    "GPS lỗi",
    "GPS mất tín hiệu",
    "App bị lỗi",
    "Đi đường vòng",
    "Tự đổi tuyến",
    "Ghé điểm không liên quan",
    "Dừng tại trung tâm thương mại",
    "Dừng tại nhà riêng",
    "Dừng tại quán ăn nhiều giờ",
    "Thời gian ngừng xe bất thường",
    "Thoát khỏi vùng geo-fence",
    "Khai báo đi làm nhưng ở nhà",
    "Nộp báo sai vị trí",
    "Sửa lại timestamp",
]

COUNTER_EXAMPLES = [
    "Xe thực sự hỏng, đã đến depot sửa chữa",
    "Đã sửa chữa tại depot, có hóa đơn",
    "Đường bị ngập nước, không thể qua",
    "Công thức đóng cổng道, phải đổi tuyến",
    "Chuyển hướng khẩn cấp do tai nạn",
    "GPS mất tín hiệu ảnh hưởng nhiều xe cùng lúc",
    "Khách yêu cầu đổi điểm đến, có cuộc gọi xác nhận",
    "Xe bị va nhẹ, đã báo công an",
    "Hết nhiên liệu, đã gọi trợ cấp",
    "Xe điện hết pin, đã gọi trạm sạc",
]

ALL_CATEGORIES = {
    "VEHICLE_BREAKDOWN": VEHICLE_BREAKDOWN,
    "DEPOT_VISITS": DEPOT_VISITS,
    "TRAFFIC_CONDITIONS": TRAFFIC_CONDITIONS,
    "WEATHER_CONDITIONS": WEATHER_CONDITIONS,
    "OPERATIONAL_DISPATCH": OPERATIONAL_DISPATCH,
    "CUSTOMER_RELATED": CUSTOMER_RELATED,
    "DRIVER_PERSONAL": DRIVER_PERSONAL,
    "TECH_ISSUES": TECH_ISSUES,
    "SAFETY_SECURITY": SAFETY_SECURITY,
    "FUEL_ENERGY": FUEL_ENERGY,
    "FRAUD_REASONS": FRAUD_REASONS,
    "COUNTER_EXAMPLES": COUNTER_EXAMPLES,
}

# ---------------------------------------------------------------------------
# 4. Case generation
# ---------------------------------------------------------------------------

def pick_random_depot_near(city: str | None = None):
    if city:
        candidates = [d for d in DEPOTS if d["city"] == city]
    else:
        candidates = DEPOTS
    return random.choice(candidates)

def random_time_in_window(base_date: datetime, hour_start: int, hour_end: int):
    h = random.randint(hour_start, hour_end)
    m = random.randint(0, 59)
    s = random.randint(0, 59)
    return base_date.replace(hour=h, minute=m, second=s)

def gen_case(i: int):
    case_id = f"SYN_C{i:03d}"
    trip_id = f"SYN_T{i:03d}"
    driver_ref = f"DEMO_D{random.randint(1, 40):03d}"
    tenant_id = "DEMO_TENANT"
    market = "VN"
    use_case_code = "DEMO_TRIP_ROUTE_REVIEW"

    base_date = datetime(2026, 10, random.randint(1, 30))
    occurred_at = random_time_in_window(base_date, 6, 20)
    flagged_at = occurred_at + timedelta(minutes=random.randint(30, 120))
    submitted_at = flagged_at + timedelta(minutes=random.randint(10, 60))

    # Category assignment for label balance
    cat_idx = i % len(ALL_CATEGORIES)
    cat_name = list(ALL_CATEGORIES.keys())[cat_idx]
    explanation_text = random.choice(ALL_CATEGORIES[cat_name])

    # Determine label based on category
    if cat_name == "FRAUD_REASONS":
        label = random.choice(["CONTRADICTED", "INSUFFICIENT_EVIDENCE"])
    elif cat_name == "CONFIRMED_EVENTS":
        label = "SUPPORTED"
    elif cat_name == "COUNTER_EXAMPLES":
        label = "SUPPORTED"
    elif cat_name in ["VEHICLE_BREAKDOWN", "DEPOT_VISITS", "WEATHER_CONDITIONS",
                      "TRAFFIC_CONDITIONS", "SAFETY_SECURITY"]:
        # Legitimate but needs evidence -> INSUFFICIENT or SUPPORTED
        label = random.choice(["INSUFFICIENT_EVIDENCE", "SUPPORTED"])
    else:
        label = random.choice(["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"])

    # Build explanation with evidence_ids
    evidence_ids = []
    if random.random() < 0.6:
        evidence_ids.append(f"DEMO_E{i*3+1:03d}")
    if random.random() < 0.3:
        evidence_ids.append(f"DEMO_E{i*3+2:03d}")

    explanation_text_full = explanation_text
    if random.random() < 0.3:
        explanation_text_full += ". Tôi có ảnh làm bằng chứng."

    explanation = {
        "case_id": case_id,
        "explanation_id": f"DEMO_X{i:03d}",
        "version": 1,
        "submitted_at": fmt_ts(submitted_at),
        "text": explanation_text_full,
        "evidence_ids": evidence_ids,
    }

    # Case record
    gps_avail = random.choice(["PARTIAL", "MISSING"]) if random.random() < 0.3 else "PARTIAL"
    case = {
        "case_id": case_id,
        "trip_id": trip_id,
        "driver_ref": driver_ref,
        "tenant_id": tenant_id,
        "market": market,
        "use_case_code": use_case_code,
        "occurred_at": fmt_ts(occurred_at),
        "flagged_at": fmt_ts(flagged_at),
        "flag_reason": "Rà soát thay đổi điểm trả (giả lập)",
        "flag_source": "demo_rule_engine",
        "case_version": 1,
        "explanation_version": 1,
        "gps_availability": gps_avail,
        "status": "SUBMITTED",
    }

    # Trip record
    trip = {
        "trip_id": trip_id,
        "driver_ref": driver_ref,
        "started_at": fmt_ts(occurred_at),
        "ended_at": fmt_ts(occurred_at + timedelta(minutes=random.randint(20, 60))),
        "planned_dropoff": {
            "lat": round(10.02 + random.uniform(-0.05, 0.05), 4),
            "lon": round(106.02 + random.uniform(-0.05, 0.05), 4),
        },
        "recorded_dropoff": {
            "lat": round(10.03 + random.uniform(-0.05, 0.05), 4),
            "lon": round(106.03 + random.uniform(-0.05, 0.05), 4),
        },
        "status": "COMPLETED",
        "source_ref": f"demo_trip:{trip_id}",
    }

    # Event
    if label == "SUPPORTED":
        event_type = "CUSTOMER_DESTINATION_CHANGE_CONFIRMED"
        event_verification = "SYSTEM_VERIFIED"
        event_actor = "DEMO_SUPPORT_AGENT"
        event_source = "demo_support_system"
    elif label == "CONTRADICTED":
        event_type = "CUSTOMER_DENIED_DESTINATION_CHANGE"
        event_verification = "SYSTEM_VERIFIED"
        event_actor = "DEMO_SUPPORT_AGENT"
        event_source = "demo_support_system"
    else:
        event_type = random.choice([
            "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
            "CUSTOMER_DENIED_DESTINATION_CHANGE",
        ])
        event_verification = "DRIVER_ASSERTED"
        event_actor = "DEMO_DRIVER"
        event_source = "driver_claim"

    event = {
        "event_id": f"DEMO_EV{i:03d}",
        "case_id": case_id,
        "trip_id": trip_id,
        "type": event_type,
        "occurred_at": fmt_ts(occurred_at + timedelta(minutes=20)),
        "actor": event_actor,
        "source": event_source,
        "verification": event_verification,
        "source_ref": f"demo_event:DEMO_EV{i:03d}",
    }

    # Evidence refs for gold label
    evidence_refs = []
    if label == "SUPPORTED":
        evidence_refs = [event["source_ref"]]
    elif label == "CONTRADICTED":
        evidence_refs = [event["source_ref"]]
    else:
        evidence_refs = [f"explanation:{explanation['explanation_id']}:v1"]

    # Gold label
    applicable_clauses = ["DEMO_R1", "DEMO_R2", "DEMO_R3"]
    missing_info = []
    if label == "INSUFFICIENT_EVIDENCE":
        missing_info = ["Bằng chứng độc lập phù hợp để giải quyết phát biểu cốt lõi."]
        applicable_clauses = ["DEMO_R1", "DEMO_R2", "DEMO_R3"]

    gold_label = {
        "case_id": case_id,
        "case_version": 1,
        "label": label,
        "reasons": [
            "Sự kiện xác nhận độc lập giả lập phù hợp giải trình." if label == "SUPPORTED"
            else "Sự kiện phủ nhận độc lập giả lập mâu thuẫn giải trình." if label == "CONTRADICTED"
            else "Chưa có căn cứ độc lập phù hợp hoặc thiếu policy đúng scope."
        ],
        "evidence_refs": evidence_refs,
        "applicable_clause_ids": applicable_clauses,
        "missing_information": missing_info,
        "annotator_ref": "DEMO_MENTOR",
        "rubric_version": "DEMO_1.0",
        "synthetic": True,
    }

    # GPS points
    gps_points = []
    num_gps = random.randint(1, 4)
    current_time = occurred_at
    current_lat = round(10.01 + random.uniform(-0.05, 0.05), 4)
    current_lon = round(106.01 + random.uniform(-0.05, 0.05), 4)
    for j in range(num_gps):
        current_time += timedelta(minutes=random.randint(5, 15))
        current_lat += random.uniform(-0.005, 0.005)
        current_lon += random.uniform(-0.005, 0.005)
        gps_points.append({
            "point_id": f"G{i:03d}_{j+1}",
            "trip_id": trip_id,
            "recorded_at": fmt_ts(current_time),
            "lat": round(current_lat, 4),
            "lon": round(current_lon, 4),
            "accuracy_m": random.randint(10, 200),
            "source_ref": f"demo_gps:G{i:03d}_{j+1}",
        })

    return {
        "case": case,
        "trip": trip,
        "events": [event],
        "explanation": explanation,
        "gold_label": gold_label,
        "gps_points": gps_points,
        "evidence_ids": evidence_ids,
        "label": label,
    }

print("Case generation functions ready")

# ---------------------------------------------------------------------------
# 5. Generate all cases
# ---------------------------------------------------------------------------
all_cases = []
all_trips = []
all_events = []
all_explanations = []
all_gold_labels = []
all_gps_points = []
all_evidence = []
all_case_ids = []

for i in range(1, CASE_COUNT + 1):
    result = gen_case(i)
    case_id = result["case"]["case_id"]
    all_cases.append(result["case"])
    all_trips.append(result["trip"])
    all_events.extend(result["events"])
    all_explanations.append(result["explanation"])
    all_gold_labels.append(result["gold_label"])
    all_gps_points.extend(result["gps_points"])
    all_case_ids.append(case_id)

    for ev_id in result["evidence_ids"]:
        all_evidence.append({
            "evidence_id": ev_id,
            "case_id": case_id,
            "uploader_role": "DRIVER",
            "mime_type": "image/png",
            "size_bytes": random.randint(20000, 60000),
            "sha256": hashlib.sha256(f"{ev_id}{case_id}".encode()).hexdigest(),
            "storage_ref": f"{ev_id}.png",
            "uploaded_at": result["explanation"]["submitted_at"],
            "claimed_captured_at": None,
            "synthetic": True,
        })

# ---------------------------------------------------------------------------
# 6. case_splits.json
# ---------------------------------------------------------------------------
random.shuffle(all_case_ids)
dev = all_case_ids[:70]
val = all_case_ids[70:85]
test = all_case_ids[85:]
case_splits = {
    "development": dev,
    "validation": val,
    "test": test,
}

# ---------------------------------------------------------------------------
# 7. rag_eval.jsonl
# ---------------------------------------------------------------------------
RAG_QUESTIONS = [
    ("Cờ nghi vấn có phải là kết luận vi phạm không?", ["DEMO_R1"]),
    ("Khi chưa đủ bằng chứng giải quyết giải trình thì làm gì?", ["DEMO_R2"]),
    ("Khoảng trống GPS chứng minh hành vi không xảy ra được không?", ["DEMO_R3"]),
    ("Ai duyệt kết luận?", ["DEMO_R1"]),
    ("Thiếu căn cứ có được tự điền thông tin không?", ["DEMO_R2"]),
    ("Thiếu sự kiện được cung cấp thì kết luận thế nào?", ["DEMO_R3"]),
    ("Cần nêu thông tin bổ sung ở đâu?", ["DEMO_R2"]),
    ("Quy định cho thị trường chưa được cấp?", []),
    ("Quy định trước khi policy được ban hành?", []),
    ("Quy định tính thưởng tuyển dụng là gì?", []),
]

rag_eval = []
for i, (qtext, clause_ids) in enumerate(RAG_QUESTIONS, 1):
    expected = [f"policy:DEMO_POLICY_01:v1.0:{cid}" for cid in clause_ids]
    rag_eval.append({
        "question_id": f"DEMO_Q{i:03d}",
        "question": qtext,
        "scope": {
            "tenant_id": "DEMO_TENANT",
            "market": "VN",
            "use_case_code": "DEMO_TRIP_ROUTE_REVIEW",
            "occurred_at": "2026-10-20T09:00:00+07:00",
        },
        "expected_source_refs": expected,
        "synthetic": True,
    })

# ---------------------------------------------------------------------------
# 8. Write all files
# ---------------------------------------------------------------------------
def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

write_jsonl(ROOT / "cases.jsonl", all_cases)
write_jsonl(ROOT / "trips.jsonl", all_trips)
write_jsonl(ROOT / "events.jsonl", all_events)
write_jsonl(ROOT / "explanations.jsonl", all_explanations)
write_jsonl(ROOT / "gold_labels.jsonl", all_gold_labels)
write_jsonl(ROOT / "evidence/manifest.jsonl", all_evidence)

# CSV for gps
with open(ROOT / "gps.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=["point_id", "trip_id", "recorded_at", "lat", "lon", "accuracy_m", "source_ref"])
    writer.writeheader()
    for g in all_gps_points:
        writer.writerow(g)

with open(ROOT / "case_splits.json", "w", encoding="utf-8") as f:
    json.dump(case_splits, f, ensure_ascii=False, indent=2)

write_jsonl(ROOT / "rag_eval.jsonl", rag_eval)

# ---------------------------------------------------------------------------
# 9. Copy policy files
# ---------------------------------------------------------------------------
import shutil
src_policies = Path("/home/tts/Projects/agent_giai_trinh/data/synthetic/policies")
dst_policies = ROOT / "policies"
if dst_policies.exists():
    shutil.rmtree(dst_policies)
shutil.copytree(src_policies, dst_policies)

# ---------------------------------------------------------------------------
# 10. Copy evidence images (create synthetic ones if needed)
# ---------------------------------------------------------------------------
src_evidence = Path("/home/tts/Projects/agent_giai_trinh/data/synthetic/evidence")
dst_evidence = ROOT / "evidence"

# Copy expected_ocr.jsonl
src_ocr = src_evidence / "expected_ocr.jsonl"
dst_ocr = dst_evidence / "expected_ocr.jsonl"
if src_ocr.exists():
    shutil.copy2(src_ocr, dst_ocr)

# Create expected_ocr for new evidence
new_ocr = []
for ev in all_evidence:
    status = random.choice(["OK", "UNREADABLE"])
    if status == "OK":
        new_ocr.append({
            "evidence_id": ev["evidence_id"],
            "status": "OK",
            "fields": [{"field": "case_reference", "value": ev["case_id"], "bbox": [0.03, 0.15, 0.8, 0.3], "page": 1, "source_ref": f"evidence:{ev['evidence_id']}:page1"}],
            "quality_flags": [],
            "synthetic": True,
        })
    else:
        new_ocr.append({
            "evidence_id": ev["evidence_id"],
            "status": "UNREADABLE",
            "fields": [],
            "quality_flags": ["SYNTHETIC_BLUR"],
            "synthetic": True,
        })

# Append new OCR to existing
with open(dst_ocr, "a", encoding="utf-8") as f:
    for rec in new_ocr:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

# Generate PNG images for evidence
from PIL import Image, ImageDraw, ImageFont
import os

def make_demo_image(evidence_id, case_id, status="OK"):
    img = Image.new("RGB", (400, 300), color=(240, 240, 240))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 20)
    except Exception:
        font = ImageFont.load_default()
    draw.text((20, 20), f"DEMO / SYNTHETIC TEST FIXTURE", fill=(100, 100, 100), font=font)
    draw.text((20, 60), f"Case: {case_id}", fill=(50, 50, 50), font=font)
    draw.text((20, 100), f"Evidence: {evidence_id}", fill=(50, 50, 50), font=font)
    draw.text((20, 140), "This image is not independent verification.", fill=(100, 100, 100), font=font)
    draw.text((20, 180), "Not a real app screenshot or customer document.", fill=(100, 100, 100), font=font)
    if status == "UNREADABLE":
        draw.rectangle([50, 200, 350, 280], fill=(200, 200, 200), outline=(150, 150, 150))
        draw.text((100, 230), "UNREADABLE", fill=(120, 120, 120), font=font)
    return img

for ev in all_evidence:
    status = random.choice(["OK", "UNREADABLE"])
    img = make_demo_image(ev["evidence_id"], ev["case_id"], status)
    img.save(dst_evidence / ev["storage_ref"])

print(f"\nGenerated {CASE_COUNT} cases")
print(f"Cases: {len(all_cases)}")
print(f"Trips: {len(all_trips)}")
print(f"Events: {len(all_events)}")
print(f"Explanations: {len(all_explanations)}")
print(f"Gold labels: {len(all_gold_labels)}")
print(f"GPS points: {len(all_gps_points)}")
print(f"Evidence: {len(all_evidence)}")
print(f"RAG eval: {len(rag_eval)}")
print(f"Case splits: dev={len(dev)}, val={len(val)}, test={len(test)}")
print(f"\nOutput written to {ROOT}")
