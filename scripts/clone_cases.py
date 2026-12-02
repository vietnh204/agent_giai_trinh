"""Nhân bản case test sang một tài xế khác để thử trên UI (trạng thái AWAITING_EXPLANATION, chưa có giải trình).

Với mỗi case nguồn, sao chép đúng những gì judge nhìn thấy: các bảng quét theo tài xế + cửa sổ vi phạm (kể cả GPS đã sinh, dữ liệu bù),
chuyến/lộ trình/cước của chuyến, trạng thái nguồn dữ liệu và bối cảnh bản đồ của đúng ngày đó. Mỗi case sang một ngày trống mới
(cửa sổ quét tách biệt, bối cảnh bản đồ chỉ lọc theo thời gian), mọi mã (case, chuyến, sự kiện, offer...) thêm hậu tố theo tài xế mới.
Tài xế mới được tạo qua startup của app (cần DEMO_USER_PASSWORD); giải trình + ảnh để tài xế tự nộp trên UI: script in sẵn lời giải trình
và đường dẫn ảnh của case nguồn.

Dùng: python scripts/clone_cases.py DEMO_DRIVER "Tên hiển thị" CASE_ID [CASE_ID...]   (DB từ DATABASE_URL, fixture từ DATA_DIR trong .env)
      python scripts/clone_cases.py --fill-appeal DEMO_DRIVER   (điền sẵn giải trình + ảnh của case nguồn vào các case đã nhân bản)
Chạy lại là no-op với case đã nhân bản / đã điền. Sao lưu DB trước khi ghi.
"""
import hashlib
import json
import re
import shutil
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.judge.scan_registry import _SUBJECT_ALIAS, _TIME_COLS  # noqa: E402

FMT = "%Y-%m-%d %H:%M:%S.%f"
# Cột khóa duy nhất cần đổi mã khi nhân bản (trip_id, case_id xử lý riêng).
UNIQUE_ID = {"trip_event": "event_id", "trip_offer": "offer_id", "depot_repair_order": "ticket_id", "support_case": "support_case_id",
             "payment_transaction": "txn_id", "trip_media": "media_id"}
SPECIAL = {"map_context", "account_link", "vehicle_registry"}  # xử lý riêng
DT = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?")


def shift_text(s: str, delta: timedelta) -> str:
    """Dời mọi mốc 'YYYY-MM-DD HH:MM:SS[.ffffff]' trong chuỗi đi delta, giữ nguyên định dạng."""
    def one(m: re.Match) -> str:
        t = m.group(0)
        dt = datetime.strptime(t if "." in t else t + ".0", "%Y-%m-%d %H:%M:%S.%f") + delta
        return dt.strftime("%Y-%m-%d %H:%M:%S") + (t[19:] if "." in t else "")
    return DT.sub(one, s)


