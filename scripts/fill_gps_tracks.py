"""Sinh nhật ký GPS (có tốc độ) cho case test KHÔNG thuộc nhóm đón/trả/giao hàng mà kịch bản chưa có ping nào.

Sau scripts/fix_template_gps.py các case này không còn quỹ đạo, nên người thẩm định không thấy xe có di chuyển hay không.
Chỉ động vào case TEST_C* có violation_type ngoài ROUTE_VIOLATIONS và KHÔNG có ping nào của tài xế trong cửa sổ vi phạm
(ping do kịch bản sinh ra luôn được giữ nguyên); chạy lại là no-op. Theo loại vi phạm:
  - chạy chuyến (TRIP): chờ khách ở điểm đón, di chuyển rồi dừng ở điểm trả của chuyến; tổng quãng đường = trip_route.actual_distance_m;
  - đứng yên (STILL): nhận rồi hủy / hủy có chọn lọc → chuyến không thực hiện, xe đứng tại điểm đón (dao động GPS ≤ 5 m, speed 0);
  - lái xe trước chuyến (LEAD): OFFER_TIMEOUT mà kịch bản chỉ có đúng 1 ping đang chạy (vd 55 km/h) → xe phải di chuyển liên tục
    từ lúc đó tới lúc nhận chuyến, rồi chạy chuyến; ping lẻ cũ được thay bằng chuỗi này.
Nhóm đón/trả/giao hàng được dựng lại vì ping cũ chỉ là vài điểm đứng yên hoặc đường thẳng sao chép: ROUTE_DEVIATION (đi vòng, ROUTE),
FAKE_TRIP (chuyến ngắn đúng trip_route), PREMATURE_STATUS (tới điểm đón rồi chở khách), DELIVERY_FALSE_CONFIRM (lấy hàng, đi quanh, dừng ở nơi bấm "đã giao").
Vị trí được tích phân từ tốc độ (quãng đường giữa hai ping = tốc độ trung bình x thời gian) nên tốc độ ghi nhận khớp tốc độ ước tính
của judge. Sao lưu DB trước khi ghi. Dùng: python scripts/fill_gps_tracks.py [--dry-run]   (DB lấy từ DATABASE_URL trong .env)
"""
import json
import math
import random
import shutil
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.route_violations import ROUTE_VIOLATIONS  # noqa: E402

FMT = "%Y-%m-%d %H:%M:%S.%f"
LAT0, LON0 = 10.7769, 106.7009  # gốc toạ độ của scripts/seed_violation_scan_data.py (bắc/đông tính bằng km từ đây)
DEG_PER_KM = 0.009  # cùng quy ước với script đó
STILL_TYPES = {"ACCEPT_THEN_CANCEL", "SELECTIVE_CANCEL"}
TRIP_TYPES = {"ACCOUNT_SHARING", "BOT_AUTO_ACCEPT", "COLLUSION", "CUSTOMER_DATA_ABUSE", "CUSTOMER_MISCONDUCT",
              "FALSE_FEE_CLAIM", "UNREGISTERED_VEHICLE", "SAFETY_VIOLATION", "OFFER_TIMEOUT"}
# Dáng tốc độ (km/h) của một chuyến, cách 2 phút/điểm: chờ khách, chạy chậm đô thị, dừng ở điểm trả. Được co theo quãng đường thật.
TRIP_SHAPE = [0, 0, 0, 0, 8, 14, 18, 22, 15, 9, 0, 6, 16, 24, 28, 26, 20, 14, 10, 6, 0, 0, 0, 0, 0]
# Lái xe trước chuyến, cách 1 phút/điểm, tính từ 10 phút trước giờ nhận chuyến; phần tử thứ 4 (index 3) = tốc độ ping gốc.
LEAD_OFFSETS = [-7, -3, -1, 0, 1, -1, -5, -13, -25]


def _iso(dt: datetime) -> str:
    return dt.strftime(FMT)


def _integrate(steps: list[tuple[datetime, float]], amp: float) -> list[tuple[datetime, float, float, float, float]]:
    """Tích phân vị trí (km) từ (giờ, km/h); hướng đổi dần với biên độ `amp` độ (càng lớn đường càng quanh co)."""
    x = y = 0.0
    pts = [(steps[0][0], 0.0, 0.0, steps[0][1], 45.0)]
    for i in range(1, len(steps)):
        (t0, v0), (t1, v1) = steps[i - 1], steps[i]
        d = (v0 + v1) / 2 * (t1 - t0).total_seconds() / 3600
        h = 45 + amp * math.sin(i / 5)
        x, y = x + d * math.sin(math.radians(h)), y + d * math.cos(math.radians(h))
        pts.append((t1, x, y, v1, h if d else pts[-1][4]))
    return pts


