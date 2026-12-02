"""missing_information gửi tài xế = chứng từ tài xế còn thiếu, lấy từ `evidence` của lý do trong catalog; chỉ khi INSUFFICIENT_EVIDENCE."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.api import _clean_missing, _facts_from_scan  # noqa: E402
from backend.judge.scan_registry import evidence_requests, resolve_reason, when_phrase  # noqa: E402
from schemas.judge import JudgeFact  # noqa: E402

CATALOG = json.loads((ROOT / "backend" / "violation_catalog.json").read_text(encoding="utf-8"))
ROUTE = CATALOG["ROUTE_DEVIATION"]
WHEN = when_phrase("2026-11-11 07:00:00.000000", "2026-11-11 10:20:00.000000")
CASE = {"violation_type": "ROUTE_DEVIATION", "violation_from": "2026-11-11 07:00:00.000000", "violation_to": "2026-11-11 10:20:00.000000",
        "explanation": {"reason_code": None, "text": "Đường bị ngập nên tôi phải đi vòng"}}


def _fact(table, status):
    return JudgeFact(source_table=table, data_status=status, text=f"[{status}] {table}")


def _missing(outcome, facts, judge_items=(), case=CASE, matched=None, llm_answered=False):
    sug = SimpleNamespace(facts=facts, missing_information=list(judge_items), matched_reason_id=matched)
    with patch("backend.api.violation_entry", side_effect=lambda v: CATALOG.get(v)):
        return _facts_from_scan({"assessment": outcome, "facts": []}, sug, [], case, llm_answered)["missing_information"]


class CatalogDataTest(unittest.TestCase):
    def test_every_reason_has_evidence_for_its_own_tables(self):
        for vtype, entry in CATALOG.items():
            for r in entry["reasons"]:
                self.assertTrue(r.get("evidence"), r["id"])
                self.assertLessEqual(set(r["evidence"]), set(r["tables"]), r["id"])


class EvidenceRequestsTest(unittest.TestCase):
    def test_when_phrase(self):
        self.assertEqual(WHEN, ", ngày 11/11 khoảng 07:00–10:20")
        self.assertEqual(when_phrase(None, None), "")

    def test_resolve_reason_prefers_code_then_judge_then_words(self):
        self.assertEqual(resolve_reason(ROUTE, "ROUTE_DEVIATION.2", "ROUTE_DEVIATION.5")["id"], "ROUTE_DEVIATION.2")
        self.assertEqual(resolve_reason(ROUTE, None, "ROUTE_DEVIATION.5")["id"], "ROUTE_DEVIATION.5")
        self.assertEqual(resolve_reason(ROUTE, "OTHER_TYPE.1", None, text="khách yêu cầu đi tuyến đường khác")["id"], "ROUTE_DEVIATION.2")
        self.assertIsNone(resolve_reason(ROUTE, None, None, text="tôi không biết"))
        atc = CATALOG["ACCEPT_THEN_CANCEL"]  # từ chung "nhận", "chuyến" không được kéo về lý do "nhận nhầm"
        text = "Vừa nhận chuyến thì đèn báo lỗi phanh ABS bật sáng, để đảm bảo an toàn tôi buộc phải hủy chuyến"
        self.assertEqual(resolve_reason(atc, None, None, text=text)["id"], "ACCEPT_THEN_CANCEL.4")

    def test_one_request_per_empty_table_of_the_reason(self):
        reason = resolve_reason(ROUTE, "ROUTE_DEVIATION.3")
        facts = [_fact("communication_log", "NO_EVENT"), _fact("trip_event", "FOUND"), _fact("driver_gps_ping", "NO_EVENT"),
                 _fact("communication_log", "NO_EVENT"), _fact("map_context", "NO_EVENT")]  # map_context không thuộc lý do .3
        out = evidence_requests(ROUTE, reason, facts, WHEN)
        self.assertEqual(out, [f"Bổ sung: {reason['evidence']['communication_log']}{WHEN}.", f"Bổ sung: {reason['evidence']['driver_gps_ping']}{WHEN}."])

    def test_table_found_elsewhere_is_not_requested(self):
        reason = resolve_reason(ROUTE, "ROUTE_DEVIATION.3")
        facts = [_fact("communication_log", "NO_EVENT"), _fact("communication_log", "FOUND"), _fact("trip_route", "NO_EVENT")]
        self.assertEqual(evidence_requests(ROUTE, reason, facts, WHEN), [f"Bổ sung: {reason['evidence']['trip_route']}{WHEN}."])

    def test_all_found_lists_the_reasons_own_documents(self):
        reason = resolve_reason(ROUTE, "ROUTE_DEVIATION.2")
        out = evidence_requests(ROUTE, reason, [_fact("communication_log", "FOUND")], WHEN)
        self.assertEqual(out, [f"Bổ sung: {d}{WHEN}." for d in reason["evidence"].values()])

    def test_all_found_and_unknown_reason_names_the_violation(self):
        out = evidence_requests(ROUTE, None, [_fact("map_context", "FOUND")], WHEN)
        self.assertEqual(out, [])  # không có chứng từ cụ thể → để trống, không hiện câu chung

    def test_unknown_reason_uses_all_reasons_capped(self):
        facts = [_fact(t, "NO_EVENT") for t in ("map_context", "communication_log", "trip_event", "support_case", "trip_route", "app_event_log")]
        out = evidence_requests(ROUTE, None, facts, WHEN)
        self.assertEqual(len(out), 3)
        self.assertEqual(len(set(out)), 3)


class FactsFromScanTest(unittest.TestCase):
    def test_insufficient_lists_exact_items_not_the_generic_sentence(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [_fact("map_context", "NO_EVENT")])  # lời giải trình khớp ROUTE_DEVIATION.1 theo từ
        self.assertEqual(out, [f"Bổ sung: {ROUTE['reasons'][0]['evidence']['map_context']}{WHEN}."])

    def test_llm_items_are_used_alone_catalog_is_only_fallback(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [_fact("map_context", "NO_EVENT")],
                       ["Bổ sung: ảnh biển cấm đường Điện Biên Phủ", "Không có bản ghi payment_transaction"])
        self.assertEqual(out, ["Bổ sung: ảnh biển cấm đường Điện Biên Phủ"])  # câu nói về bảng hệ thống bị bỏ, không nối catalog
        out = _missing("INSUFFICIENT_EVIDENCE", [_fact("map_context", "NO_EVENT")], ["Không có bản ghi payment_transaction"])
        self.assertEqual(out, [f"Bổ sung: {ROUTE['reasons'][0]['evidence']['map_context']}{WHEN}."])  # LLM không nêu được → catalog

    def test_llm_answered_with_nothing_missing_falls_back_to_catalog(self):
        # IE mà LLM để rỗng là trái prompt: dùng catalog, không để người thẩm định không biết tài xế thiếu gì
        self.assertEqual(_missing("INSUFFICIENT_EVIDENCE", [_fact("map_context", "NO_EVENT")], [], llm_answered=True),
                         [f"Bổ sung: {ROUTE['reasons'][0]['evidence']['map_context']}{WHEN}."])
        self.assertEqual(_missing("INSUFFICIENT_EVIDENCE", [_fact("map_context", "NO_EVENT")], ["Bổ sung: ảnh đường ngập"], llm_answered=True),
                         ["Bổ sung: ảnh đường ngập"])

    def test_judge_matched_reason_is_used(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [_fact("communication_log", "NO_EVENT")],
                       case={**CASE, "explanation": {"text": "abc"}}, matched="ROUTE_DEVIATION.2")
        self.assertEqual(out, [f"Bổ sung: {ROUTE['reasons'][1]['evidence']['communication_log']}{WHEN}."])

    def test_supported_and_contradicted_get_nothing(self):
        for outcome in ("SUPPORTED", "CONTRADICTED"):
            self.assertEqual(_missing(outcome, [_fact("map_context", "NO_EVENT")]), [])

    def test_case_outside_catalog_with_no_specific_item_is_empty(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [], case={"violation_type": None, "occurred_at": "2026-11-11 08:10:00.000000"})
        self.assertEqual(out, [])

    def test_old_generic_text_from_judge_is_dropped(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [], ["Bổ sung: chứng từ độc lập (không do tài xế tự tạo) cho «Hủy chuyến»"], llm_answered=True)
        self.assertEqual(out, [])


class CleanMissingTest(unittest.TestCase):
    def test_internal_codes_and_coordinates_are_stripped(self):
        cases = {
            "Bổ sung: biên nhận thợ cứu hộ lúc 08:10 (tại điểm đón 10.7769,106.7009, xe biển số 30A-DEMO.104)":
                "Bổ sung: biên nhận thợ cứu hộ lúc 08:10 (tại điểm đón, xe biển số 30A-DEMO.104)",
            "Bổ sung: lịch chia ca SHIFT_B ngày 09/12 có xác nhận của hợp tác xã": "Bổ sung: lịch chia ca ngày 09/12 có xác nhận của hợp tác xã",
            "Bổ sung: ảnh lịch sử đơn tại quán MER_DEMO_59 (CUST_09570619)": "Bổ sung: ảnh lịch sử đơn tại quán",
            "Bổ sung: ảnh đơn PICKED_UP 08:15 và DELIVERED 08:50": "Bổ sung: ảnh đơn 08:15 và 08:50",
        }
        for raw, want in cases.items():
            self.assertEqual(_clean_missing(raw), want)

    def test_llm_items_are_cleaned_capped_and_non_items_dropped(self):
        out = _missing("INSUFFICIENT_EVIDENCE", [], ["Bổ sung: ảnh A của DEMO_D104", "Bổ sung: B", "Bổ sung: C", "Bổ sung: D", "Lỗi VLM judge: x"],
                       llm_answered=True)
        self.assertEqual(out, ["Bổ sung: ảnh A của", "Bổ sung: B", "Bổ sung: C"])


class SplitVoteTest(unittest.TestCase):
    def test_split_vote_downgraded_to_ie_keeps_a_missing_list(self):
        from backend.judge.adapter import JudgeAdapter
        from schemas.judge import JudgeOutcome, JudgeSuggestion

        def s(outcome, missing):
            return ("t", JudgeSuggestion(case_id="C", case_version=1, suggested_outcome=outcome, draft_reasoning="x",
                                         missing_information=missing, matched_reason_id="ROUTE_DEVIATION.1" if missing else None))
        _, out = JudgeAdapter._majority_vote([s(JudgeOutcome.SUPPORTED, []), s(JudgeOutcome.CONTRADICTED, []),
                                              s(JudgeOutcome.INSUFFICIENT_EVIDENCE, ["Bổ sung: ảnh đường ngập lúc 08:20"])])
        self.assertEqual(out.suggested_outcome, JudgeOutcome.INSUFFICIENT_EVIDENCE)
        self.assertEqual(out.missing_information, ["Bổ sung: ảnh đường ngập lúc 08:20"])
        self.assertEqual(out.matched_reason_id, "ROUTE_DEVIATION.1")


if __name__ == "__main__":
    unittest.main()
