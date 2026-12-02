import sqlite3, json, math, collections, sys
con = sqlite3.connect("data/test.db"); con.row_factory = sqlite3.Row
FMT = "%Y-%m-%d %H:%M:%S.%f"
from datetime import datetime
P = lambda v: datetime.strptime(v, FMT) if v else None
q = lambda s, *a: [dict(r) for r in con.execute(s, a)]
cases = q("select * from cases where case_id like 'TEST_C%' and violation_type is not null")
tabs = [r["name"] for r in q("select name from sqlite_master where type='table'")]
cols = {t: {r["name"] for r in q(f"pragma table_info({t})")} for t in tabs}
issues = collections.defaultdict(list)
def bad(kind, case, msg): issues[kind].append((case, msg))
def hav(a, b, c, d):
    p1, p2 = math.radians(a), math.radians(c); dl = math.radians(d - b)
    x = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*6371*math.asin(math.sqrt(x))
trip2case = {c["trip_id"]: c for c in cases}
for c in cases:
    cid, trip, drv = c["case_id"], c["trip_id"], c["driver_ref"]
    lo, hi = c["violation_from"], c["violation_to"]
    day = lo[:10]
    t = q("select * from trips where trip_id=?", trip)
    if not t: bad("A.chuyến không tồn tại", cid, trip); continue
    t = t[0]
    if t["driver_ref"] != drv: bad("A.trip khác tài xế", cid, t["driver_ref"])
    if t["started_at"][:10] != day: bad("B.trip lệch ngày cửa sổ", cid, f'{t["started_at"]} vs {lo}')
    if t["ended_at"] and t["ended_at"] < t["started_at"]: bad("B.ended<started", cid, "")
    if c["occurred_at"][:10] != day or not (lo <= c["occurred_at"] <= hi): bad("B.occurred_at ngoài cửa sổ", cid, c["occurred_at"])
    # dòng theo chuyến nhưng ngoài ngày / sai tài xế
    for tb in tabs:
        cc = cols[tb]
        if "trip_id" in cc and tb not in ("trips", "case_trips", "cases"):
            for r in q(f"select * from {tb} where trip_id=?", trip):
                if "driver_ref" in cc and r["driver_ref"] and r["driver_ref"] != drv: bad("A.dòng khác tài xế", cid, f"{tb}")
    # GPS
    pings = q("select * from driver_gps_ping where trip_id=? order by created_at", trip)
    for r in pings:
        if r["created_at"][:10] != day: bad("B.ping lệch ngày", cid, r["created_at"])
        if r["received_at"] and r["received_at"] < r["created_at"]: bad("B.ping received<created", cid, "")
    mx = 0; mxs = None
    for a, b in zip(pings, pings[1:]):
        dt = (P(b["created_at"]) - P(a["created_at"])).total_seconds()
        if dt > 0:
            v = hav(a["lat"], a["lon"], b["lat"], b["lon"]) / dt * 3600
            if v > mx: mx, mxs = v, (a["created_at"][11:16], b["created_at"][11:16])
    if mx > 150 and c["violation_type"] != "GPS_SPOOFING": bad("C.tốc độ ngầm >150km/h giữa 2 ping", cid, f"{mx:.0f} km/h {mxs}")
    base = [r for r in pings if r["accuracy_m"] == 12.0 and r["speed"] is None]
    scen = [r for r in pings if not (r["accuracy_m"] == 12.0 and r["speed"] is None)]
    if base and scen: bad("C.ping chuyến gốc lẫn ping kịch bản", cid, f"{len(base)} gốc + {len(scen)} kịch bản")
    # offer thứ tự
    for r in q("select * from trip_offer where trip_id=?", trip):
        seq = [r[k] for k in ("sent_at", "delivered_at", "displayed_at", "responded_at") if r[k]]
        if seq != sorted(seq): bad("B.offer sai thứ tự thời gian", cid, r["offer_id"])
    for r in q("select * from trip_event where trip_id=?", trip):
        if r["event_received_at"] and r["event_received_at"] < r["event_created_at"]: bad("B.event received<created", cid, r["event_id"])
        if r["event_created_at"][:10] != day: bad("B.event lệch ngày", cid, r["event_id"])
    for r in q("select * from app_event_log where trip_id=?", trip):
        if r["server_time"] and r["client_time"] and r["server_time"] < r["client_time"]: bad("B.app_event server<client", cid, r["event_type"])
    # trạng thái tài xế trong ngày
    for r in q("select * from driver_status_log where driver_ref=? and from_time like ?", drv, day + "%"):
        if r["status"] == "OFFLINE" and r["screen_on"] == 1 and r["app_state"] == "FOREGROUND" and r["status_source"] == "SYSTEM":
            bad("D.OFFLINE do hệ thống nhưng app FOREGROUND + màn hình bật", cid, r["from_time"][11:16])
        if r["to_time"] and r["to_time"] < r["from_time"]: bad("B.status to<from", cid, "")
    # có ít nhất dữ liệu quét nền
    if not q("select 1 from trip_offer where trip_id=?", trip): bad("E.thiếu trip_offer (chưa nạp kịch bản)", cid, "")
    if not q("select 1 from trip_fare where trip_id=?", trip): bad("E.thiếu trip_fare", cid, "")
    # explanation
    ex = q("select * from explanations where case_id=? order by version desc", cid)
    if not ex or not (ex[0]["text"] or "").strip(): bad("F.giải trình mới nhất rỗng/không có", cid, "")
    elif not ex[0]["reason_code"]: bad("F.giải trình không có reason_code", cid, "")
    if q("select 1 from explanations where case_id=? and text=''", cid) and len(ex) > 1: pass
gold = {json.loads(l)["case_id"] for l in open("data/test/gold_labels.jsonl", encoding="utf-8") if l.strip()}
for c in cases:
    if c["case_id"] not in gold: bad("G.thiếu gold label", c["case_id"], "")
tot = len(cases)
print("số case:", tot)
for k in sorted(issues):
    v = issues[k]; print(f"\n[{k}] {len(v)} lỗi / {len({c for c,_ in v})} case")
    for cid, m in v[:4]: print("   ", cid, m)