def plan_track(kind: str, start: datetime, end: datetime, dropoff: tuple[float, float], dist_m: float,
               lead_kmh: float = 0.0, seed: str = "", stops: tuple[datetime, ...] = (), chord_m: float | None = None) -> list[dict]:
    """Dựng danh sách ping {created_at, lat, lon, speed, heading}. Điểm cuối trùng `dropoff` (chuyến) hoặc điểm đón (STILL).

    stops: các mốc xe dừng (speed 0 trong khoảng min..max của chúng, vd dừng ngoài lộ trình); chord_m: khoảng cách đường chim bay
    điểm đầu - điểm cuối mong muốn (vd độ dài tuyến gợi ý khi chạy vòng): chọn độ quanh co để quãng đường thật = dist_m mà chord ≈ chord_m.
    """
    total = (end - start).total_seconds()
    step = 60 if total <= 900 else 120  # chuyến ngắn (vd cuốc ảo 5 phút) cần ping dày hơn mới thấy chuyển động
    n = max(2, round(total / step) + 1)
    times = sorted({start + timedelta(seconds=step * i) for i in range(n)} | {end} | set(stops))
    shape = [TRIP_SHAPE[min(len(TRIP_SHAPE) - 1, round((t - start).total_seconds() / total * (len(TRIP_SHAPE) - 1)))] for t in times]
    if stops:
        shape = [0 if min(stops) <= t <= max(stops) else v for t, v in zip(times, shape)]
    # Co dáng tốc độ cho tổng quãng đường bằng dist_m.
    raw_km = sum((a + b) / 2 * (t1 - t0).total_seconds() / 3600 for (t0, a), (t1, b) in zip(zip(times, shape), zip(times[1:], shape[1:])))
    k = dist_m / 1000 / raw_km if raw_km else 0
    steps = [(t, round(v * k, 1)) for t, v in zip(times, shape)]
    if kind == "LEAD":
        steps = [(start - timedelta(minutes=10 - i), round(max(lead_kmh + d, 0), 1)) for i, d in enumerate(LEAD_OFFSETS)] \
            + [(start - timedelta(minutes=1), 12.0)] + steps
    amp = 30.0
    if chord_m:
        amp = min(range(0, 95, 5), key=lambda a: abs(math.hypot(*_integrate(steps, a)[-1][1:3]) * 1000 - chord_m))
    pts = _integrate(steps, amp)
    x, y = pts[-1][1], pts[-1][2]
    if kind == "STILL":  # xe không chạy: đứng tại điểm đón (điểm đầu của quỹ đạo chuyến), 5 ping cách 5 phút
        rng = random.Random(seed)
        lat0 = dropoff[0] - y * DEG_PER_KM
        lon0 = dropoff[1] - x * DEG_PER_KM
        return [{"created_at": start + timedelta(minutes=5 * i), "lat": round(lat0 + rng.uniform(-4.5e-5, 4.5e-5), 6),
                 "lon": round(lon0 + rng.uniform(-4.5e-5, 4.5e-5), 6), "speed": 0.0, "heading": 0.0} for i in range(5)]
    return [{"created_at": t, "lat": round(dropoff[0] + (py - y) * DEG_PER_KM, 6), "lon": round(dropoff[1] + (px - x) * DEG_PER_KM, 6),
             "speed": v, "heading": round(h % 360, 1)} for t, px, py, v, h in pts]


