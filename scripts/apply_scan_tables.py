"""Tạo các bảng quét (scripts/scan_tables.sql) vào SQLite DB. Không đụng bảng cũ.

Dùng: python scripts/apply_scan_tables.py [data/test.db]
"""
import sqlite3
import sys
from pathlib import Path

db = sys.argv[1] if len(sys.argv) > 1 else "data/test.db"
sql = (Path(__file__).parent / "scan_tables.sql").read_text(encoding="utf-8")
con = sqlite3.connect(db)
before = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
con.executescript(sql)
after = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
assert before <= after, "bảng cũ bị mất"
print(f"{db}: +{len(after - before)} new tables -> {sorted(after - before)}")  # ASCII: console cp1252 trên Windows
