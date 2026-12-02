"""Chiều của điều khoản (stance) thay cho đoán từ khóa: GPS_01 "không tự cho thấy vi phạm" phải là ủng hộ, không phải mâu thuẫn."""
import json
from pathlib import Path

from backend.baseline import _retrieved_clauses_support_case

ROOT = Path(__file__).resolve().parents[1]


def _c(ref, stance):
    return {"text": "", "source_ref": ref, "stance": stance}


def test_favoring_clause_supports_and_does_not_contradict():
    # Đây là lỗi cũ: GPS_01 có chữ "vi phạm" nên bị đếm là mâu thuẫn
    sup, con, refs = _retrieved_clauses_support_case([_c("GPS_01", "FAVORS_DRIVER"), _c("CANCEL_03", "FAVORS_DRIVER")], {})
    assert (sup, con) == (True, False)
    assert refs == ["GPS_01", "CANCEL_03"]


def test_against_clause_contradicts_and_neutral_is_ignored():
    sup, con, refs = _retrieved_clauses_support_case([_c("ROUTE_02", "AGAINST_DRIVER"), _c("R1", "NEUTRAL")], {})
    assert (sup, con) == (False, True)
    assert refs == ["ROUTE_02"]
    assert _retrieved_clauses_support_case([{"text": "hợp lệ", "source_ref": "X"}], {}) == (False, False, [])  # không có chiều thì bỏ qua


def test_every_clause_in_metadata_has_a_stance():
    rows = [json.loads(l) for l in (ROOT / "data" / "test" / "policies" / "metadata.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(rows) == 75 and all(r.get("stance") in {"FAVORS_DRIVER", "AGAINST_DRIVER", "NEUTRAL"} for r in rows)


def test_mixed_policies_do_not_decide_contradiction_alone():
    # Có cả điều khoản ủng hộ lẫn bất lợi: RAG không được tự kết luận CONTRADICTED
    from backend.baseline import assess_case
    case = {"case_id": "T", "case_version": 1, "violation_type": "GPS_OFF", "flag_reason": "", "explanation": {"text": "x", "explanation_id": "E", "version": 1},
            "events": [], "trip": {}, "gps_points": [], "evidence": [], "policies": []}
    clauses = [{"clause_id": "GPS_01", "policy_id": "P", "version": "1", "text": "", "source_ref": "a", "stance": "FAVORS_DRIVER"},
               {"clause_id": "GPS_02", "policy_id": "P", "version": "1", "text": "", "source_ref": "b", "stance": "AGAINST_DRIVER"}]
    out = assess_case(ROOT, "T", case=case, ocr_results=[], retrieved_clauses=clauses, policies=[])
    assert out["assessment"] != "CONTRADICTED"
