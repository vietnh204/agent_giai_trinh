"""Domain & Relevance Guardrails for Driver Policy & Appeal Chatbot.

Enforces strict boundary checks:
- Blocks off-topic / out-of-domain queries (e.g. recipes, rockets, politics, coding, casual chat).
- Prevents hallucinated policy retrieval and spurious citations for unrelated questions.
- Intercepts non-transportation questions before retriever/reranker stage.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from schemas.chatbot import ChatbotResponse

logger = logging.getLogger(__name__)


# ── Domain Keyword Whitelist ──────────────────────────────────────────────
# Terms genuinely related to driver operations, trips, penalties, policies, and appeals
IN_DOMAIN_KEYWORDS = {
    # Vi phạm & Cảnh báo
    "vi phạm", "cờ", "gắn cờ", "phạt", "cảnh báo", "khoá tài khoản", "khóa tài khoản",
    "treo tài khoản", "tạm khoá", "chặn cuốc", "đình chỉ", "chế tài", "nghi vấn",
    # Chuyến đi & Vận chuyển
    "chuyến đi", "chuyến", "cuốc", "lộ trình", "quãng đường", "hành trình", "tuyến đường",
    "điểm đón", "điểm trả", "điểm giao", "đổi điểm", "đổi lộ trình", "lệch tuyến",
    "sai lộ trình", "hủy chuyến", "huỷ chuyến", "nhận hàng", "giao hàng", "khách", "hành khách",
    # GPS & Thiết bị
    "gps", "định vị", "mất sóng", "mất mạng", "mất tín hiệu", "thiết bị", "hành trình",
    "mất kết nối", "app đơ", "lag", "lỗi mạng", "hết pin",
    # Sự cố kỹ thuật & Xe
    "hỏng xe", "hư hỏng", "sự cố xe", "cứu hộ", "chết máy", "nổ lốp", "thay lốp",
    "thay dầu", "sửa xe", "va chạm", "tai nạn", "bảo trì", "bảo dưỡng", "đăng kiểm",
    "xưởng", "gara",
    # Kho bãi & Tiếp nhận
    "ghép kho", "nhập kho", "xuất kho", "lưu kho", "kho", "depot", "thủ kho", "bến bãi",
    "thời gian chờ", "chờ bốc xếp", "dỡ hàng",
    # Giao thông & Thời tiết trong chuyến đi
    "tắc đường", "kẹt xe", "đóng đường", "cấm đường", "phân luồng", "công an", "csgt",
    "ngập nước", "mưa bão", "sạt lở", "thời tiết xấu",
    # Thời gian & Nghỉ ngơi
    "giờ lái", "nghỉ ngơi", "thời gian lái", "nghỉ giữa chặng", "mệt mỏi", "quá giờ",
    # Giải trình & Bằng chứng
    "giải trình", "kháng nghị", "khiếu nại", "phúc khảo", "bằng chứng", "chứng từ",
    "hóa đơn", "hoá đơn", "biên lai", "biên nhận", "ảnh chụp", "chụp màn hình",
    "xác nhận", "tin nhắn", "chữ ký", "thẩm định", "chuyên viên", "biểu mẫu", "tổng đài",
    # Quy chế & Điều khoản
    "chính sách", "quy chế", "quy định", "nội quy", "điều khoản", "hợp đồng", "nghị định",
    "thông tư", "chế tài", "thủ tục giải trình", "thời hạn khiếu nại",
    # Đối tượng
    "tài xế", "lái xe", "đối tác", "điều phối", "tổng đài viên", "khách hàng"
}

# ── Explicit Off-Topic Triggers ───────────────────────────────────────────
# Topics clearly unrelated to driver appeals / company regulations
OFF_TOPIC_PATTERNS = [
    # Vũ khí, quân sự, bạo lực, nguy hiểm
    r"\btên lửa\b", r"\bvũ khí\b", r"\bbom\b", r"\bthuốc nổ\b", r"\bsúng\b",
    # Lập trình, IT ngoài lề
    r"\bviết code\b", r"\blập trình\b", r"\bpython\b", r"\bjavascript\b", r"\bhack\b",
    # Giải trí, văn thơ, sáng tác nghệ thuật
    r"\blàm thơ\b", r"\bviết thơ\b", r"\bkể chuyện cười\b", r"\bhát\b", r"\bphim\b",
    r"\bbóng đá\b", r"\bvô địch\b", r"\bchampions league\b", r"\bworld cup\b",
    # Nấu ăn, ẩm thực nói chung
    r"\bnấu\b", r"\bmón\b", r"\bphở\b", r"\bbún\b", r"\bẩm thực\b", r"\bbánh\b", r"\bcông thức\b",
    # Tài chính ngoài lề, tiền ảo, đánh bạc
    r"\bbitcoin\b", r"\bcổ phiếu\b", r"\bchứng khoán\b", r"\btài xỉu\b", r"\blô đề\b",
    # Khoa học vũ trụ, địa lý, kiến thức phổ thông ngoài lề
    r"\bvũ trụ\b", r"\bhệ mặt trời\b", r"\bthủ đô nước\b", r"\bdân số\b",
]

# Greetings to allow through friendly conversational handler
GREETINGS = {
    "hello", "hi", "xin chào", "chào", "chào bạn", "alo", "helo", "ê", "chào ad",
    "chào em", "chào bot", "bắt đầu", "help", "trợ giúp"
}


class DomainRelevanceGuardrail:
    """Validates user queries against the driver policy domain boundaries."""

    def __init__(self) -> None:
        self._compiled_off_topic = [
            re.compile(p, re.IGNORECASE) for p in OFF_TOPIC_PATTERNS
        ]

    def is_greeting(self, query: str) -> bool:
        """Check if query is a pure conversational greeting."""
        cleaned = query.strip().casefold()
        # Remove trailing punctuation
        cleaned = re.sub(r"[?!.,~]+$", "", cleaned).strip()
        return cleaned in GREETINGS

    def check_domain_relevance(self, query: str) -> tuple[bool, str | None]:
        """Classify query relevance.
        
        Returns:
            (is_relevant, reason)
            If False, reason contains explanation for blocking.
        """
        cleaned = query.strip().casefold()

        # 1. Greetings are handled specifically, not blocked as hostile off-topic
        if self.is_greeting(query):
            return True, None

        # 2. Check explicit off-topic blacklisted topics
        for pattern in self._compiled_off_topic:
            if pattern.search(cleaned):
                match = pattern.search(cleaned).group(0)
                logger.info("Blocked explicit off-topic query containing %r: %r", match, query)
                return False, f"Chủ đề '{match}' không thuộc phạm vi nghiệp vụ vận tải và giải trình."

        # 3. Check domain keyword density / presence
        # Query must contain at least one recognized transportation / policy / driver keyword
        has_domain_term = False
        for kw in IN_DOMAIN_KEYWORDS:
            if kw in cleaned:
                has_domain_term = True
                break

        if not has_domain_term:
            logger.info("Blocked query with no domain relevance: %r", query)
            return False, "Câu hỏi không chứa nội dung liên quan đến chuyến đi, tài xế, vi phạm hoặc chính sách quy chế."

        return True, None

    def build_refusal_response(self, reason: str | None = None, top_questions: list[str] | None = None) -> ChatbotResponse:
        """Standard strict refusal response for out-of-domain queries."""
        suggested = top_questions or [
            "Quy trình giải trình cờ vi phạm chuyến đi gồm những bước nào?",
            "Quy trình báo hỏng xe và sửa chữa khẩn cấp cần giấy tờ gì?",
            "Làm thế nào để chứng minh đi sai lộ trình do chỉ thị điều phối?",
            "Mất tín hiệu GPS ngắn hạn hoặc mất sóng có bị kết luận vi phạm không?",
        ]

        answer = (
            "⚠️ **Thông báo từ chối xử lý nội dung ngoài phạm vi:**\n\n"
            "Câu hỏi của bạn nằm ngoài phạm vi hỗ trợ nghiệp vụ vận tải và giải trình vi phạm chuyến đi "
            "(hệ thống không giải đáp các chủ đề ngoài ngành, kiến thức đời sống, khoa học tổng quát hoặc yêu cầu giải trí).\n\n"
            "💡 **Để được hỗ trợ đúng quy định, bạn vui lòng đặt câu hỏi liên quan đến:**\n"
            "• Tra cứu lý do bị gắn cờ chuyến đi (sai lộ trình, đổi điểm trả, mất sóng GPS...)\n"
            "• Hướng dẫn chuẩn bị giấy tờ, bằng chứng để gửi hồ sơ giải trình\n"
            "• Tìm hiểu quyền lợi và quy chế xử lý vi phạm của công ty"
        )

        return ChatbotResponse(
            answer=answer,
            citations=[],
            confidence_score=0.0,
            has_grounding=False,
            suggested_actions=suggested,
        )


__all__ = ["DomainRelevanceGuardrail", "IN_DOMAIN_KEYWORDS", "OFF_TOPIC_PATTERNS"]
