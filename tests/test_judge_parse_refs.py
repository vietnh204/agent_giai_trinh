"""VLM trả source_refs dạng chuỗi không được làm hỏng cả phản hồi judge."""
from backend.judge.adapter import JudgeAdapter
from schemas.judge import JudgeOutcome, JudgeRequest


def test_string_source_refs_are_coerced_to_list():
    req = JudgeRequest(case_id="C1", case_version=1, explanation_text="x")
    text = (
        '{"suggested_outcome":"CONTRADICTED","draft_reasoning":"a",'
        '"facts":[{"text":"f","source_refs":"điểm trả:planned=21"}],'
        '"unverified_claims":[{"text":"c","source_refs":"explanation:C1:v1"}]}'
    )
    s = JudgeAdapter.__new__(JudgeAdapter)._parse_vlm_response(text, req)
    assert s.suggested_outcome == JudgeOutcome.CONTRADICTED  # không rơi vào fallback INSUFFICIENT_EVIDENCE
    assert s.facts[0].source_refs == ["điểm trả:planned=21"]
    assert s.unverified_claims[0].source_refs == ["explanation:C1:v1"]