def plan_legs(wps: list[tuple[datetime, tuple[float, float]]], lens: list[float], seed: str,
              anchor_speed: dict[datetime, float] | None = None, step_s: int = 120) -> list[dict]:
    """Quỹ đạo đi QUA các mốc (giờ, (bắc, đông) km so với gốc seed). lens[i] = độ dài đường đi của đoạn i (km); 0 = xe đứng yên.

    Đoạn dài hơn đường chim bay thì uốn thành hai nhánh (đi vòng); tốc độ dao động ±25% quanh tốc độ trung bình đoạn nhưng quãng đường
    đúng lens[i]. Mốc trong anchor_speed giữ nguyên vị trí và tốc độ của kịch bản (không dao động GPS). Đầu/cuối quỹ đạo và biên của
    đoạn đứng yên: tốc độ 0.
    """
    rng = random.Random(seed)
    anchor_speed = anchor_speed or {}
    leg_v = [L / ((wps[i + 1][0] - wps[i][0]).total_seconds() / 3600) if L else 0.0 for i, L in enumerate(lens)]
    out: list[dict] = []
    heading = 45.0
    for i, L in enumerate(lens):
        (t0, p0), (t1, p1) = wps[i], wps[i + 1]
        dn, de = p1[0] - p0[0], p1[1] - p0[1]
        chord = math.hypot(dn, de)
        L = max(L, chord)
        h = math.sqrt(max(L * L - chord * chord, 0)) / 2 * (1 if i % 2 == 0 else -1)
        un, ue = (dn / chord, de / chord) if chord else (1.0, 0.0)
        mid = ((p0[0] + p1[0]) / 2 - ue * h, (p0[1] + p1[1]) / 2 + un * h)  # lệch vuông góc với đường chim bay
        ts = [t0 + timedelta(seconds=s) for s in range(0, int((t1 - t0).total_seconds()), step_s)] + [t1]  # gồm cả t0 và t1
        m = [1.0 if t in (t0, t1) else 1 + rng.uniform(-0.25, 0.25) for t in ts]
        w = [0.0]
        for j in range(1, len(ts)):
            w.append(w[-1] + (m[j - 1] + m[j]) / 2 * (ts[j] - ts[j - 1]).total_seconds())
        for j in range(0 if i == 0 else 1, len(ts)):  # t0 của đoạn sau trùng t1 của đoạn trước
            t, f = ts[j], w[j] / w[-1]
            if not L:
                n_, e_ = p0
            elif f <= 0.5:
                n_, e_ = p0[0] + (mid[0] - p0[0]) * f * 2, p0[1] + (mid[1] - p0[1]) * f * 2
                heading = math.degrees(math.atan2(mid[1] - p0[1], mid[0] - p0[0])) % 360
            else:
                n_, e_ = mid[0] + (p1[0] - mid[0]) * (f - 0.5) * 2, mid[1] + (p1[1] - mid[1]) * (f - 0.5) * 2
                heading = math.degrees(math.atan2(p1[1] - mid[1], p1[0] - mid[0])) % 360
            if t in anchor_speed:
                v = anchor_speed[t]
            elif t in (t0, t1):  # biên đoạn: 0 nếu một bên đứng yên / là đầu-cuối quỹ đạo, ngược lại trung bình hai đoạn
                other = leg_v[i - 1] if t == t0 and i > 0 else leg_v[i + 1] if t == t1 and i + 1 < len(lens) else 0.0
                v = (leg_v[i] + other) / 2 if leg_v[i] and other else 0.0
            else:
                v = leg_v[i] * m[j]
            if not L and t not in anchor_speed and t not in (wps[0][0], wps[-1][0]):
                n_, e_ = n_ + rng.uniform(-3e-3, 3e-3), e_ + rng.uniform(-3e-3, 3e-3)  # dao động GPS khi đứng yên (~3 m)
            out.append({"created_at": t, "lat": round(LAT0 + n_ * DEG_PER_KM, 6), "lon": round(LON0 + e_ * DEG_PER_KM, 6),
                        "speed": round(v, 1), "heading": round(heading, 1)})
    return out