class Cloner:
    def __init__(self, con: sqlite3.Connection, driver: str):
        self.con, self.driver, self.tag = con, driver, driver.removeprefix("DEMO_")
        self.cols: dict[str, list[str]] = {}

    def columns(self, table: str) -> list[str]:
        if table not in self.cols:
            self.cols[table] = [r[1] for r in self.con.execute(f"pragma table_info({table})")]
        return self.cols[table]

    def select(self, table: str, where: str, args: tuple) -> list[dict]:
        cur = self.con.execute(f"select * from {table} where {where}", args)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def window_rows(self, case: dict) -> dict[str, list[dict]]:
        d, lo, hi, trip = case["driver_ref"], case["violation_from"], case["violation_to"], case["trip_id"]
        out: dict[str, list[dict]] = {}
        for tb, (a, b) in _TIME_COLS.items():
            if tb in SPECIAL:
                continue
            sub = _SUBJECT_ALIAS.get(tb, "driver_ref")
            win = f"{a}>=? and {a}<=?" if not b else f"{a}<=? and ({b} is null or {b}>=?)"
            wargs = (lo, hi) if not b else (hi, lo)
            where, args = f"{sub}=? and {win}", (d, *wargs)
            if "trip_id" in self.columns(tb) and sub == "driver_ref":
                where, args = f"(({where}) or trip_id=?)", (*args, trip)
            rows = self.select(tb, where, args)
            # Dòng gắn với chuyến khác của tài xế không thuộc case này.
            rows = [r for r in rows if r.get("trip_id") in (None, trip)] if "trip_id" in self.columns(tb) else rows
            if rows:
                out[tb] = rows
        for tb in ("trip_route", "trip_fare"):
            rows = self.select(tb, "trip_id=?", (trip,))
            if rows:
                out[tb] = rows
        return out

    def clone(self, case: dict, day: date, fixtures: dict[str, list]) -> dict:
        src_day = datetime.strptime(case["violation_from"], FMT).date()
        delta = timedelta(days=(day - src_day).days)
        tag, d = self.tag, case["driver_ref"]
        rows = self.window_rows(case)
        trip_row = self.select("trips", "trip_id=?", (case["trip_id"],))
        rows["trips"] = trip_row
        # Bối cảnh bản đồ của đúng ngày này: hết hiệu lực trong ngày vi phạm (loại nền dài hạn dùng chung đã có sẵn).
        rows["map_context"] = self.select("map_context", "substr(valid_to,1,10)=?", (src_day.isoformat(),))
        rows["account_link"] = self.select("account_link", "account_id=? and last_seen>=? and last_seen<=?",
                                           (d, case["violation_from"], case["violation_to"]))
        base_cut = (src_day - timedelta(days=90)).isoformat()
        rows["vehicle_registry"] = self.select("vehicle_registry", "assigned_driver_ref=? and assignment_to is null and assignment_from<?", (d, base_cut))
        rows["data_source_status"] = self.select("data_source_status", "driver_ref=? and from_time<=? and to_time>=?",
                                                 (d, case["violation_to"], case["violation_from"]))
        # Bảng mã: mã cũ -> mã mới (nối hậu tố), dùng để sửa cả các tham chiếu nằm trong chuỗi/JSON.
        ids = {case["case_id"], case["trip_id"]}
        for tb, col in UNIQUE_ID.items():
            ids |= {r[col] for r in rows.get(tb, []) if r.get(col)}
        idre = re.compile("|".join(re.escape(i) for i in sorted(ids, key=len, reverse=True)))
        subs = [(re.compile(re.escape(d)), self.driver), (re.compile(r"DEMO_DEV_X\d+"), f"DEMO_DEV_X_{tag}"),
                (re.compile(r"DEMO_DEV\d+"), f"DEMO_DEV_{tag}"), (re.compile(r"30A-DEMO\.\d+"), f"30A-DEMO.{tag}"),
                (re.compile(r"CUST_T(\d+)"), rf"CUST_T\1_{tag}")]

        def fix(v, shift=True):
            if not isinstance(v, str):
                return v
            v = idre.sub(lambda m: f"{m.group(0)}_{tag}", v)
            for rx, rep in subs:
                v = rx.sub(rep, v)
            return shift_text(v, delta) if shift else v

        new_case = f"{case['case_id']}_{tag}"
        counts = {}
        for tb, rs in rows.items():
            for r in rs:
                # Dòng gốc của xe có ngày tuyệt đối (không dời) và chỉ thêm một lần cho mỗi tài xế mới.
                new = {k: fix(v, shift=tb != "vehicle_registry") for k, v in r.items() if k != "id"}
                if tb == "vehicle_registry" and self.con.execute(
                        "select 1 from vehicle_registry where plate=? and assignment_from=? and assigned_driver_ref=?",
                        (new["plate"], new["assignment_from"], self.driver)).fetchone():
                    continue
                if tb == "trip_event" and r.get("case_id") != case["case_id"]:
                    new["case_id"] = None
                elif tb == "trip_event":
                    new["case_id"] = new_case
                self.con.execute(f"insert into {tb} ({','.join(new)}) values ({','.join('?' * len(new))})", list(new.values()))
                counts[tb] = counts.get(tb, 0) + 1

        # Fixture: case + giải trình v1 rỗng (app tạo ticket PENDING và đọc danh sách case từ đây) + chuyến.
        iso = lambda s: datetime.strptime(shift_text(s, delta), FMT).strftime("%Y-%m-%dT%H:%M:%S+07:00")  # noqa: E731
        t = trip_row[0]
        fixtures["cases"].append({
            "case_id": new_case, "trip_id": f"{case['trip_id']}_{tag}", "driver_ref": self.driver, "tenant_id": case["tenant_id"],
            "market": case["market"], "use_case_code": case["use_case_code"], "occurred_at": iso(case["occurred_at"]),
            "flagged_at": iso(case["flagged_at"]), "flag_reason": case["flag_reason"], "flag_source": case["flag_source"],
            "case_version": 1, "explanation_version": 1, "gps_availability": case["gps_availability"], "status": "AWAITING_EXPLANATION",
            "violation_type": case["violation_type"], "violation_from": iso(case["violation_from"]), "violation_to": iso(case["violation_to"])})
        fixtures["explanations"].append({
            "case_id": new_case, "explanation_id": f"EXP_{new_case}_1", "version": 1, "submitted_at": iso(case["flagged_at"]), "text": "", "evidence_ids": []})
        fixtures["trips"].append({
            "trip_id": f"{case['trip_id']}_{tag}", "driver_ref": self.driver, "started_at": iso(t["started_at"]), "ended_at": iso(t["ended_at"]),
            "planned_dropoff": {"lat": t["planned_dropoff_lat"], "lon": t["planned_dropoff_lon"]},
            "recorded_dropoff": {"lat": t["recorded_dropoff_lat"], "lon": t["recorded_dropoff_lon"]}, "status": t["status"],
            "source_ref": f"test_trip:{case['trip_id']}_{tag}"})
        return {"case_id": new_case, "day": day.isoformat(), "rows": counts}


