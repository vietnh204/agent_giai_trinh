"""Generate data/test: 10 flagged cases, 1 driver and 1 mentor for testing with real photos.

Same layout as data/synthetic_100 (policies and depots are copied from it). data/test is git-ignored.
Use it with:  DATA_DIR=./data/test  DATABASE_URL=sqlite:///./data/test.db  in .env
"""
import csv
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "synthetic_100"
OUT = ROOT / "data" / "test"

DRIVERS = {"DEMO_D101": "Nguyễn Văn Hùng"}
MENTORS = {"DEMO_MENTOR01": "Nguyễn Thanh Hà"}
HCM, HN = (10.7769, 106.7009), (21.0285, 105.8542)

# (driver, city, flag_reason, flag_source, gps, deviation_km, status, event)
CASES = [
    ("DEMO_D101", HCM, "Khách yêu cầu thay đổi điểm trả giữa chuyến, điểm trả thực tế lệch lộ trình", "gps_anomaly_detector", "AVAILABLE", 1.8, "AWAITING_EXPLANATION", ("CUSTOMER_DESTINATION_CHANGE_CONFIRMED", "UNVERIFIED")),
    ("DEMO_D101", HCM, "Xe dừng bất thường hơn 25 phút giữa đường, nghi hư hỏng xe", "gps_anomaly_detector", "AVAILABLE", 0.0, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HN, "Mất tín hiệu GPS 18 phút khi đi qua hầm Kim Liên", "gps_anomaly_detector", "PARTIAL", 0.2, "AWAITING_EXPLANATION", ("GPS_SIGNAL_LOSS_CONFIRMED", "DRIVER_ASSERTED")),
    ("DEMO_D101", HN, "Hủy cuốc sau khi đã đón khách, mới hoàn thành 60% quãng đường", "dispatch_desk", "AVAILABLE", 3.1, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HCM, "Quãng đường thực tế dài hơn lộ trình đề xuất 35%, nghi đi vòng", "demo_rule_engine", "AVAILABLE", 0.9, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HCM, "Nhận lệnh điều phối ghép cuốc nhưng không xác nhận trên ứng dụng", "dispatch_desk", "AVAILABLE", 0.0, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HN, "Tài xế đi sai lộ trình do đóng đường vì ngập úng", "evidence_reviewer", "AVAILABLE", 1.2, "AWAITING_EXPLANATION", ("ROAD_CLOSURE_CONFIRMED", "SYSTEM_VERIFIED")),
    ("DEMO_D101", HN, "Khách từ chối nhận hàng, không có ảnh xác nhận giao hàng", "evidence_reviewer", "AVAILABLE", 0.0, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HCM, "Dừng xe sạc điện tại trạm ngoài lộ trình đã định", "demo_rule_engine", "AVAILABLE", 0.6, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HN, "Hoàn thành chuyến cách điểm trả của khách 2,3 km", "gps_anomaly_detector", "AVAILABLE", 2.3, "AWAITING_EXPLANATION", None),
    ("DEMO_D101", HCM, "Tắt ứng dụng 12 phút trong lúc đang chở khách, nghi bỏ cuốc", "dispatch_desk", "AVAILABLE", 0.4, "AWAITING_EXPLANATION", None),
]


def jl(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main():
    for child in OUT.glob("*") if OUT.exists() else []:  # keep OUT itself: an open editor/shell can lock the folder on Windows
        if child.name == "evidence":  # keep uploaded photos + manifest: they belong to existing case ids
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    (OUT / "evidence").mkdir(parents=True, exist_ok=True)
    shutil.copytree(SRC / "policies", OUT / "policies")
    shutil.copy(SRC / "depot.jsonl", OUT / "depot.jsonl")
    manifest = OUT / "evidence" / "manifest.jsonl"
    if not manifest.exists():
        manifest.write_text("", encoding="utf-8")  # uploads land here

    cases, trips, events, expls, gps = [], [], [], [], []
    for i, (driver, (lat, lon), reason, source, gps_av, dev, status, event) in enumerate(CASES, start=101):
        cid, tid = f"DEMO_C{i}", f"DEMO_T{i}"
        day = 3 + (i - 101)
        start, end, flagged = (f"2026-11-{day:02d}T{h}+07:00" for h in ("08:10:00", "08:58:00", "10:20:00"))
        plan = {"lat": round(lat + 0.03, 6), "lon": round(lon + 0.02, 6)}
        rec = {"lat": round(plan["lat"] + dev / 111, 6), "lon": plan["lon"]}  # deviation along latitude
        cases.append({"case_id": cid, "trip_id": tid, "driver_ref": driver, "tenant_id": "DEMO_TENANT", "market": "VN",
                      "use_case_code": "DEMO_TRIP_ROUTE_REVIEW", "occurred_at": start, "flagged_at": flagged,
                      "flag_reason": reason, "flag_source": source, "case_version": 1, "explanation_version": 1,
                      "gps_availability": gps_av, "status": status})
        trips.append({"trip_id": tid, "driver_ref": driver, "started_at": start, "ended_at": end, "planned_dropoff": plan,
                      "recorded_dropoff": rec, "status": "COMPLETED", "source_ref": f"demo_trip:{tid}"})
        for k in range(1, 6 if gps_av == "AVAILABLE" else 3):
            f = k / 5
            gps.append({"point_id": f"G{i}_{k}", "trip_id": tid, "recorded_at": f"2026-11-{day:02d}T08:{10 + 9 * k:02d}:00+07:00",
                        "lat": round(lat + (plan["lat"] - lat) * f, 6), "lon": round(lon + (plan["lon"] - lon) * f, 6),
                        "accuracy_m": 12, "source_ref": f"demo_gps:G{i}_{k}"})
        if event:
            events.append({"event_id": f"DEMO_EV{i}", "case_id": cid, "trip_id": tid, "type": event[0],
                           "occurred_at": f"2026-11-{day:02d}T08:40:00+07:00", "actor": "DEMO_DISPATCH",
                           "source": "demo_dispatch_system", "verification": event[1], "source_ref": f"demo_event:DEMO_EV{i}"})
        # Placeholder v1: empty until the driver submits; their appeal appends v2, v3, ...
        expls.append({"case_id": cid, "explanation_id": f"DEMO_X{i}", "version": 1, "submitted_at": flagged,
                      "text": "", "evidence_ids": []})

    jl(OUT / "cases.jsonl", cases)
    jl(OUT / "trips.jsonl", trips)
    jl(OUT / "events.jsonl", events)
    jl(OUT / "explanations.jsonl", expls)
    jl(OUT / "users.jsonl", [{"user_ref": r, "role": "DRIVER", "display_name": n} for r, n in DRIVERS.items()]
       + [{"user_ref": r, "role": "REVIEWER", "display_name": n} for r, n in MENTORS.items()])
    with (OUT / "gps.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(gps[0]))
        w.writeheader()
        w.writerows(gps)
    print(f"data/test: {len(cases)} cases, {len(DRIVERS)} drivers, {len(MENTORS)} mentors")


if __name__ == "__main__":
    main()