def fill(con: sqlite3.Connection) -> list[tuple[str, str, int]]:
    """Ghi ping vào DB (chưa commit). Trả về [(case_id, kind, số ping)]."""
    route = ",".join(f"'{t}'" for t in sorted(ROUTE_VIOLATIONS))
    rows = con.execute(
        f"select case_id, trip_id, driver_ref, violation_type, violation_from, violation_to from cases "
        f"where case_id like 'TEST_C%' and violation_type is not null and violation_type not in ({route})").fetchall()
    done = []
    for case_id, trip, driver, vtype, lo, hi in rows:
        pings = con.execute("select id, speed from driver_gps_ping where driver_ref=? and created_at>=? and created_at<=?",
                            (driver, lo, hi)).fetchall()
        lead = vtype == "OFFER_TIMEOUT" and len(pings) == 1 and (pings[0][1] or 0) > 0
        if pings and not lead:
            continue  # kịch bản đã có ping riêng: giữ nguyên
        kind = "LEAD" if lead else "STILL" if vtype in STILL_TYPES else "TRIP" if vtype in TRIP_TYPES else None
        t = con.execute("select started_at, ended_at, planned_dropoff_lat, planned_dropoff_lon, recorded_dropoff_lat, recorded_dropoff_lon "
                        "from trips where trip_id=?", (trip,)).fetchone()
        if kind is None or t is None:
            continue
        d_lat, d_lon = (t[4], t[5]) if t[4] is not None else (t[2], t[3])
        if d_lat is None:
            continue
        r = con.execute("select actual_distance_m from trip_route where trip_id=?", (trip,)).fetchone()
        dev = con.execute("select device_id from device_info where driver_ref=? limit 1", (driver,)).fetchone()
        track = plan_track(kind, datetime.strptime(t[0], FMT), datetime.strptime(t[1], FMT), (d_lat, d_lon),
                           (r[0] if r and r[0] else 5200.0), lead_kmh=pings[0][1] if lead else 0.0, seed=case_id)
        if lead:
            con.execute("delete from driver_gps_ping where id=?", (pings[0][0],))
        _insert(con, case_id, driver, trip, track, dev[0] if dev else None)
        done.append((case_id, kind, len(track)))
    return done


def _insert(con: sqlite3.Connection, case_id: str, driver: str, trip: str, track: list[dict], device_id: str | None) -> None:
    for p in track:
        con.execute(
            "insert into driver_gps_ping (driver_ref, trip_id, created_at, received_at, lat, lon, accuracy_m, speed, heading, provider, "
            "satellite_count, is_background, is_mock_flag, device_id) values (?,?,?,?,?,?,6.0,?,?,'GPS',14,0,0,?)",
            (driver, trip, _iso(p["created_at"]), _iso(p["created_at"] + timedelta(seconds=2)), p["lat"], p["lon"],
             p["speed"], p["heading"], device_id))
    con.execute("update cases set gps_availability='AVAILABLE' where case_id=?", (case_id,))
    con.execute("delete from analysis_results where case_id=?", (case_id,))  # kết quả cũ dựa trên GPS cũ; lần mở sau quét lại


def fill_route(con: sqlite3.Connection) -> list[tuple[str, str, int]]:
    """ROUTE_DEVIATION: thay ping sơ sài (chỉ vài điểm dừng hoặc đường thẳng sao chép từ case mẫu) bằng quỹ đạo đi vòng.

    Quãng đường = trip_route.actual_distance_m (dài hơn tuyến gợi ý), thời lượng = actual_duration_sec, đường chim bay đầu-cuối ≈ độ dài
    tuyến gợi ý; các điểm dừng (speed 0) của kịch bản giữ nguyên giờ. Case đã có từ 10 ping trở lên coi như đã sinh rồi.
    """
    done = []
    for case_id, trip, driver in con.execute(
            "select case_id, trip_id, driver_ref from cases where case_id like 'TEST_C%' and violation_type='ROUTE_DEVIATION'").fetchall():
        pings = con.execute("select id, created_at, speed, accuracy_m from driver_gps_ping where trip_id=?", (trip,)).fetchall()
        t = con.execute("select started_at, ended_at, planned_dropoff_lat, planned_dropoff_lon, recorded_dropoff_lat, recorded_dropoff_lon "
                        "from trips where trip_id=?", (trip,)).fetchone()
        r = con.execute("select actual_distance_m, actual_duration_sec, alternative_routes_json from trip_route where trip_id=?", (trip,)).fetchone()
        if len(pings) >= 10 or t is None or r is None or not r[0]:
            continue
        d_lat, d_lon = (t[4], t[5]) if t[4] is not None else (t[2], t[3])
        if d_lat is None:
            continue
        start, trip_end = datetime.strptime(t[0], FMT), datetime.strptime(t[1], FMT)
        end = min(start + timedelta(seconds=r[1] or 2880), trip_end)
        alts = json.loads(r[2]) if r[2] else []
        stops = tuple(datetime.strptime(p[1], FMT) for p in pings if p[2] == 0.0 and p[3] != 12.0)  # điểm dừng của kịch bản
        track = plan_track("TRIP", start, end, (d_lat, d_lon), r[0], seed=case_id, stops=stops,
                           chord_m=alts[0]["distance_m"] if alts else None)
        con.execute("delete from driver_gps_ping where trip_id=?", (trip,))
        dev = con.execute("select device_id from device_info where driver_ref=? limit 1", (driver,)).fetchone()
        _insert(con, case_id, driver, trip, track, dev[0] if dev else None)
        done.append((case_id, "ROUTE", len(track)))
    return done


