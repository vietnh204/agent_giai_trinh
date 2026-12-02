"""scripts/fix_template_gps.py: gỡ ping sao chép từ case mẫu khỏi case test, giữ ping kịch bản."""
import sqlite3

from scripts.fix_template_gps import fix, fix_csv

DAY = "2026-11-06"


def _db() -> sqlite3.Connection:
    con = sqlite3.connect(":memory:")
    con.executescript("""
        create table cases (case_id text, trip_id text, driver_ref text, violation_type text, violation_from text, violation_to text, gps_availability text);
        create table driver_gps_ping (id integer primary key, driver_ref text, trip_id text, created_at text, accuracy_m real, speed real);
        create table analysis_results (case_id text, result_json text);
    """)
    return con


def _case(con, n, vtype, driver="DEMO_D102", prefix="TEST"):
    con.execute("insert into cases values (?,?,?,?,?,?, 'AVAILABLE')",
                (f"{prefix}_C{n}", f"{prefix}_T{n}", driver, vtype, f"{DAY} 07:00:00.000000", f"{DAY} 10:20:00.000000"))
    con.execute("insert into analysis_results values (?, '{}')", (f"{prefix}_C{n}",))


def _ping(con, trip, day, hm, driver="DEMO_D102", acc=12.0, speed=None):
    con.execute("insert into driver_gps_ping (driver_ref, trip_id, created_at, accuracy_m, speed) values (?,?,?,?,?)",
                (driver, trip, f"{day} {hm}:00.000000", acc, speed))


def _count(con, trip):
    return con.execute("select count(*) from driver_gps_ping where trip_id is ? ", (trip,)).fetchone()[0]


def test_fix_keeps_scenario_pings_and_drops_template():
    con = _db()
    # 1. IDLE_ONLINE: ping chuyến mẫu (đúng ngày + sai ngày) lẫn ping đứng yên của kịch bản (trip_id NULL)
    _case(con, 1, "IDLE_ONLINE", driver="DEMO_D102")
    for day in ("2026-11-03", DAY):
        _ping(con, "TEST_T1", day, "08:19")
    _ping(con, None, DAY, "08:10", acc=6.0, speed=0.0)
    # 2. ACCOUNT_SHARING: chỉ có ping sao chép
    _case(con, 2, "ACCOUNT_SHARING", driver="DEMO_D103")
    _ping(con, "TEST_T2", DAY, "08:19", driver="DEMO_D103")
    # 3. ROUTE_DEVIATION chỉ có ping chuyến mẫu: giữ bản đúng ngày, bỏ bản sai ngày
    _case(con, 3, "ROUTE_DEVIATION", driver="DEMO_D104")
    _ping(con, "TEST_T3", DAY, "08:19", driver="DEMO_D104")
    _ping(con, "TEST_T3", "2026-11-03", "08:19", driver="DEMO_D104")
    # 4. ROUTE_DEVIATION có ping kịch bản riêng: ping sao chép bị bỏ
    _case(con, 4, "ROUTE_DEVIATION", driver="DEMO_D105")
    _ping(con, "TEST_T4", DAY, "08:19", driver="DEMO_D105")
    _ping(con, "TEST_T4", DAY, "08:28", driver="DEMO_D105", acc=6.0, speed=0.0)
    # 5. case gốc DEMO_: không đụng
    _case(con, 5, "IDLE_ONLINE", driver="DEMO_D106", prefix="DEMO")
    _ping(con, "DEMO_T5", DAY, "08:19", driver="DEMO_D106")

    changed, n = fix(con)

    assert {c for c, _ in changed} == {"TEST_C1", "TEST_C2", "TEST_C3", "TEST_C4"}
    assert n == 2 + 1 + 1 + 1
    assert _count(con, "TEST_T1") == 0 and _count(con, None) == 1  # ping đứng yên của kịch bản còn nguyên
    assert _count(con, "TEST_T2") == 0
    assert _count(con, "TEST_T3") == 1
    assert con.execute("select speed from driver_gps_ping where trip_id='TEST_T4'").fetchall() == [(0.0,)]
    assert _count(con, "DEMO_T5") == 1
    avail = dict(con.execute("select case_id, gps_availability from cases"))
    assert avail == {"TEST_C1": "AVAILABLE", "TEST_C2": "MISSING", "TEST_C3": "AVAILABLE", "TEST_C4": "AVAILABLE", "DEMO_C5": "AVAILABLE"}
    # kết quả thẩm định cũ của case bị đổi bị xóa; case không đổi giữ nguyên
    assert [r[0] for r in con.execute("select case_id from analysis_results")] == ["DEMO_C5"]
    assert fix(con) == ([], 0)  # chạy lại là no-op


def test_fix_csv_drops_rows_of_changed_trips(tmp_path):
    p = tmp_path / "gps.csv"
    p.write_text("point_id,trip_id,lat\nA,TEST_T1,1\nB,TEST_T2,2\nC,DEMO_T9,3\n", encoding="utf-8")
    assert fix_csv(p, {"TEST_T1", "TEST_T2"}) == 2
    assert p.read_text(encoding="utf-8").splitlines() == ["point_id,trip_id,lat", "C,DEMO_T9,3"]
