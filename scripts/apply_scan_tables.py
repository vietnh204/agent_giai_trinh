"""Tạo các bảng quét (scripts/scan_tables.sql) vào SQLite DB. Không đụng bảng cũ.

Dùng: python scripts/apply_scan_tables.py [đường_dẫn.db]  (mặc định: DATABASE_URL trong .env)
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy.engine import make_url

from backend.config import get_settings

db = sys.argv[1] if len(sys.argv) > 1 else make_url(get_settings().database_url).database
sql = (Path(__file__).parent / "scan_tables.sql").read_text(encoding="utf-8")
con = sqlite3.connect(db)
before = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
con.executescript(sql)
after = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
assert before <= after, "bảng cũ bị mất"
print(f"{db}: +{len(after - before)} new tables -> {sorted(after - before)}")  # ASCII: console cp1252 trên Windows
