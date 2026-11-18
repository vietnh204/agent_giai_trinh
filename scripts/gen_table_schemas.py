"""Sinh schema Pydantic + JSON Schema cho MỌI bảng trong DB (bảng cũ lẫn bảng quét) từ cấu trúc thật của SQLite.

Ra: schemas/tables.py (một model <Tên>Row mỗi bảng) và schemas/tables/<bảng>.schema.json.
Sau khi sinh, nạp mọi dòng hiện có vào model; sai kiểu thì dừng (assert).
Dùng: python scripts/gen_table_schemas.py [đường_dẫn.db]  (mặc định: DATABASE_URL trong .env)
Đừng sửa tay hai nơi đầu ra: đổi bảng thì sửa models.py/DDL rồi chạy lại.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url

from backend.config import get_settings

PY_TYPES = {"INTEGER": "int", "REAL": "float", "FLOAT": "float", "DATETIME": "datetime"}  # còn lại -> str
# shortcut: kiểu suy ra từ tên kiểu SQLite; cột *_json vẫn là str (JSON dạng text trong DB), parse ở tầng dùng.


def py_type(decl: str) -> str:
    return PY_TYPES.get(re.split(r"[(\s]", decl.upper())[0], "str")


def literals(ddl: str) -> dict[str, list[str]]:
    """CHECK (col IN ('A','B')) -> {col: ['A','B']}"""
    return {m[1]: re.findall(r"'([^']*)'", m[2]) for m in re.finditer(r"CHECK\s*\(\s*\"?(\w+)\"?\s+IN\s*\(([^)]*)\)\s*\)", ddl)}


def comments(ddl: str) -> dict[str, str]:
    """`-- ghi chú` cuối dòng -> gán cho cột đầu tiên của dòng đó."""
    out = {}
    for line in ddl.splitlines():
        m = re.match(r"\s*\"?(\w+)\"?\s+[A-Z]+.*?--\s*(.+)$", line)
        if m:
            out.setdefault(m[1], m[2].strip())
    return out


def camel(table: str) -> str:
    return "".join(p.capitalize() for p in table.split("_")) + "Row"


def main(db: str) -> None:
    con = sqlite3.connect(db)
    tables = [r for r in con.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    src = ['"""Schema Pydantic cho mọi bảng DB. SINH TỰ ĐỘNG bởi scripts/gen_table_schemas.py, đừng sửa tay."""',
           "from __future__ import annotations", "", "from datetime import datetime", "from typing import Literal", "",
           "from pydantic import BaseModel, ConfigDict, Field", "", ""]
    names = []
    for table, ddl in tables:
        lits, notes = literals(ddl), comments(ddl)
        src += [f"class {camel(table)}(BaseModel):", f'    """Dòng của bảng `{table}`."""', "",
                '    model_config = ConfigDict(extra="forbid")', ""]
        for _cid, col, decl, notnull, default, pk in con.execute(f"PRAGMA table_info({table})"):
            t = f"Literal[{', '.join(repr(v) for v in lits[col])}]" if col in lits else py_type(decl)
            optional = not notnull or pk or default is not None  # có default ở DB hoặc tự tăng thì có thể vắng khi tạo mới
            args = ["None" if optional else "..."]
            if col in notes:
                args.append(f"description={notes[col]!r}")
            src.append(f"    {col}: {t + ' | None' if optional else t} = Field({', '.join(args)})")
        src += ["", ""]
        names.append(camel(table))
    src += ["__all__ = [", *(f'    "{n}",' for n in names), "]", ""]
    (ROOT / "schemas" / "tables.py").write_text("\n".join(src), encoding="utf-8")

    # nạp lại module vừa sinh để xuất JSON Schema và kiểm tra dữ liệu thật
    import importlib

    import schemas.tables as mod
    importlib.reload(mod)
    out = ROOT / "schemas" / "tables"
    out.mkdir(exist_ok=True)
    con.row_factory = sqlite3.Row
    for table, _ in tables:
        model = getattr(mod, camel(table))
        (out / f"{table}.schema.json").write_text(
            json.dumps(model.model_json_schema(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rows = con.execute(f"SELECT * FROM {table}").fetchall()
        for r in rows:
            model.model_validate(dict(r))
        print(f"{table:24s} {len(model.model_fields):3d} cột, {len(rows):4d} dòng hợp lệ")
    print(f"-> {len(tables)} bảng: schemas/tables.py + schemas/tables/*.schema.json")


main(sys.argv[1] if len(sys.argv) > 1 else make_url(get_settings().database_url).database)
