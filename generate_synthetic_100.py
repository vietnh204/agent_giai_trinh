#!/usr/bin/env python3
"""Generate synthetic_100 dataset with 100 driver explanation cases."""

import csv
import json
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[0]
OUT = ROOT / "data" / "synthetic_100"
OUT.mkdir(parents=True, exist_ok=True)

# Ensure output directories exist
for d in ["evidence", "policies/documents"]:
    (OUT / d).mkdir(parents=True, exist_ok=True)

# ── City coordinates (Vietnam) ──────────────────────────────────────────
CITIES = {
    "HN": {"lat": 21.0278, "lon": 105.8342, "name": "Hà Nội"},
    "HCM": {"lat": 10.7769, "lon": 106.6698, "name": "Hồ Chí Minh"},
    "DN": {"lat": 16.0544, "lon": 108.2025, "name": "Đà Nẵng"},
    "HP": {"lat": 20.8449, "lon": 106.6854, "name": "Hải Phòng"},
    "CT": {"lat": 10.0231, "lon": 105.7652, "name": "Cần Thơ"},
}

# ── Depots ──────────────────────────────────────────────────────────────
DEPOTS = [
    {"depot_id": "DEPOT_001", "name": "Hà Nội Main Depot", "type": "Main", "city": "HN", "lat": 21.0278, "lon": 105.8342},
    {"depot_id": "DEPOT_002", "name": "Hà Nội Maintenance Depot", "type": "Maintenance", "city": "HN", "lat": 21.0285, "lon": 105.8355},
    {"depot_id": "DEPOT_003", "name": "Hà Nội Fuel Depot", "type": "Fuel", "city": "HN", "lat": 21.0250, "lon": 105.8300},
    {"depot_id": "DEPOT_004", "name": "HCMC Main Depot", "type": "Main", "city": "HCM", "lat": 10.7769, "lon": 106.6698},
    {"depot_id": "DEPOT_005", "name": "HCMC Maintenance Depot", "type": "Maintenance", "city": "HCM", "lat": 10.7780, "lon": 106.6710},
    {"depot_id": "DEPOT_006", "name": "HCMC Fuel Depot", "type": "Fuel", "city": "HCM", "lat": 10.7750, "lon": 106.6680},
    {"depot_id": "DEPOT_007", "name": "HCMC Sorting Center", "type": "Sorting", "city": "HCM", "lat": 10.7790, "lon": 106.6720},
    {"depot_id": "DEPOT_008", "name": "Đà Nẵng Main Depot", "type": "Main", "city": "DN", "lat": 16.0544, "lon": 108.2025},
    {"depot_id": "DEPOT_009", "name": "Đà Nẵng Fuel Depot", "type": "Fuel", "city": "DN", "lat": 16.0530, "lon": 108.2010},
    {"depot_id": "DEPOT_010", "name": "Đà Nẵng Inspection Depot", "type": "Inspection", "city": "DN", "lat": 16.0555, "lon": 108.2035},
    {"depot_id": "DEPOT_011", "name": "Hải Phòng Main Depot", "type": "Main", "city": "HP", "lat": 20.8449, "lon": 106.6854},
    {"depot_id": "DEPOT_012", "name": "Hải Phòng Fuel Depot", "type": "Fuel", "city": "HP", "lat": 20.8430, "lon": 106.6840},
    {"depot_id": "DEPOT_013", "name": "Cần Thơ Main Depot", "type": "Main", "city": "CT", "lat": 10.0231, "lon": 105.7652},
    {"depot_id": "DEPOT_014", "name": "Cần Thơ Sorting Center", "type": "Sorting", "city": "CT", "lat": 10.0245, "lon": 105.7660},
    {"depot_id": "DEPOT_015", "name": "Cần Thơ Fuel Depot", "type": "Fuel", "city": "CT", "lat": 10.0220, "lon": 105.7640},
]

# ── Charging stations ──────────────────────────────────────────────────
CHARGING_STATIONS = [
    {"station_id": "EV_001", "name": "Trạm sạc VinFast Hà Nội", "city": "HN", "lat": 21.0300, "lon": 105.8360},
    {"station_id": "EV_002", "name": "Trạm sạch VinFast HCMC", "city": "HCM", "lat": 10.7785, "lon": 106.6705},
    {"station_id": "EV_003", "name": "Trạm sạc Đà Nẵng", "city": "DN", "lat": 16.0550, "lon": 108.2030},
]

