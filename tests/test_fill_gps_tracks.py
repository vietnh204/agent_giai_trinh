"""scripts/fill_gps_tracks.py: nhật ký GPS có tốc độ cho case test không thuộc nhóm đón/trả/giao hàng."""
import math
import sqlite3
from datetime import datetime

from scripts.fill_gps_tracks import DEG_PER_KM, LAT0, LON0, fill, fill_pickup, fill_route, plan_legs, plan_track

START, END = datetime(2026, 11, 11, 8, 10), datetime(2026, 11, 11, 8, 58)
DROP = (10.8069, 106.7209)


def _km(a, b):
    dlat = math.radians(b["lat"] - a["lat"])
    dlon = math.radians(b["lon"] - a["lon"])
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a["lat"])) * math.cos(math.radians(b["lat"])) * math.sin(dlon / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _implied_matches_reported(track):
    for a, b in zip(track, track[1:]):
        hours = (b["created_at"] - a["created_at"]).total_seconds() / 3600
        reported = (a["speed"] + b["speed"]) / 2
        assert abs(_km(a, b) / hours - reported) <= max(1.0, reported * 0.05), (a, b)


def test_trip_track_matches_distance_and_ends_at_dropoff():
    t = plan_track("TRIP", START, END, DROP, 5200)
    assert len(t) == 25 and t[0]["created_at"] == START and t[-1]["created_at"] == END
    assert (t[-1]["lat"], t[-1]["lon"]) == DROP
    assert abs(sum(_km(a, b) for a, b in zip(t, t[1:])) - 5.2) < 0.15  # = trip_route.actual_distance_m
    assert t[0]["speed"] == 0 and t[-1]["speed"] == 0 and max(p["speed"] for p in t) > 0
    _implied_matches_reported(t)


def test_still_track_does_not_move():
    t = plan_track("STILL", START, END, DROP, 5200, seed="TEST_C1")
    assert len(t) == 5 and {p["speed"] for p in t} == {0.0}
    assert max(_km(a, b) for a in t for b in t) < 0.015  # dao động GPS ≤ ~10 m


def test_lead_track_keeps_the_original_moving_ping_and_moves_continuously():
    t = plan_track("LEAD", START, END, DROP, 5200, lead_kmh=55.0)
    at_0803 = next(p for p in t if p["created_at"] == datetime(2026, 11, 11, 8, 3))
    assert at_0803["speed"] == 55.0
    pre = [p for p in t if p["created_at"] < START]
    assert len(pre) == 10 and min(p["speed"] for p in pre) > 0  # liên tục di chuyển tới lúc nhận chuyến
    assert all(a["created_at"] < b["created_at"] for a, b in zip(t, t[1:]))
    _implied_matches_reported(t)


def _db():
    con = sqlite3.connect(":memory:")
    con.executescript("""
        create table cases (case_id text, trip_id text, driver_ref text, violation_type text, violation_from text, violation_to text, gps_availability text, order_id text);
        create table trip_event (trip_id text, event_type text);
        create table delivery_order (order_id text, event_type text, event_time text, driver_lat real, driver_lon real);
        create table trips (trip_id text, started_at text, ended_at text, planned_dropoff_lat real, planned_dropoff_lon real,
                            recorded_dropoff_lat real, recorded_dropoff_lon real);
        create table trip_route (trip_id text, actual_distance_m real, actual_duration_sec int, alternative_routes_json text);
        create table device_info (driver_ref text, device_id text);
        create table analysis_results (case_id text, result_json text);
        create table driver_gps_ping (id integer primary key, driver_ref text, trip_id text, created_at text, received_at text, lat real, lon real,
            accuracy_m real, speed real, heading real, provider text, satellite_count int, is_background int, is_mock_flag int, gap_seconds real, device_id text);
    """)
    return con


def _case(con, n, vtype, driver):
    con.execute("insert into cases (case_id, trip_id, driver_ref, violation_type, violation_from, violation_to, gps_availability) values (?,?,?,?, '2026-11-11 07:00:00.000000', '2026-11-11 10:20:00.000000', 'MISSING')",
                (f"TEST_C{n}", f"TEST_T{n}", driver, vtype))
    con.execute("insert into trips values (?, '2026-11-11 08:10:00.000000', '2026-11-11 08:58:00.000000', 10.8069, 106.7209, 10.8069, 106.7209)", (f"TEST_T{n}",))
    con.execute("insert into trip_route values (?, 5200, 2880, '[{\"distance_m\": 4000}]')", (f"TEST_T{n}",))
    con.execute("insert into device_info values (?, ?)", (driver, f"DEV_{driver}"))
    con.execute("insert into analysis_results values (?, '{}')", (f"TEST_C{n}",))


def _ping(con, driver, hm, speed):
    con.execute("insert into driver_gps_ping (driver_ref, created_at, lat, lon, speed) values (?, ?, 10.78, 106.70, ?)",
                (driver, f"2026-11-11 {hm}:00.000000", speed))


def test_fill_picks_only_cases_without_scenario_pings_and_is_idempotent():
    con = _db()
    _case(con, 1, "ACCOUNT_SHARING", "D1")        # không ping -> TRIP
    _case(con, 2, "ACCEPT_THEN_CANCEL", "D2")     # không ping -> STILL
    _case(con, 3, "IDLE_ONLINE", "D3")            # có ping kịch bản (đứng yên) -> giữ nguyên
    _ping(con, "D3", "08:10", 0.0)
    _case(con, 4, "OFFER_TIMEOUT", "D4")          # đúng 1 ping đang chạy -> LEAD, ping lẻ được thay
    _ping(con, "D4", "08:03", 55.0)
    _case(con, 5, "ROUTE_DEVIATION", "D5")        # nhóm lộ trình: không đụng
    _case(con, 6, "GPS_SPOOFING", "D6")           # loại không có kiểu sinh: không đụng

    done = {c: (k, n) for c, k, n in fill(con)}

    assert done == {"TEST_C1": ("TRIP", 25), "TEST_C2": ("STILL", 5), "TEST_C4": ("LEAD", 35)}
    count = lambda d: con.execute("select count(*) from driver_gps_ping where driver_ref=?", (d,)).fetchone()[0]  # noqa: E731
    assert (count("D1"), count("D2"), count("D3"), count("D4"), count("D5"), count("D6")) == (25, 5, 1, 35, 0, 0)
    assert con.execute("select count(*) from driver_gps_ping where driver_ref='D4' and speed=55.0 and created_at like '%08:03:00%'").fetchone()[0] == 1
    assert con.execute("select distinct device_id, trip_id from driver_gps_ping where driver_ref='D1'").fetchall() == [("DEV_D1", "TEST_T1")]
    assert dict(con.execute("select case_id, gps_availability from cases")) == {
        "TEST_C1": "AVAILABLE", "TEST_C2": "AVAILABLE", "TEST_C3": "MISSING", "TEST_C4": "AVAILABLE", "TEST_C5": "MISSING", "TEST_C6": "MISSING"}
    assert sorted(r[0] for r in con.execute("select case_id from analysis_results")) == ["TEST_C3", "TEST_C5", "TEST_C6"]
    assert fill(con) == []  # chạy lại là no-op


def test_detour_track_has_scenario_stop_and_real_distance():
    stops = (datetime(2026, 11, 11, 8, 28), datetime(2026, 11, 11, 8, 31))
    t = plan_track("TRIP", START, datetime(2026, 11, 11, 8, 55), DROP, 9400, seed="x", stops=stops, chord_m=6700)
    at = {p["created_at"]: p for p in t}
    assert all(at[s]["speed"] == 0 for s in stops) and (at[stops[0]]["lat"], at[stops[0]]["lon"]) == (at[stops[1]]["lat"], at[stops[1]]["lon"])
    assert (t[-1]["lat"], t[-1]["lon"]) == DROP
    assert abs(sum(_km(a, b) for a, b in zip(t, t[1:])) - 9.4) < 0.3          # quãng đường thật = trip_route
    assert abs(_km(t[0], t[-1]) - 6.7) < 1.2                                    # chim bay ≈ tuyến gợi ý: đi vòng chứ không đi thẳng
    _implied_matches_reported(t)


def test_fill_route_replaces_sparse_pings_keeping_stop_times_and_is_idempotent():
    con = _db()
    _case(con, 1, "ROUTE_DEVIATION", "D1")        # 2 ping đứng yên của kịch bản
    for hm in ("08:28", "08:31"):
        con.execute("insert into driver_gps_ping (driver_ref, trip_id, created_at, lat, lon, speed, accuracy_m) values ('D1','TEST_T1',?,10.8,106.7,0.0,6.0)",
                    (f"2026-11-11 {hm}:00.000000",))
    _case(con, 2, "ROUTE_DEVIATION", "D2")        # 5 ping thẳng sao chép từ case mẫu (speed NULL)
    for m in range(5):
        con.execute("insert into driver_gps_ping (driver_ref, trip_id, created_at, lat, lon, accuracy_m) values ('D2','TEST_T2',?,10.8,106.7,12.0)",
                    (f"2026-11-11 08:{19 + 9 * m:02d}:00.000000",))
    _case(con, 3, "FAKE_TRIP", "D3")              # loại khác trong nhóm: không đụng

    assert {c: k for c, k, _ in fill_route(con)} == {"TEST_C1": "ROUTE", "TEST_C2": "ROUTE"}
    for d in ("D1", "D2"):
        assert con.execute("select count(*) from driver_gps_ping where driver_ref=? and speed is not null", (d,)).fetchone()[0] >= 25
    stop = con.execute("select speed from driver_gps_ping where driver_ref='D1' and created_at in "
                       "('2026-11-11 08:28:00.000000','2026-11-11 08:31:00.000000')").fetchall()
    assert stop == [(0.0,), (0.0,)]
    assert con.execute("select count(*) from driver_gps_ping where driver_ref='D3'").fetchone()[0] == 0
    assert fill_route(con) == []  # chạy lại là no-op


T = lambda hm: datetime.strptime(f"2026-11-11 {hm}", "%Y-%m-%d %H:%M")  # noqa: E731
LL = lambda n, e: (round(LAT0 + n * DEG_PER_KM, 6), round(LON0 + e * DEG_PER_KM, 6))  # noqa: E731


def test_legs_pass_exactly_through_anchors_and_keep_leg_lengths():
    wps = [(T("08:10"), (1.0, 0.0)), (T("08:20"), (0.8, 0.0)), (T("08:24"), (0.0, 0.0)), (T("08:28"), (0.0, 0.0)), (T("08:52"), (3.33, 2.22))]
    lens = [0.22, 0.85, 0.0, 4.2]
    t = plan_legs(wps, lens, "seed", {T("08:20"): 5.0, T("08:24"): 0.0})
    at = {p["created_at"]: p for p in t}
    assert (at[T("08:20")]["lat"], at[T("08:20")]["lon"]) == LL(0.8, 0.0) and at[T("08:20")]["speed"] == 5.0
    assert (at[T("08:24")]["lat"], at[T("08:24")]["lon"]) == LL(0.0, 0.0) and at[T("08:24")]["speed"] == 0.0
    assert (t[-1]["lat"], t[-1]["lon"]) == LL(3.33, 2.22) and t[0]["created_at"] == T("08:10")
    assert all(a["created_at"] < b["created_at"] for a, b in zip(t, t[1:]))
    assert abs(sum(_km(a, b) for a, b in zip(t, t[1:])) - sum(lens)) < 0.25
    assert all(p["speed"] == 0 for p in t if T("08:28") < p["created_at"] < T("08:29"))  # (không có ping ngoài lưới)
    assert max(_km(a, b) for a in t if T("08:24") <= a["created_at"] <= T("08:28") for b in t if T("08:24") <= b["created_at"] <= T("08:28")) < 0.015


def _pickup_db():
    con = _db()
    for n, vtype in enumerate(("PREMATURE_STATUS", "PREMATURE_STATUS", "DELIVERY_FALSE_CONFIRM", "DELIVERY_FALSE_CONFIRM", "FAKE_TRIP"), 1):
        _case(con, n, vtype, f"D{n}")
        con.execute("update cases set order_id=? where case_id=?", (f"ORD{n}", f"TEST_C{n}"))
    scen = lambda n, hm, nn, ee, v: con.execute(  # noqa: E731
        "insert into driver_gps_ping (driver_ref, trip_id, created_at, lat, lon, speed, accuracy_m) values (?,?,?,?,?,?,6.0)",
        (f"D{n}", f"TEST_T{n}", f"2026-11-11 {hm}:00.000000", *LL(nn, ee), v))
    scen(1, "08:20", 0.8, 0.0, 5.0); scen(1, "08:24", 0.0, 0.0, 0.0)           # PREMATURE kiểu đón sớm
    scen(2, "08:40", 1.4, 0.0, 5.0)                                              # PREMATURE kiểu hoàn thành sớm
    con.execute("insert into trip_event values ('TEST_T2', 'COMPLETE')")
    for n, (la, lo) in ((3, (1.2, 0.0)), (4, (0.03, 0.0))):                       # giao hàng: cách địa chỉ 1,2 km / đúng địa chỉ
        for ev, hm, pos in (("PICKED_UP", "08:15", (0.0, 0.0)), ("DELIVERED", "08:50", (la, lo))):
            con.execute("insert into delivery_order values (?,?,?,?,?)", (f"ORD{n}", ev, f"2026-11-11 {hm}:00.000000", *LL(*pos)))
    con.execute("update trip_route set actual_distance_m=850, actual_duration_sec=300 where trip_id='TEST_T5'")
    for m in range(5):                                                           # FAKE_TRIP: 5 ping thẳng sao chép
        con.execute("insert into driver_gps_ping (driver_ref, trip_id, created_at, lat, lon, accuracy_m) values ('D5','TEST_T5',?,10.8,106.7,12.0)",
                    (f"2026-11-11 08:{19 + 9 * m:02d}:00.000000",))
    return con


def _track(con, n):
    return [dict(zip(("t", "lat", "lon", "speed"), r)) for r in con.execute(
        "select created_at, lat, lon, speed from driver_gps_ping where trip_id=? order by created_at", (f"TEST_T{n}",))]


def test_fill_pickup_hits_scenario_anchors_and_trip_route():
    con = _pickup_db()
    assert {c for c, _, _ in fill_pickup(con)} == {f"TEST_C{n}" for n in range(1, 6)}

    def at(n, hm):
        return next(p for p in _track(con, n) if p["t"] == f"2026-11-11 {hm}:00.000000")

    p = at(1, "08:20"); assert (p["lat"], p["lon"], p["speed"]) == (*LL(0.8, 0.0), 5.0)
    p = at(1, "08:24"); assert (p["lat"], p["lon"], p["speed"]) == (*LL(0.0, 0.0), 0.0)
    p = at(2, "08:40"); assert (p["lat"], p["lon"], p["speed"]) == (*LL(1.4, 0.0), 5.0)
    p = at(3, "08:50"); assert (p["lat"], p["lon"], p["speed"]) == (*LL(1.2, 0.0), 0.0)
    p = at(4, "08:50"); assert (p["lat"], p["lon"], p["speed"]) == (*LL(0.03, 0.0), 0.0)
    for n in range(1, 5):  # quãng đường = trip_route (5,2 km), đủ dày để có nhật ký tốc độ
        t = _track(con, n)
        assert len(t) >= 20 and abs(sum(_km(a, b) for a, b in zip(t, t[1:])) - 5.2) < 0.6, n
    t = _track(con, 5)  # cuốc ảo 850 m trong 5 phút, kết thúc tại điểm trả
    assert abs(sum(_km(a, b) for a, b in zip(t, t[1:])) - 0.85) < 0.1 and (t[-1]["lat"], t[-1]["lon"]) == (10.8069, 106.7209)
    assert t[-1]["t"] == "2026-11-11 08:15:00.000000" and len(t) >= 6
    # giao hàng: điểm trả dự kiến = địa chỉ khách (gốc), ghi nhận = nơi bấm "đã giao"
    plan = lambda n: con.execute("select planned_dropoff_lat, planned_dropoff_lon, recorded_dropoff_lat, recorded_dropoff_lon from trips where trip_id=?", (f"TEST_T{n}",)).fetchone()  # noqa: E731
    assert plan(3) == (LAT0, LON0, *LL(1.2, 0.0)) and plan(4) == (LAT0, LON0, *LL(0.03, 0.0))
    assert plan(1) == (10.8069, 106.7209, 10.8069, 106.7209)  # nhóm khác không bị đổi
    assert fill_pickup(con) == []  # chạy lại là no-op
    assert plan(3) == (LAT0, LON0, *LL(1.2, 0.0))
