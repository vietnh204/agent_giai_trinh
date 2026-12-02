"""Gỡ ping GPS sao chép từ case mẫu ra khỏi case test không có câu chuyện về lộ trình (vd IDLE_ONLINE: xe đứng yên mà GPS vẫn chạy).

API tạo case test từng sao chép quỹ đạo của chuyến mẫu (accuracy_m=12, speed NULL) cho MỌI case; quỹ đạo này lẫn với ping kịch bản
(speed 0, đứng yên...) của cùng tài xế/ngày. Quy tắc, chỉ với case TEST_C* có violation_type:
  - loại vi phạm không thuộc ROUTE_VIOLATIONS          -> xóa mọi ping sao chép;
  - loại thuộc ROUTE_VIOLATIONS                         -> xóa ping sao chép sai ngày, và toàn bộ nếu kịch bản đã có ping riêng của tài xế
                                                          trong cửa sổ vi phạm (khi đó kịch bản mới là câu chuyện đúng).
Đồng thời: xóa dòng tương ứng trong gps.csv (load_data nạp lại từ đó mỗi lần khởi động), đặt lại gps_availability theo việc còn ping hay không,
và xóa kết quả thẩm định đã lưu của các case bị đổi (nó dựa trên GPS sai; lần mở sau sẽ quét lại). Sao lưu DB + CSV trước khi ghi.

Dùng: python scripts/fix_template_gps.py [--dry-run]   (DB lấy từ DATABASE_URL, CSV từ DATA_DIR trong .env). Chạy lại là no-op.
"""
import csv
import shutil
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.route_violations import ROUTE_VIOLATIONS  # noqa: E402

TPL = "(p.accuracy_m=12.0 and p.speed is null)"  # ping do chuyến mẫu sinh ra (kịch bản luôn ghi speed)


def fix(con: sqlite3.Connection) -> tuple[list[tuple[str, str]], int]:
    """Xóa ping sao chép khỏi DB (chưa commit). Trả về ([(case_id, trip_id) bị đổi], số ping đã xóa)."""
    route = ",".join(f"'{t}'" for t in sorted(ROUTE_VIOLATIONS))
    own = (f"exists (select 1 from driver_gps_ping s where s.driver_ref=c.driver_ref and not "
           f"(s.accuracy_m=12.0 and s.speed is null) and s.created_at>=c.violation_from and s.created_at<=c.violation_to)")
    doomed = (f"c.case_id like 'TEST_C%' and c.violation_type is not null and {TPL} and ("
              f"c.violation_type not in ({route}) or substr(p.created_at,1,10)!=substr(c.violation_from,1,10) or {own})")
    base = "from driver_gps_ping p join cases c on c.trip_id=p.trip_id where " + doomed
    changed = con.execute(f"select distinct c.case_id, c.trip_id {base}").fetchall()
    n = con.execute(f"delete from driver_gps_ping where id in (select p.id {base})").rowcount
    for case_id, trip in changed:
        con.execute("delete from analysis_results where case_id=?", (case_id,))
    con.execute(
        "update cases set gps_availability=case when exists (select 1 from driver_gps_ping s where s.trip_id=cases.trip_id "
        "or (s.driver_ref=cases.driver_ref and s.created_at>=cases.violation_from and s.created_at<=cases.violation_to)) "
        "then 'AVAILABLE' else 'MISSING' end where case_id like 'TEST_C%' and violation_type is not null "
        f"and case_id in ({','.join('?' * len(changed)) or 'NULL'})", [c for c, _ in changed])
    return changed, n


def fix_csv(path: Path, trips: set[str]) -> int:
    """Bỏ khỏi gps.csv các dòng của chuyến đã bị gỡ ping gốc (kể cả khi chỉ gỡ một phần: DB đã có ping của chuyến thì loader không nạp lại)."""
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fields, rows = reader.fieldnames, list(reader)
    kept = [r for r in rows if r["trip_id"] not in trips]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(kept)
    return len(rows) - len(kept)


def main(dry_run: bool) -> None:
    settings = get_settings()
    db = Path(make_url(settings.database_url).database)
    csv_path = Path(settings.data_dir) / "gps.csv"
    con = sqlite3.connect(db)
    if dry_run:
        changed, n = fix(con)
        con.rollback()
        print(f"[dry-run] {len(changed)} case bị đổi, {n} ping sẽ xóa. Chưa ghi gì.")
        return
    shutil.copy2(db, db.with_name(db.name + ".bak-before-gpsfix"))
    shutil.copy2(csv_path, csv_path.with_name(csv_path.name + ".bak-before-gpsfix"))
    with con:
        changed, n = fix(con)
    rows = fix_csv(csv_path, {t for _, t in changed})
    print(f"{len(changed)} case bị đổi; xóa {n} ping trong DB, {rows} dòng trong {csv_path.name}; đã sao lưu *.bak-before-gpsfix")


if __name__ == "__main__":
    main("--dry-run" in sys.argv)