def _km(lat: float, lon: float) -> tuple[float, float]:
    return (lat - LAT0) / DEG_PER_KM, (lon - LON0) / DEG_PER_KM


def _d(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _premature_legs(start, end, drop, anchors, complete, total_km):
    """PREMATURE_STATUS: xe đi qua các mốc ping của kịch bản (vd 08:20 cách điểm đón 800 m, 08:24 tới điểm đón) rồi chở khách tới điểm trả.

    anchors: [(giờ, (bắc, đông), km/h)]. complete=True: bấm "hoàn thành" sớm giữa chuyến (mốc nằm trên đường tới điểm trả)."""
    mn, P = timedelta(minutes=1), (0.0, 0.0)  # điểm đón = gốc toạ độ của kịch bản
    a1 = anchors[0]
    if complete:
        S = (0.3, 0.1)
        l1, l3 = _d(S, P) * 1.05, _d(P, a1[1]) * 1.1
        wps = [(start, S), (start + 6 * mn, P), (start + 10 * mn, P), (a1[0], a1[1]), (end, drop)]
        lens = [l1, 0.0, l3, max(_d(a1[1], drop) * 1.05, total_km - l1 - l3)]
        return wps, lens
    wps, lens = [(start, (a1[1][0] + 0.2, a1[1][1])), (a1[0], a1[1])], [0.22]
    cur_t, cur = a1[0], a1[1]
    if len(anchors) > 1:
        a2 = anchors[1]
        wps.append((a2[0], a2[1])); lens.append(_d(a1[1], a2[1]) * 1.06)
        cur_t, cur = a2[0], a2[1]
    wps.append((cur_t + 4 * mn, cur)); lens.append(0.0)  # chờ khách lên xe
    wps.append((end - 6 * mn, drop)); lens.append(max(_d(cur, drop) * 1.05, total_km - sum(lens)))
    wps.append((end, drop)); lens.append(0.0)
    return wps, lens


def _delivery_legs(start, end, pk, dl, total_km):
    """DELIVERY_FALSE_CONFIRM: lấy hàng ở pk, đi quanh khu vực rồi tới vị trí bấm "đã giao" dl và đứng đó (khách đổi địa chỉ / không gặp được)."""
    mn = timedelta(minutes=1)
    S = (pk[1][0] + 0.5, pk[1][1] + 0.4)
    arrive = pk[0] + 17 * mn if _d(pk[1], dl[1]) > 0.5 else dl[0] - 2 * mn
    l1 = _d(S, pk[1]) * 1.05
    wps = [(start, S), (pk[0], pk[1]), (pk[0] + 2 * mn, pk[1]), (arrive, dl[1]), (dl[0], dl[1]), (end, dl[1])]
    lens = [l1, 0.0, max(_d(pk[1], dl[1]) * 1.05, total_km - l1), 0.0, 0.0]
    return wps, lens


def _delivery_rows(con: sqlite3.Connection, case_id: str) -> dict:
    return {e: (datetime.strptime(tm, FMT), _km(la, lo), (la, lo)) for e, tm, la, lo in con.execute(
        "select event_type, event_time, driver_lat, driver_lon from delivery_order where order_id=(select order_id from cases where case_id=?) "
        "and driver_lat is not null", (case_id,))}


def fill_pickup(con: sqlite3.Connection) -> list[tuple[str, str, int]]:
    """FAKE_TRIP / PREMATURE_STATUS / DELIVERY_FALSE_CONFIRM: thay ping sơ sài (đường thẳng sao chép từ case mẫu hoặc vài điểm đứng yên)
    bằng quỹ đạo khớp trip_route (quãng đường, thời lượng) và đi QUA các mốc vị trí của kịch bản. Case đã có ping do script này sinh (có heading) thì bỏ qua.
    Giao hàng: đồng thời căn lại điểm trả dự kiến/ghi nhận của chuyến cho khớp kịch bản."""
    done = []
    for case_id, trip, driver, vtype in con.execute(
            "select case_id, trip_id, driver_ref, violation_type from cases where case_id like 'TEST_C%' "
            "and violation_type in ('FAKE_TRIP','PREMATURE_STATUS','DELIVERY_FALSE_CONFIRM')").fetchall():
        pings = con.execute("select created_at, lat, lon, speed, accuracy_m, heading from driver_gps_ping where trip_id=? order by created_at", (trip,)).fetchall()
        t = con.execute("select started_at, ended_at, planned_dropoff_lat, planned_dropoff_lon, recorded_dropoff_lat, recorded_dropoff_lon "
                        "from trips where trip_id=?", (trip,)).fetchone()
        r = con.execute("select actual_distance_m, actual_duration_sec from trip_route where trip_id=?", (trip,)).fetchone()
        if vtype == "DELIVERY_FALSE_CONFIRM":
            # Điểm trả dự kiến = địa chỉ khách (gốc toạ độ kịch bản); điểm ghi nhận = nơi tài xế bấm "đã giao" (độ lệch là nội dung vi phạm).
            dl = _delivery_rows(con, case_id).get("DELIVERED")
            want = (LAT0, LON0, *dl[2]) if dl else None
            if want and tuple(t or ())[2:6] != want:
                con.execute("update trips set planned_dropoff_lat=?, planned_dropoff_lon=?, recorded_dropoff_lat=?, recorded_dropoff_lon=? where trip_id=?",
                            (*want, trip))
                con.execute("delete from analysis_results where case_id=?", (case_id,))
        if any(p[5] is not None for p in pings) or t is None or r is None or not r[0]:  # ping sinh ra luôn có heading; kịch bản/sao chép thì không
            continue
        d_lat, d_lon = (t[4], t[5]) if t[4] is not None else (t[2], t[3])
        if d_lat is None:
            continue
        start, end = datetime.strptime(t[0], FMT), datetime.strptime(t[1], FMT)
        drop, total_km = _km(d_lat, d_lon), r[0] / 1000
        anchors = [(datetime.strptime(p[0], FMT), _km(p[1], p[2]), p[3]) for p in pings if p[4] != 12.0 and p[3] is not None]  # ping kịch bản
        if vtype == "FAKE_TRIP":
            track = plan_track("TRIP", start, start + timedelta(seconds=r[1] or 300), (d_lat, d_lon), r[0], seed=case_id)
        elif vtype == "PREMATURE_STATUS":
            if not anchors:
                continue
            complete = con.execute("select 1 from trip_event where trip_id=? and event_type='COMPLETE'", (trip,)).fetchone() is not None
            wps, lens = _premature_legs(start, end, drop, anchors, complete, total_km)
            track = plan_legs(wps, lens, case_id, {a[0]: a[2] for a in anchors})
        else:
            rows = {e: v[:2] for e, v in _delivery_rows(con, case_id).items()}
            if "PICKED_UP" not in rows or "DELIVERED" not in rows:
                continue
            wps, lens = _delivery_legs(start, end, rows["PICKED_UP"], rows["DELIVERED"], total_km)
            track = plan_legs(wps, lens, case_id, {rows["PICKED_UP"][0]: 0.0, rows["DELIVERED"][0]: 0.0})
        con.execute("delete from driver_gps_ping where trip_id=?", (trip,))
        dev = con.execute("select device_id from device_info where driver_ref=? limit 1", (driver,)).fetchone()
        _insert(con, case_id, driver, trip, track, dev[0] if dev else None)
        done.append((case_id, vtype[:4], len(track)))
    return done


def _all(con: sqlite3.Connection) -> list[tuple[str, str, int]]:
    return fill(con) + fill_route(con) + fill_pickup(con)


def main(dry_run: bool) -> None:
    db = Path(make_url(get_settings().database_url).database)
    con = sqlite3.connect(db)
    done = _all(con)
    changes = con.total_changes  # gồm cả căn lại điểm trả giao hàng (không nằm trong `done`)
    con.rollback()  # chạy thử trước: không có gì để làm thì không sao lưu/ghi
    if dry_run or not changes:
        print(f"{'[dry-run] ' if dry_run else ''}{len(done)} case sẽ được sinh GPS: " + ", ".join(sorted({k for _, k, _ in done})) + ". Chưa ghi gì.")
        return
    shutil.copy2(db, db.with_name(f"{db.name}.bak-before-gpstracks-{datetime.now():%Y%m%d%H%M%S}"))
    with con:
        done = _all(con)
    by_kind = {k: sum(1 for _, kk, _ in done if kk == k) for k in sorted({k for _, k, _ in done})}
    print(f"{len(done)} case được sinh GPS {by_kind}, {sum(n for _, _, n in done)} ping; đã sao lưu *.bak-before-gpstracks-*")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