# ── Fuel stations ──────────────────────────────────────────────────────
FUEL_STATIONS = [
    {"station_id": "FUEL_001", "name": "Trạm xăng PVIDEX Hà Nội", "city": "HN", "lat": 21.0290, "lon": 105.8370},
    {"station_id": "FUEL_002", "name": "Trạm xăng PV Oil HCMC", "city": "HCM", "lat": 10.7775, "lon": 106.6700},
    {"station_id": "FUEL_003", "name": "Trạm xăng Đà Nẵng", "city": "DN", "lat": 16.0545, "lon": 108.2020},
]

# ── Driver pools ───────────────────────────────────────────────────────
DRIVERS = [f"DEMO_D{i:04d}" for i in range(1, 101)]

# ── Event types ────────────────────────────────────────────────────────
EVENT_TYPE_CONFIRMED = "CUSTOMER_DESTINATION_CHANGE_CONFIRMED"
EVENT_TYPE_DENIED = "CUSTOMER_DENIED_DESTINATION_CHANGE"

# ── Explanation templates by category (Vietnamese) ─────────────────────
EXPLANATION_TEMPLATES = {
    "breakdown": [
        "Xe bị hỏng, cần đến depot sửa chữa.",
        "Động cơ báo lỗi, không khởi động được.",
        "Xe bị chết máy giữa đường.",
        "Xe bị nổ lốp, cần thay gâne запас.",
        "Hệ thống phanh gặp sự cố, không thể phanh khẩn cấp.",
        "Hộp số có vấn đề, không thể số chuyển.",
        "Điều hòa bị hỏng, nóng quá mức.",
        "Xe phát ra tiếng động bất thường từ động cơ.",
        "Xe điện sắp hết pin, cần đến trạm sạc.",
        "Hệ thống điện gặp lỗi, đèn báo bị ngắt quãng.",
        "Đèn cảnh báo động cơ bật liên tục.",
        "Cần thay dầu khẩn cấp.",
        "Xe quá nhiệt, không thể tiếp tục lái.",
        "Kính chắn gió bị hỏng, không thể nhìn thấy rõ.",
        "Cửa khoang hàng bị kẹt, không thể đóng cửa.",
    ],
    "depot": [
        "Xe bị hỏng, cần đến depot sửa.",
        "Được yêu cầu quay về depot.",
        "Cần nhận phụ tùng tại depot.",
        "Cần thay thế phương tiện khác.",
        "Cần kiểm tra kỹ thuật định kỳ.",
        "Chờ kỹ thuật viên hỗ trợ.",
        "Đưa xe đi bảo dưỡng định kỳ.",
        "Nạp hàng tại depot.",
        "Trả xe về depot.",
        "Nhận xe thay thế.",
        "Chờ xác nhận từ quản lý depot.",
    ],
    "traffic": [
        "Kẹt xe nghiêm trọng tại nút giao.",
        "Tai nạn phía trước, đường bị kín.",
        "Đường bị phong tỏa do công tác.",
        "Công trình sửa đường, phải di chuyển khác tuyến.",
        "Chốt kiểm tra giao thông.",
        "Ùn tắc tại nút giao lớn.",
        "Va chạm giao thông nhỏ, đang chờ kiểm tra.",
        "Đoàn xe ưu tiên đi qua, đường bị chốt.",
        "Tắc đường do lễ hội lớn.",
        "Đường cấm tạm thời do sự kiện.",
    ],
    "weather": [
        "Mưa lớn, không thể tiếp tục lái.",
        "Triều cường, đường bị ngập nước.",
        "Ngập nước ở khu vực điểm giao hàng.",
        "Sương mù dày, tầm nhìn hạn chế.",
        "Giông bão, không thể lái xe.",
        "Tầm nhìn hạn chế do sương mù.",
        "Gió lớn, cây cối ngã ngang đường.",
        "Nhiệt độ cao gây quá nhiệt phương tiện.",
    ],
    "dispatch": [
        "Điều phối yêu cầu đổi tuyến.",
        "Hỗ trợ tài xế khác tại đây.",
        "Quay lại kho lấy hàng.",
        "Chờ hàng hóa đến kho.",
        "Chờ kiểm đếm hàng hóa.",
        "Chờ xác nhận đơn hàng.",
        "Điều phối thay đổi điểm nhận hàng.",
        "Điều chỉnh lộ trình khẩn cấp.",
    ],
    "customer": [
        "Khách yêu cầu đổi điểm đến.",
        "Khách đổi giờ nhận hàng.",
        "Khách không nghe máy.",
        "Khách không có mặt tại điểm giao.",
        "Khách yêu cầu hủy đơn.",
        "Khách yêu cầu giao địa điểm khác.",
        "Khách yêu cầu giao nhiều điểm trên đường.",
    ],
    "personal": [
        "Không khỏe, cần nghỉ ngơi.",
        "Cần nghỉ ngơi sau nhiều giờ lái.",
        "Khẩn cấp gia đình, cần về ngay.",
        "Cần mua thuốc.",
        "Cần dừng lại ăn uống.",
        "Cần dừng lại đi vệ sinh.",
        "Quá thời gian lái xe liên tục, cần nghỉ.",
    ],
    "tech": [
        "GPS mất tín hiệu.",
        "Điện thoại hết pin.",
        "App bị treo.",
        "Thiết bị telematics lỗi.",
        "Mất kết nối mạng.",
        "Thiết bị GPS khởi động lại.",
        "Camera hành trình lỗi.",
    ],
    "safety": [
        "Tai nạn giao thông, đang chờ xử lý.",
        "Chờ cứu hộ tai nạn.",
        "Kiểm tra của cơ quan chức năng.",
        "Khu vực không an toàn, phải dừng lại.",
        "Gặp tình huống khẩn cấp trên đường.",
        "Xe bị va quẹt, đang kiểm tra.",
    ],
    "fuel": [
        "Cần đổ nhiên liệu.",
        "Hết nhiên liệu, không thể tiếp tục.",
        "Trạm sạc EV gần nhất nằm ngoài tuyến.",
        "Chờ thanh toán nhiên liệu.",
        "Chờ sạc pin xe điện.",
    ],
    "fraud_breakdown": [
        "Xe báo lỗi nhưng không có hồ sơ sửa chữa.",
        "Xe hỏng nhưng không ghé depot.",
        "Bảo dưỡng khẩn cấp không có xác nhận.",
        "Tài xế bị hỏng xe nhưng không gọi cứu hộ.",
    ],
    "fraud_depot": [
        "Khai báo vào depot nhưng GPS không khớp.",
        "Không có geofence depot.",
        "Không có camera xác thực tại depot.",
        "Tài xế không thực sự đến depot.",
    ],
    "fraud_gps": [
        "GPS lỗi, không thể định vị.",
        "GPS mất tín hiệu liên tục.",
        "App bị lỗi, không thể cập nhật vị trí.",
    ],
    "fraud_route": [
        "Đi đường vòng không cần thiết.",
        "Tự đổi tuyến không được phép.",
        "Ghé điểm không liên quan đến công việc.",
    ],
    "fraud_stop": [
        "Dừng tại trung tâm thương mại quá lâu.",
        "Dừng tại nhà riêng.",
        "Dừng tại quán ăn nhiều giờ.",
    ],
    "counter_breakdown": [
        "Xe thật sự bị hỏng, đã đến depot sửa chữa.",
        "Xe bị hỏng, có hồ sơ sửa chữa từ depot.",
        "Xe hỏng, đã gọi cứu hộ và đang chờ.",
    ],
    "counter_depot": [
        "Ấn thực đã đến depot, GPS khớp.",
        "Đã ghé depot và có camera xác thực.",
        "Đã nhận phụ tùng và ghi nhận tại depot.",
    ],
    "counter_traffic": [
        "Đường bị phong tỏa chính thức.",
        "Công trình sửa đường được công bố trước.",
        "Đoàn xe ưu tiên đi qua, điều phối đã thông báo.",
    ],
    "counter_weather": [
        "Mưa lớn được xác nhận bởi cơ quan thời tiết.",
        "Ngập nước được ghi nhận chính thức.",
        "Sương mù dày, tầm nhìn thực sự hạn chế.",
    ],
}

