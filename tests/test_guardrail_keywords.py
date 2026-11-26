"""Câu hợp lệ về nghỉ ngơi, ảnh/video, trạm trung chuyển, geofence, xe hỏng phải qua nhánh từ khóa (không phụ thuộc vector)."""
from __future__ import annotations

import pytest

from backend.chatbot_rag.guardrail import DomainRelevanceGuardrail

LEGIT = [
    "Xe bị hỏng giữa đường thì cần làm gì đầu tiên?",
    "Xe công ty có được dùng đi việc cá nhân không?",
    "Nghỉ 15 phút có được tính là hoàn thành lượt nghỉ 4 tiếng không?",
    "Mỗi ảnh đính kèm cần có thông tin gì trên ảnh?",
    "Gửi video thay vì ảnh chụp có được hệ thống hỗ trợ không?",
    "Ghé trạm trung chuyển hàng chưa có trong app thì báo ai?",
    "Thoát geo-rào nhiều lần liên tục ở cùng một khu vực bị đánh giá thế nào?",
    "Ảnh chụp biên bản giao hàng cần rõ chữ ký người nhận không?",
]


@pytest.mark.parametrize("question", LEGIT)
def test_legit_question_passes_by_keyword(question):
    g = DomainRelevanceGuardrail()  # không có embed_fn: chỉ kiểm tra nhánh từ khóa
    assert g._check_keyword_relevance(question)
    assert g.check_domain_relevance(question) == (True, None)


def test_off_topic_still_blocked_without_keyword():
    g = DomainRelevanceGuardrail()
    ok, _ = g.check_domain_relevance("Hôm nay thời tiết thế nào, nên mặc áo gì?")
    assert ok is False
