"""Rule base của judge: quy tắc đối chiếu nằm trong backend/judge/rules/*.json (COMMON + một file cho mỗi loại vi phạm)."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

_DIR = Path(__file__).parent / "rules"
_SECTIONS = (
    ("contradicted", "C", "CONTRADICTED"),
    ("supported", "S", "SUPPORTED"),
    ("insufficient", "I", "INSUFFICIENT_EVIDENCE"),
)


@lru_cache(maxsize=None)
def _load(name: str) -> dict[str, list[str]]:
    path = _DIR / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def rules_text(violation_type: str | None) -> str:
    """Quy tắc áp dụng cho một loại vi phạm: COMMON + riêng loại đó; loại lạ hoặc không có chỉ nhận COMMON.

    Mỗi quy tắc có mã (vd ``OFFLINE_MOVEMENT:C1``) để judge trích dẫn trong ``draft_reasoning``.
    """
    names = ["COMMON"]
    if violation_type and violation_type != "COMMON" and re.fullmatch(r"[A-Z_]+", violation_type):
        names.append(violation_type)
    blocks = []
    for key, tag, label in _SECTIONS:
        lines = [f"- {n}:{tag}{i}: {text}" for n in names for i, text in enumerate(_load(n).get(key, []), 1)]
        if lines:
            blocks.append(f"[{label}]\n" + "\n".join(lines))
    return "\n".join(blocks)
