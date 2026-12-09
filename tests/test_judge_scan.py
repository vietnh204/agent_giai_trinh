"""Judge: quét bảng theo violation_catalog, đọc JSON của model, bỏ phiếu khi chưa có giải trình."""
from backend.judge import should_use_judge_suggestion
from backend.judge.adapter import JudgeAdapter
from backend.judge.scan_registry import rule_for_violation
from schemas.judge import JudgeOutcome, JudgeRequest, JudgeResponse, JudgeSuggestion


def test_rule_for_violation_scans_only_real_tables():
    # SELECTIVE_CANCEL có policy_config (không phải bảng quét)
    sel_tables = [t.table for t in rule_for_violation("SELECTIVE_CANCEL").targets]
    assert {"trip_offer", "trip_event", "driver_gps_ping"} <= set(sel_tables)
    assert "policy_config" not in sel_tables
    assert len(sel_tables) == len(set(sel_tables))

    # GPS_SPOOFING có lẫn tên cột (created_at, received_at): không được thành bảng quét
    spoof_tables = [t.table for t in rule_for_violation("GPS_SPOOFING").targets]
    assert {"driver_gps_ping", "device_info", "app_event_log"} <= set(spoof_tables)
    assert not {"created_at", "received_at"} & set(spoof_tables)
    assert len(spoof_tables) == len(set(spoof_tables))

    # OFFLINE_PASSENGER_PICKUP (case mới) quét được các bảng cảm biến/telemetry mới
    offline_tables = [t.table for t in rule_for_violation("OFFLINE_PASSENGER_PICKUP").targets]
    assert {"vehicle_door_sensor", "cabin_occupancy_sensor", "vehicle_telemetry", "driver_status_log"} <= set(offline_tables)
    assert len(offline_tables) == len(set(offline_tables))

    # UNAUTHORIZED_TRIP_POOLING luôn quét cảm biến cửa xe và cảm biến khoang khách ở mọi lý do
    for rid in (None, "UNAUTHORIZED_TRIP_POOLING.1", "UNAUTHORIZED_TRIP_POOLING.2", "UNAUTHORIZED_TRIP_POOLING.3"):
        pool_tables = [t.table for t in rule_for_violation("UNAUTHORIZED_TRIP_POOLING", rid).targets]
        assert {"vehicle_door_sensor", "cabin_occupancy_sensor"} <= set(pool_tables)
        assert len(pool_tables) == len(set(pool_tables))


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


def test_should_use_judge_suggestion_prefers_judge_over_baseline():
    I = JudgeOutcome.INSUFFICIENT_EVIDENCE
    # Hợp lệ kể cả khi cùng nhãn INSUFFICIENT_EVIDENCE với baseline
    det_abstain = JudgeResponse(suggestion=JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=I, confidence=0.95, draft_reasoning="det"))
    assert should_use_judge_suggestion(det_abstain) is True

    # VLM trả lời hợp lệ nhưng không ghi confidence
    vlm_no_conf = JudgeResponse(suggestion=JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=I, confidence=None, draft_reasoning="vlm"), raw_vlm_response="{}")
    assert should_use_judge_suggestion(vlm_no_conf) is True

    # Lỗi parse, thiếu API key / VLM fail, hoặc confidence thấp → fallback về baseline
    parse_err = JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=I, confidence=None, draft_reasoning="err")
    parse_err._parse_failed = True
    assert should_use_judge_suggestion(JudgeResponse(suggestion=parse_err, raw_vlm_response="bad")) is False
    no_client = JudgeResponse(suggestion=JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=I, confidence=None, draft_reasoning="no key"), raw_vlm_response=None)
    assert should_use_judge_suggestion(no_client) is False
    low_conf = JudgeResponse(suggestion=JudgeSuggestion(case_id="C1", case_version=1, suggested_outcome=JudgeOutcome.CONTRADICTED, confidence=0.3, draft_reasoning="low"), raw_vlm_response="{}")
    assert should_use_judge_suggestion(low_conf) is False