def append_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def fill_appeals(driver: str) -> None:
    """Điền giải trình v2 (lời giải trình + ảnh) của case nguồn vào case nhân bản còn trống, trạng thái PENDING_REVIEW như case nguồn
    (tài xế vẫn nộp lại được). Giải trình + ticket được app nạp từ explanations.jsonl lúc khởi động; ảnh được sao thành tệp riêng."""
    settings = get_settings()
    db, data_dir = Path(make_url(settings.database_url).database), Path(settings.data_dir)
    tag, ev_dir = driver.removeprefix("DEMO_"), Path(settings.data_dir) / "evidence"
    con = sqlite3.connect(db)
    now = datetime.now().astimezone()
    jobs = []
    for case_id, in con.execute("select case_id from cases where driver_ref=? and explanation_version=1 and status='AWAITING_EXPLANATION'", (driver,)).fetchall():
        src = case_id.removesuffix(f"_{tag}")
        e = con.execute("select text, evidence_ids_json from explanations where case_id=? and text!='' order by version desc limit 1", (src,)).fetchone()
        if src != case_id and e:
            jobs.append((case_id, src, e[0], json.loads(e[1])))
    if not jobs:
        print("Không có case nào cần điền giải trình.")
        con.close()
        return
    shutil.copy2(db, db.with_name(f"{db.name}.bak-before-appeal-{datetime.now():%Y%m%d%H%M%S}"))
    expl, manifest, new_ids = [], [], {}
    with con:
        for case_id, src, text, ev_ids in jobs:
            mine = []
            for ev in ev_ids:
                r = con.execute("select mime_type, size_bytes, sha256, storage_ref from evidence where evidence_id=?", (ev,)).fetchone()
                new_ev = "EV_" + hashlib.sha1(f"{case_id}:{ev}".encode()).hexdigest()[:12]
                ref = new_ev + Path(r[3]).suffix
                shutil.copy2(ev_dir / r[3], ev_dir / ref)
                row = {"evidence_id": new_ev, "case_id": case_id, "uploader_role": "DRIVER", "mime_type": r[0], "size_bytes": r[1],
                       "sha256": r[2], "storage_ref": ref, "uploaded_at": now.isoformat()}
                con.execute("insert into evidence (evidence_id, case_id, uploader_role, mime_type, size_bytes, sha256, storage_ref, uploaded_at)"
                            " values (?,?,?,?,?,?,?,?)", (new_ev, case_id, "DRIVER", r[0], r[1], r[2], ref, now.strftime("%Y-%m-%d %H:%M:%S.%f")))
                manifest.append(row)
                mine.append(new_ev)
            con.execute("update cases set explanation_version=2, status='PENDING_REVIEW' where case_id=?", (case_id,))
            expl.append({"case_id": case_id, "explanation_id": f"EXP_{case_id}_2", "version": 2, "submitted_at": now.isoformat(), "text": text, "evidence_ids": mine})
            new_ids[case_id] = mine
    con.close()
    append_jsonl(data_dir / "explanations.jsonl", expl)
    append_jsonl(ev_dir / "manifest.jsonl", manifest)
    cases_path = data_dir / "cases.jsonl"  # danh sách case của app đọc từ đây: cập nhật phiên bản giải trình + trạng thái
    lines = []
    for ln in cases_path.read_text(encoding="utf-8").splitlines():
        c = json.loads(ln) if ln.strip() else None
        if c and c["case_id"] in new_ids:
            c["explanation_version"], c["status"] = 2, "PENDING_REVIEW"
        lines.append(json.dumps(c, ensure_ascii=False) if c else ln)
    cases_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for c, ids in new_ids.items():
        print(c, "->", ids)
    print(f"{len(jobs)} case đã điền giải trình. Khởi động lại backend (hoặc chạy startup) để nạp giải trình và ticket.")


