import json
from pathlib import Path

from backend.judge import rule_base
from backend.judge.rule_base import rules_text

RULES_DIR = Path(rule_base.__file__).parent / "rules"


def test_every_violation_type_has_a_complete_rule_file():
    catalog = json.loads((Path(rule_base.__file__).parent.parent / "violation_catalog.json").read_text(encoding="utf-8"))
    for name in ["COMMON", *catalog]:
        f = RULES_DIR / f"{name}.json"
        assert f.exists(), f"thiếu {f.name}"
        body = json.loads(f.read_text(encoding="utf-8"))
        assert set(body) == {"contradicted", "supported", "insufficient"}, f.name
        assert all(isinstance(t, str) and t for items in body.values() for t in items), f.name


def test_type_rules_are_added_to_common_with_codes():
    text = rules_text("OFFLINE_PASSENGER_PICKUP")
    assert "COMMON:C1" in text and "OFFLINE_PASSENGER_PICKUP:C1" in text
    assert "GPS_SPOOFING:C1" not in text  # quy tắc loại khác không lọt vào prompt


def test_unknown_or_unsafe_type_only_gets_common():
    common = rules_text(None)
    assert rules_text("KHONG_CO_LOAI_NAY") == common
    assert rules_text("../COMMON") == common
