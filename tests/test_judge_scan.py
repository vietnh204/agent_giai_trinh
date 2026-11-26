"""Judge: quét bảng theo violation_catalog, đọc JSON của model, bỏ phiếu khi chưa có giải trình."""
from backend.judge.adapter import JudgeAdapter
from backend.judge.scan_registry import rule_for_violation
from schemas.judge import JudgeOutcome, JudgeRequest, JudgeSuggestion


def test_rule_for_violation_scans_only_real_tables():
    tables = [t.table for t in rule_for_violation("OFFER_TIMEOUT").targets]
    # catalog lẫn tên cột (sent, displayed...) và policy_config: không được thành bảng quét
    assert {"trip_offer", "device_info", "app_event_log"} <= set(tables)
    assert not {"sent", "delivered", "displayed", "policy_config"} & set(tables)
    assert len(tables) == len(set(tables))


def test_rule_for_violation_unknown_type():
    assert rule_for_violation(None) is None
    assert rule_for_violation("NOT_A_TYPE") is None


def test_parse_fenced_json_keeps_outcome():
    req = JudgeRequest(case_id="C1", case_version=1, explanation_text="x")
    text = 'Kết quả:\n```json\n{\n  "draft_reasoning": "a",\n  "suggested_outcome": "CONTRADICTED"\n}\n```'
    s = JudgeAdapter.__new__(JudgeAdapter)._parse_vlm_response(text, req)
    assert s.suggested_outcome == JudgeOutcome.CONTRADICTED
    assert s.human_approval_required is True


def test_parse_salvages_verdict_from_broken_tail():
    req = JudgeRequest(case_id="C1", case_version=1, explanation_text="x")
    # dạng lỗi thật của model: list missing_information đóng bằng "}" thay vì "]"
    text = ('{"draft_reasoning":"B1: \\"mạng yếu\\" bị bác bỏ","suggested_outcome":"CONTRADICTED",'
            '"missing_information":["a"},{"policy_refs":[]}')
    s = JudgeAdapter.__new__(JudgeAdapter)._parse_vlm_response(text, req)
    assert s.suggested_outcome == JudgeOutcome.CONTRADICTED
    assert s.draft_reasoning == 'B1: "mạng yếu" bị bác bỏ'


def _sample(outcome: JudgeOutcome) -> tuple[str, JudgeSuggestion]:
    return outcome.value, JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=outcome, draft_reasoning=outcome.value)


def test_majority_vote_keeps_matching_reasoning():
    S, C, I = JudgeOutcome.SUPPORTED, JudgeOutcome.CONTRADICTED, JudgeOutcome.INSUFFICIENT_EVIDENCE
    text, s = JudgeAdapter._majority_vote([_sample(C), _sample(I), _sample(C)])
    assert (text, s.suggested_outcome, s.draft_reasoning) == ("CONTRADICTED", C, "CONTRADICTED")
    # không có đa số → thận trọng
    assert JudgeAdapter._majority_vote([_sample(S), _sample(C), _sample(I)])[1].suggested_outcome == I
    split = JudgeAdapter._majority_vote([_sample(S), _sample(C)])[1]
    assert split.suggested_outcome == I and split.draft_reasoning.startswith("Các lần đánh giá không thống nhất")


def test_missing_explanation_abstains():
    req = JudgeRequest(case_id="C1", case_version=1, explanation_text="")
    req._flag_reason = ""
    outcome, _, _ = JudgeAdapter.__new__(JudgeAdapter)._deterministic_outcome(req)
    assert outcome == JudgeOutcome.INSUFFICIENT_EVIDENCE