# ── Helper functions ──────────────────────────────────────────────────

def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S+07:00")


def random_time(date_str: str, start_hour: int = 8, end_hour: int = 18) -> str:
    hour = random.randint(start_hour, end_hour)
    minute = random.randint(0, 59)
    second = random.randint(0, 59)
    return f"{date_str}T{hour:02d}:{minute:02d}:{second:02d}+07:00"


def random_offset(base_dt_str: str, minutes_offset: int) -> str:
    base = datetime.strptime(base_dt_str, "%Y-%m-%dT%H:%M:%S+07:00")
    offset = timedelta(minutes=minutes_offset)
    new_dt = base + offset
    return new_dt.strftime("%Y-%m-%dT%H:%M:%S+07:00")


def haversine(lat1, lon1, lat2, lon2):
    import math
    R = 6371000  # meters
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c


# ── Generate data ─────────────────────────────────────────────────────

NUM_CASES = 100
CASES = []
TRIPS = []
EVENTS = []
EXPLANATIONS = []
EVIDENCE = []
GPS_POINTS = []
GOLD_LABELS = []
RAG_EVAL = []

# Base date for all cases
BASE_DATE = "2026-10-20"

for i in range(1, NUM_CASES + 1):
    case_id = f"DEMO_C{i:03d}"
    trip_id = f"DEMO_T{i:03d}"
    driver_id = f"DEMO_D{i:03d}"
    explanation_id = f"DEMO_X{i:03d}"
    
    # Cycle through categories
    cat_idx = (i - 1) % len(EXPLANATION_TEMPLATES)
    category = list(EXPLANATION_TEMPLATES.keys())[cat_idx]
    
    # Determine label based on category
    if category.startswith("fraud_"):
        if category in ("fraud_breakdown", "fraud_depot", "fraud_gps", "fraud_route", "fraud_stop"):
            label = "CONTRADICTED" if random.random() < 0.7 else "INSUFFICIENT_EVIDENCE"
        else:
            label = "CONTRADICTED"
    elif category.startswith("counter_"):
        label = "SUPPORTED" if random.random() < 0.8 else "INSUFFICIENT_EVIDENCE"
    elif category == "breakdown":
        label = "SUPPORTED" if random.random() < 0.6 else "INSUFFICIENT_EVIDENCE"
    elif category == "depot":
        label = "SUPPORTED" if random.random() < 0.7 else "INSUFFICIENT_EVIDENCE"
    elif category == "traffic":
        label = "SUPPORTED" if random.random() < 0.7 else "CONTRADICTED"
    elif category == "weather":
        label = "SUPPORTED" if random.random() < 0.8 else "INSUFFICIENT_EVIDENCE"
    elif category == "dispatch":
        label = "SUPPORTED" if random.random() < 0.7 else "CONTRADICTED"
    elif category == "customer":
        label = "SUPPORTED" if random.random() < 0.7 else "CONTRADICTED"
    elif category == "personal":
        label = "INSUFFICIENT_EVIDENCE" if random.random() < 0.6 else "SUPPORTED"
    elif category == "tech":
        label = "INSUFFICIENT_EVIDENCE" if random.random() < 0.7 else "SUPPORTED"
    elif category == "safety":
        label = "SUPPORTED" if random.random() < 0.6 else "CONTRADICTED"
    elif category == "fuel":
        label = "SUPPORTED" if random.random() < 0.7 else "INSUFFICIENT_EVIDENCE"
    else:
        label = "INSUFFICIENT_EVIDENCE"

    # Case data
    city_key = random.choice(list(CITIES.keys()))
    city = CITIES[city_key]
    
    occurred_at = random_time(BASE_DATE, 8, 17)
    flagged_at = random_offset(occurred_at, random.randint(30, 120))
    submitted_at = random_offset(flagged_at, random.randint(30, 120))
    
    case = {
        "case_id": case_id,
        "trip_id": trip_id,
        "driver_ref": driver_id,
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_code": "DEMO_TRIP_ROUTE_REVIEW",
        "occurred_at": occurred_at,
        "flagged_at": flagged_at,
        "flag_reason": "Rà soát thay đổi điểm trả (giả lập)",
        "flag_source": "demo_rule_engine",
        "case_version": 1,
        "explanation_version": 1,
        "gps_availability": random.choice(["AVAILABLE", "PARTIAL", "MISSING"]),
        "status": "SUBMITTED",
    }
    CASES.append(case)
    
    # Trip data
    planned_lat = city["lat"] + random.uniform(-0.05, 0.05)
    planned_lon = city["lon"] + random.uniform(-0.05, 0.05)
    recorded_lat = planned_lat + random.uniform(-0.02, 0.02)
    recorded_lon = planned_lon + random.uniform(-0.02, 0.02)
    
    trip = {
        "trip_id": trip_id,
        "driver_ref": driver_id,
        "started_at": occurred_at,
        "ended_at": random_offset(occurred_at, random.randint(30, 60)),
        "planned_dropoff": {"lat": round(planned_lat, 4), "lon": round(planned_lon, 4)},
        "recorded_dropoff": {"lat": round(recorded_lat, 4), "lon": round(recorded_lon, 4)},
        "status": "COMPLETED",
        "source_ref": f"demo_trip:{trip_id}",
    }
    TRIPS.append(trip)
    
    # GPS points (2 points per trip normally, more for PARTIAL/AVAILABLE)
    gps_count = 2 if case["gps_availability"] == "MISSING" else random.randint(2, 4)
    for j in range(gps_count):
        gps_time = random_offset(occurred_at, j * 10)
        gps_lat = planned_lat + random.uniform(-0.01, 0.01)
        gps_lon = planned_lon + random.uniform(-0.01, 0.01)
        gps_point = {
            "point_id": f"G{i:03d}_{j+1}",
            "trip_id": trip_id,
            "recorded_at": gps_time,
            "lat": round(gps_lat, 4),
            "lon": round(gps_lon, 4),
            "accuracy_m": random.randint(10, 200),
            "source_ref": f"demo_gps:G{i:03d}_{j+1}",
        }
        GPS_POINTS.append(gps_point)
    
    # Events
    event_type = EVENT_TYPE_CONFIRMED
    event_verification = "DRIVER_ASSERTED"
    
    if category.startswith("fraud_"):
        if random.random() < 0.5:
            event_type = EVENT_TYPE_DENIED
            event_verification = "SYSTEM_VERIFIED"
        else:
            event_type = EVENT_TYPE_CONFIRMED
            event_verification = "DRIVER_ASSERTED"
    elif category == "breakdown":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.6 else "DRIVER_ASSERTED"
    elif category == "depot":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.7 else "DRIVER_ASSERTED"
    elif category == "traffic":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.6 else "DRIVER_ASSERTED"
    elif category == "weather":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.8 else "DRIVER_ASSERTED"
    elif category == "dispatch":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.7 else "DRIVER_ASSERTED"
    elif category == "customer":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.6 else "DRIVER_ASSERTED"
    elif category == "personal":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "DRIVER_ASSERTED"
    elif category == "tech":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "DRIVER_ASSERTED"
    elif category == "safety":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.7 else "DRIVER_ASSERTED"
    elif category == "fuel":
        event_type = EVENT_TYPE_CONFIRMED
        event_verification = "SYSTEM_VERIFIED" if random.random() < 0.6 else "DRIVER_ASSERTED"
    
    event = {
        "event_id": f"DEMO_EV{i:03d}",
        "case_id": case_id,
        "trip_id": trip_id,
        "type": event_type,
        "occurred_at": random_offset(occurred_at, random.randint(10, 30)),
        "actor": driver_id,
        "source": "driver_claim" if event_verification == "DRIVER_ASSERTED" else "demo_support_system",
        "verification": event_verification,
        "source_ref": f"demo_event:DEMO_EV{i:03d}",
    }
    EVENTS.append(event)
    
    # Explanation
    template = random.choice(EXPLANATION_TEMPLATES[category])
    explanation = {
        "case_id": case_id,
        "explanation_id": explanation_id,
        "version": 1,
        "submitted_at": submitted_at,
        "text": template,
        "evidence_ids": [],
    }
    EXPLANATIONS.append(explanation)
    
    # Gold label
    applicable_clauses = ["DEMO_R1", "DEMO_R2", "DEMO_R3"] if label != "CONTRADICTED" else ["DEMO_R1", "DEMO_R2", "DEMO_R3"]
    missing_info = ["Bằng chứng độc lập phù hợp để giải quyết phát biểu cốt lõi."] if label == "INSUFFICIENT_EVIDENCE" else []
    
    if label == "SUPPORTED":
        evidence_refs = [f"demo_event:{event['event_id']}"]
    elif label == "CONTRADICTED":
        evidence_refs = [f"demo_event:{event['event_id']}"]
    else:
        evidence_refs = [f"explanation:{explanation_id}:v1"]
    
    gold = {
        "case_id": case_id,
        "case_version": 1,
        "label": label,
        "reasons": [f"Nhãn {label} cho ca {case_id}."],
        "evidence_refs": evidence_refs,
        "applicable_clause_ids": applicable_clauses,
        "missing_information": missing_info,
        "annotator_ref": "DEMO_MENTOR",
        "rubric_version": "DEMO_1.0",
        "synthetic": True,
    }
    GOLD_LABELS.append(gold)