def main(driver: str, name: str, case_ids: list[str]) -> None:
    settings = get_settings()
    db = Path(make_url(settings.database_url).database)
    data_dir = Path(settings.data_dir)
    tag = driver.removeprefix("DEMO_")
    shutil.copy2(db, db.with_name(f"{db.name}.bak-before-clone-{datetime.now():%Y%m%d%H%M%S}"))
    con = sqlite3.connect(db)
    con.row_factory = None
    cur = con.execute("select max(substr(violation_from,1,10)) from cases")
    next_day = date.fromisoformat(cur.fetchone()[0]) + timedelta(days=1)
    fixtures: dict[str, list] = {"cases": [], "explanations": [], "trips": []}
    report, cl = [], Cloner(con, driver)
    try:
        for cid in case_ids:
            if con.execute("select 1 from cases where case_id=?", (f"{cid}_{tag}",)).fetchone() or any(c["case_id"] == f"{cid}_{tag}" for c in fixtures["cases"]):
                print(f"{cid}: đã nhân bản, bỏ qua")
                continue
            cur = con.execute("select * from cases where case_id=?", (cid,))
            row = cur.fetchone()
            if row is None:
                sys.exit(f"Không có case {cid}")
            case = dict(zip([d[0] for d in cur.description], row))
            report.append(cl.clone(case, next_day, fixtures) | {"source": cid})
            next_day += timedelta(days=1)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    for name_, rows in fixtures.items():
        if rows:
            append_jsonl(data_dir / f"{name_}.jsonl", rows)
    users = data_dir / "users.jsonl"
    existing = users.read_text(encoding="utf-8") if users.exists() else ""
    if f'"{driver}"' not in existing:
        append_jsonl(users, [{"user_ref": driver, "role": "DRIVER", "display_name": name}])
    for r in report:
        print(json.dumps(r, ensure_ascii=False))
    print(f"{len(report)} case đã nhân bản cho {driver}. Khởi động lại backend (hoặc chạy startup) để tạo tài khoản và nạp case.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--fill-appeal":
        fill_appeals(sys.argv[2])
    elif len(sys.argv) < 4:
        sys.exit(__doc__)
    else:
        main(sys.argv[1], sys.argv[2], sys.argv[3:])
