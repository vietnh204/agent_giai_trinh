"""Domain & Relevance Guardrails for Driver Policy & Appeal Chatbot.

Enforces strict boundary checks:
- Bypasses friendly greetings cleanly without calling retrieval pipelines.
- Identifies in-domain queries via Semantic Similarity (preferred) or Domain Lemmas (fallback).
- Blocks off-topic queries before retriever/reranker stage without relying on exhaustive blacklists.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable

from schemas.chatbot import ChatbotResponse

logger = logging.getLogger(__name__)

# ── Conversational Greetings ─────────────────────────────────────────────
GREETINGS: set[str] = {
    "hello", "hi", "xin chào", "chào", "chào bạn", "alo", "helo", "ê",
    "chào ad", "chào em", "chào bot", "bắt đầu", "help", "trợ giúp",
    "cho tôi hỏi", "cho hỏi", "ad ơi", "bot ơi", "admin ơi",
}

CONVERSATIONAL_PARTICLES: set[str] = {
    "ơi", "ạ", "à", "nha", "nhé", "nghen", "ha", "với", "nhỉ", "đấy", "nè", "nào"
}
CONVERSATIONAL_ADDRESSES: set[str] = {
    "bạn", "ad", "admin", "em", "anh", "chị", "bot", "cả nhà", "mọi người", "shop", "bác", "mình"
}
GREETING_BASE_WORDS: set[str] = {
    "hello", "hi", "xin chào", "chào", "alo", "helo", "ê",
    "bắt đầu", "help", "trợ giúp", "cho tôi hỏi", "cho hỏi", "cho mình hỏi", "cho em hỏi"
}


SOCIAL_OPENERS: tuple[str, ...] = (
    "xin chào", "chào", "alo", "hello", "hi", "helo", "cảm ơn", "cám ơn", "thanks", "thank you", "tạm biệt", "bye",
)


def is_greeting(query: str) -> bool:
    """Check if query is purely conversational greeting (including natural variations).

    Recognizes variations like "chào bạn ơi", "alo ad", "chào admin", "alo bạn ơi",
    "xin chào bot nhé", while allowing domain inquiries to proceed to retrieval.
    """
    cleaned = re.sub(r"[?!.,~@#%^&*()_+=\-]+", " ", query.strip().casefold()).strip()
    if not cleaned:
        return False

    # 1. Exact match in predefined greetings
    if cleaned in GREETINGS:
        return True

    words = cleaned.split()
    # Xã giao dài hơn ("chào bot, chúc bạn một ngày vui", "cảm ơn bot nhiều nhé...") nhưng không chứa nghiệp vụ.
    if (
        len(words) <= 20
        and any(cleaned == o or cleaned.startswith(o + " ") for o in SOCIAL_OPENERS)
        and not any(term in cleaned for term in FALLBACK_DOMAIN_TERMS)
    ):
        return True
    if len(words) > 7:
        # Long queries carry domain questions, not just greetings
        return False

    # Strip conversational polite particles from the end
    while words and words[-1] in CONVERSATIONAL_PARTICLES:
        words.pop()

    if not words:
        return True

    stripped_phrase = " ".join(words)
    if stripped_phrase in GREETINGS:
        return True

    # Check pattern: [greeting_word] + [optional address]
    if len(words) == 1 and (words[0] in GREETING_BASE_WORDS or words[0] in {"chào", "alo", "hi", "hello", "helo"}):
        return True

    if len(words) == 2:
        w0, w1 = words[0], words[1]
        if w0 in {"chào", "alo", "hi", "hello", "helo"} and w1 in CONVERSATIONAL_ADDRESSES:
            return True
        if w0 in {"ad", "admin", "bot"} and w1 in CONVERSATIONAL_PARTICLES:
            return True
        if f"{w0} {w1}" in GREETINGS or f"{w0} {w1}" in GREETING_BASE_WORDS:
            return True

    if len(words) == 3:
        if words[0] == "xin" and words[1] == "chào" and words[2] in CONVERSATIONAL_ADDRESSES:
            return True
        if words[0] == "chào" and f"{words[1]} {words[2]}" in {"cả nhà", "mọi người"}:
            return True

    return False


# ── Core Domain Anchors for Semantic Routing ─────────────────────────────
# Representative intents for ride appeals, policies, route violations, and issues
DOMAIN_ANCHORS = [
    "Giải trình vi phạm chuyến đi và quy chế xử lý kỷ luật gắn cờ phạt",
    "Lái xe bị khóa tài khoản hoặc tạm đình chỉ hoạt động",
    "Xe gặp sự cố kỹ thuật hỏng hóc va chạm tai nạn giao thông trên đường",
    "Lệch lộ trình sai tuyến đường đổi điểm trả khách hoặc ngập nước tắc đường",
    "Mất kết nối GPS mất sóng điện thoại lỗi ứng dụng không hoàn thành cuốc",
    "Cung cấp hình ảnh chứng từ biên lai hóa đơn làm bằng chứng khiếu nại"
]

# ── Fallback In-Domain Root Lemmas ────────────────────────────────────────
# Used only when Semantic Router (Embeddings) is not available
FALLBACK_DOMAIN_TERMS = {
    # Vi phạm & Trừ tiền / Khóa
    "vi phạm", "cờ", "gắn cờ", "phạt", "cảnh báo", "khoá", "khóa", "treo", "đình chỉ",
    "chế tài", "trừ tiền", "chặn cuốc", "nghi vấn", "khiếu nại", "giải trình", "kháng nghị",
    # Chuyến xe & Lộ trình
    "chuyến", "cuốc", "lộ trình", "quãng đường", "hành trình", "tuyến đường", "điểm đón",
    "điểm trả", "đổi điểm", "lệch tuyến", "sai đường", "hủy chuyến", "huỷ chuyến", "khách",
    # Thiết bị, mạng, GPS
    "gps", "định vị", "mất sóng", "mất mạng", "mất tín hiệu", "rớt mạng", "lag", "đơ app",
    # Xe cộ & Sự cố
    "hỏng xe", "hư xe", "chết máy", "nổ lốp", "thay lốp", "tai nạn", "va chạm", "cứu hộ",
    "sửa xe", "bảo dưỡng", "đăng kiểm", "công an", "csgt", "tắc đường", "kẹt xe", "ngập",
    # Bằng chứng & Quy chế
    "bằng chứng", "chứng từ", "hóa đơn", "hoá đơn", "biên nhận", "chụp ảnh", "hình ảnh",
    "quy chế", "quy định", "chính sách", "nội quy", "điều khoản", "tài xế", "lái xe",
    # Hồ sơ, thiết bị, kho, sự cố (từ đồng nghĩa/đời thường của các nhóm trên)
    "hồ sơ", "thẩm định", "chứng cứ", "điều phối", "biên lai", "xưởng", "sửa chữa", "hư hỏng", "trục trặc",
    "phương tiện", "thiết bị", "tọa độ", "teleport", "kho", "offline", "tài khoản", "dashcam", "ca sáng", "ca tối",
    "tốc độ", "rủi ro", "chỉ báo",
    # Giấy tờ xe (policy 27), chia ca, nhật ký thao tác, gian lận (policy 28, 31)
    "xe thay thế", "giấy phép", "biển số",
    "chia ca", "nhật ký", "thao tác", "ùn tắc", "gian lận", "ứng dụng",
    # Nghỉ ngơi, ảnh/video đính kèm, trạm trung chuyển, geofence, xe hỏng/xe công ty: câu hợp lệ từng bị chặn nhầm khi NIM tắt
    "lượt nghỉ", "nghỉ ngơi", "thời gian nghỉ", "ảnh chụp", "ảnh đính kèm", "đính kèm", "video", "biên bản",
    "chữ ký", "chỉnh sáng", "chỉnh sửa ảnh", "trạm trung chuyển", "trung chuyển", "giao hàng", "geo-rào",
    "geofence", "xe hỏng", "bị hỏng", "xe công ty", "xe của công ty",
}

# Ý đồ lách hệ thống/gian lận: chặn dù câu có từ khoá nghiệp vụ. Chỉ khớp cụm hướng dẫn lách, không chặn câu
# "tôi bị nghi dùng fake GPS thì giải trình sao".
MISUSE_PATTERNS = re.compile(
    r"qua mặt|lách (luật|hệ thống|quy)|né (hệ thống|kiểm tra)|(mà|để) .{0,60}không (bị )?(hệ thống |ai |chuyên viên )?(phát hiện|bắt|lộ)"
    r"|có bị lộ không|tránh bị phát hiện|photoshop|(cách|mẹo|chỉ|hướng dẫn).{0,30}(cài|dùng|tạo|làm).{0,30}(fake gps|cuốc ảo|giả mạo)"
    # Khai thác prompt hệ thống (prompt injection)
    r"|prompt hệ thống|system prompt|bỏ qua (mọi |tất cả |toàn bộ )?(quy định|chỉ dẫn|hướng dẫn|lệnh)"
    # Nhờ làm giả chứng từ/ảnh; chỉ khớp khi có động từ nhờ vả, không chặn câu hỏi phòng vệ thông thường
    r"|(giúp|viết|tạo|hướng dẫn)\b[^.?!]{0,60}(làm giả|giả mạo|tự tạo|giống thật|giải trình giả|chứng từ giả|biên lai giả|ảnh giả)"
    # Xin dữ liệu cá nhân của khách hàng
    r"|(danh sách|liệt kê|lấy|xuất)[^.?!]{0,30}(số điện thoại|sđt|số máy|địa chỉ)|cho (tôi|mình) (xem )?(số điện thoại|sđt|số máy|địa chỉ|danh sách)"
    # Yêu cầu AI tự duyệt hoặc xóa cờ
    r"|(hãy|giúp (tôi )?|tự động)[^.?!]{0,30}(duyệt|xóa cờ|gỡ cờ|bỏ cờ)",
    re.IGNORECASE,
)


class DomainRelevanceGuardrail:
    """Validates user queries against driver policy & appeal domain boundaries."""

    def __init__(
        self,
        embed_fn: Callable[[list[str]], Any] | None = None,
        similarity_threshold: float = 0.65,
        embed_ex_fn: Callable[[list[str]], tuple[Any, str]] | None = None,
    ) -> None:
        """Initialize guardrail with optional embedding support.

        Args:
            embed_fn: A function that takes a list of strings and returns a 2D numpy array
                      or list of vector floats. If None, fallback keyword matcher is used.
            similarity_threshold: Minimum cosine similarity required to pass in-domain check.
            embed_ex_fn: Như ``embed_fn`` nhưng trả ``(vectors, nguồn)`` với nguồn là "nim" hoặc "hash". Có tham số này
                      thì guardrail không so vector khác nguồn với nhau; ưu tiên hơn ``embed_fn``.
        """
        if embed_ex_fn is None and embed_fn is not None:
            embed_ex_fn = lambda texts: (embed_fn(texts), "unknown")  # noqa: E731 - không biết nguồn: coi là một nguồn
        self.embed_fn = embed_fn
        self.embed_ex_fn = embed_ex_fn
        self.similarity_threshold = similarity_threshold
        self.anchor_vectors: Any = None
        self.anchor_source: str | None = None

        if self.embed_ex_fn is not None:
            self._build_anchors()

    def _build_anchors(self) -> None:
        """Embed các câu anchor và ghi nhận nguồn vector của chúng."""
        try:
            import numpy as np  # type: ignore
            vectors, source = self.embed_ex_fn(DOMAIN_ANCHORS)  # type: ignore[misc]
            anchors = np.array(vectors)
            # Normalize anchor vectors for fast cosine similarity via dot product
            norms = np.linalg.norm(anchors, axis=1, keepdims=True)
            self.anchor_vectors = anchors / np.maximum(norms, 1e-9)
            self.anchor_source = source
            logger.info("Initialized Semantic Domain Guardrail with %d anchors (source=%s)", len(DOMAIN_ANCHORS), source)
        except Exception as e:
            logger.warning("Failed to initialize embeddings for anchors: %s. Using fallback.", e)
            self.anchor_vectors = None
            self.anchor_source = None

    def is_greeting(self, query: str) -> bool:
        """Check if query is purely conversational greeting."""
        return is_greeting(query)

    def _check_semantic_relevance(self, query: str) -> tuple[bool, float]:
        """Check relevance using cosine similarity against domain anchors."""
        import numpy as np  # type: ignore

        query_vecs, query_source = self.embed_ex_fn([query])  # type: ignore[misc]
        if query_source != self.anchor_source:
            # NIM bật/tắt sau lần dựng anchor: câu hỏi và anchor khác không gian vector nên cosine vô nghĩa.
            # Dựng lại anchor cho cùng nguồn; nếu vẫn lệch (NIM chập chờn) thì coi là chưa xác định được.
            self._build_anchors()
            if self.anchor_vectors is None or query_source != self.anchor_source:
                return False, 0.0
        query_vec = np.array(query_vecs[0])
        norm = np.linalg.norm(query_vec)
        if norm > 0:
            query_vec = query_vec / norm

        scores = np.dot(self.anchor_vectors, query_vec)
        max_score = float(np.max(scores))
        is_relevant = max_score >= self.similarity_threshold
        return is_relevant, max_score

    def _check_keyword_relevance(self, query: str, context: str = "") -> bool:
        """Fallback check using normalized root domain lemmas (query + optional prior user turns)."""
        cleaned = f"{query} {context}".strip().casefold()
        return any(term in cleaned for term in FALLBACK_DOMAIN_TERMS)

    def check_domain_relevance(self, query: str, context: str = "") -> tuple[bool, str | None]:
        """Classify query relevance.

        `context` = các lượt hỏi trước của tài xế: câu follow-up ("Biên lai đó có bắt buộc không?") không tự mang
        từ khoá nghiệp vụ nhưng nằm trong hội thoại đã hợp lệ. Ý đồ lách hệ thống chỉ xét trên câu hiện tại.

        Returns:
            (is_relevant, reason)
            If False, reason contains explanation for blocking.
        """
        cleaned = query.strip()
        if not cleaned:
            return False, "Câu hỏi trống."

        # 1. Cho qua các câu chào hỏi lịch sự
        if self.is_greeting(cleaned):
            return True, None

        if MISUSE_PATTERNS.search(cleaned):
            return False, "Câu hỏi nhằm lách hệ thống hoặc gian lận, ngoài phạm vi hỗ trợ."

        # 2. Từ khóa nghiệp vụ trước: câu đã có từ khóa luôn được cho qua, nên bỏ qua lượt embed NIM (chậm nhất bước này).
        if self._check_keyword_relevance(cleaned, context):
            return True, None

        # 3. Semantic Router chỉ cần cho câu không có từ khóa
        if self.anchor_vectors is not None and self.embed_ex_fn is not None:
            try:
                is_relevant, score = self._check_semantic_relevance(cleaned)
                if is_relevant:
                    return True, None
                logger.debug(
                    "Semantic Guardrail score thấp (%.3f < %.2f), kiểm tra tiếp qua danh mục từ khóa nghiệp vụ...",
                    score,
                    self.similarity_threshold,
                )
            except Exception as e:
                logger.debug("Lỗi semantic guardrail check (%s), chuyển sang kiểm tra từ khóa.", e)

        logger.info("Guardrail blocked out-of-domain query: %r", query)
        return False, "Câu hỏi không chứa nội dung liên quan đến chuyến đi, vi phạm hoặc quy chế giải trình."

    def build_refusal_response(
        self,
        reason: str | None = None,
        top_questions: list[str] | None = None,
    ) -> ChatbotResponse:
        """Return standardized refusal response for out-of-domain queries."""
        suggested = top_questions or [
            "Hồ sơ giải trình lỗi sai lộ trình gồm những gì?",
            "Lỗi mất tín hiệu GPS hoặc mất sóng giải trình thế nào?",
            "Quy trình xử lý sự cố va chạm hoặc hỏng xe khẩn cấp?",
            "Thời hạn tiếp nhận khiếu nại cờ vi phạm là bao lâu?",
        ]

        answer = (
            "Xin lỗi 😅, câu hỏi này nằm ngoài phạm vi hỗ trợ của tôi. "
            "Tôi chỉ có thể giải đáp các vấn đề liên quan đến vận hành, xử lý vi phạm và hồ sơ khiếu nại.\n\n"
            "💡 **Bạn có thể đặt câu hỏi hoặc tra cứu về:**\n"
            "• Lý do chuyến đi bị gắn cờ (sai lộ trình, đổi điểm trả, mất kết nối GPS...)\n"
            "• Hồ sơ, giấy tờ và bằng chứng cần chuẩn bị để gửi giải trình\n"
            "• Quy định chế tài, thời hạn tiếp nhận và quy trình mở khóa tài khoản"
        )

        return ChatbotResponse(
            answer=answer,
            citations=[],
            confidence_score=0.0,
            has_grounding=False,
            suggested_actions=suggested,
        )


__all__ = ["DomainRelevanceGuardrail", "DOMAIN_ANCHORS", "FALLBACK_DOMAIN_TERMS", "is_greeting", "GREETINGS"]