print(f"Generated {len(CASES)} cases, {len(TRIPS)} trips, {len(EVENTS)} events, {len(EXPLANATIONS)} explanations")
print(f"Gold labels: {sum(1 for g in GOLD_LABELS if g['label']=='SUPPORTED')} SUPPORTED, {sum(1 for g in GOLD_LABELS if g['label']=='CONTRADICTED')} CONTRADICTED, {sum(1 for g in GOLD_LABELS if g['label']=='INSUFFICIENT_EVIDENCE')} INSUFFICIENT_EVIDENCE")

# Write JSONL files
def write_jsonl(path, data):
    with open(path, "w", encoding="utf-8") as f:
        for item in data:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

write_jsonl(OUT / "cases.jsonl", CASES)
write_jsonl(OUT / "trips.jsonl", TRIPS)
write_jsonl(OUT / "events.jsonl", EVENTS)
write_jsonl(OUT / "explanations.jsonl", EXPLANATIONS)
write_jsonl(OUT / "gold_labels.jsonl", GOLD_LABELS)

# GPS CSV
with open(OUT / "gps.csv", "w", encoding="utf-8", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["point_id", "trip_id", "recorded_at", "lat", "lon", "accuracy_m", "source_ref"])
    for p in GPS_POINTS:
        writer.writerow([p["point_id"], p["trip_id"], p["recorded_at"], p["lat"], p["lon"], p["accuracy_m"], p["source_ref"]])

# RAG eval
RAG_QUESTIONS = [
    {"question_id": "DEMO_Q001", "question": "Cờ nghi vấn có phải là kết luận vi phạm không?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R1"]},
    {"question_id": "DEMO_Q002", "question": "Khi chưa đủ bằng chứng giải quyết giải trình thì làm gì?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R2"]},
    {"question_id": "DEMO_Q003", "question": "Khoảng trống GPS chứng minh hành vi không xảy ra được không?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R3"]},
    {"question_id": "DEMO_Q004", "question": "Ai duyệt kết luận?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R1"]},
    {"question_id": "DEMO_Q005", "question": "Thiếu căn cứ có được tự điền thông tin không?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R2"]},
    {"question_id": "DEMO_Q006", "question": "Thiếu sự kiện được cung cấp thì kết luận thế nào?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R3"]},
    {"question_id": "DEMO_Q007", "question": "Cần nêu thông tin bổ sung ở đâu?", "expected_source_refs": ["policy:DEMO_POLICY_01:v1.0:DEMO_R2"]},
    {"question_id": "DEMO_Q008", "question": "Quy định cho thị trường chưa được cấp?", "expected_source_refs": []},
    {"question_id": "DEMO_Q009", "question": "Quy định trước khi policy được ban hành?", "expected_source_refs": []},
    {"question_id": "DEMO_Q010", "question": "Quy định tính thưởng tuyển dụng là gì?", "expected_source_refs": [], "note": "No relevant clause. Keyword baseline may return irrelevant chunks; mentee must implement no-answer gating."},
]

for i, q in enumerate(RAG_QUESTIONS):
    q["question_id"] = f"DEMO_Q{i+1:03d}"
    q["scope"] = {
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_code": "DEMO_TRIP_ROUTE_REVIEW",
        "occurred_at": "2026-10-20T09:00:00+07:00",
    }
    q["synthetic"] = True

write_jsonl(OUT / "rag_eval.jsonl", RAG_QUESTIONS)

# case_splits
import random as rnd
rnd.seed(42)
all_ids = [c["case_id"] for c in CASES]
rnd.shuffle(all_ids)
case_splits = {
    "development": all_ids[:70],
    "validation": all_ids[70:85],
    "test": all_ids[85:],
}
with open(OUT / "case_splits.json", "w", encoding="utf-8") as f:
    json.dump(case_splits, f, ensure_ascii=False, indent=2)

print("Data generation complete!")
print(f"Cases: {len(CASES)}, Trips: {len(TRIPS)}, Events: {len(EVENTS)}, Explanations: {len(EXPLANATIONS)}, Gold: {len(GOLD_LABELS)}, GPS points: {len(GPS_POINTS)}, RAG questions: {len(RAG_QUESTIONS)}")
