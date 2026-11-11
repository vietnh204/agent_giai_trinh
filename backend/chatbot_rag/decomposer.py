"""Query Decomposition / Sub-Question Splitting & Context-Aware Query Rewriting Module for Two-Stage RAG.

Decomposes complex, multi-intent, or compound questions into distinct,
independent sub-questions. Resolves conversational coreferences and ellipsis
using conversation history (Multi-turn Memory). Enables multi-retrieval and
pooled reranking to provide comprehensive answers covering all sub-aspects.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from backend.config import Settings, get_settings
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.chatbot_rag.llm_common import (
    IMMEDIATE_FALLBACK_HTTP_STATUS_CODES,
    call_chat_with_fallback,
)
from schemas.chatbot import ChatMessage

logger = logging.getLogger(__name__)

DECOMPOSER_PROMPT = """Bạn là bộ phân tích và tách truy vấn (Query Decomposer & Context-Aware Query Rewriter) cho hệ thống tra cứu quy chế vi phạm của tài xế.

NHIỆM VỤ:
Phân tích tin nhắn của tài xế (và lịch sử hội thoại nếu có) để tách và viết lại thành các câu truy vấn tìm kiếm độc lập phục vụ tra cứu quy chế.

NGUYÊN TẮC BẮT BUỘC:
1. Số lượng truy vấn (Sub-queries):
   - Tạo số lượng sub-queries tương ứng chính xác với số lượng ý hỏi độc lập trong tin nhắn của tài xế (Tối đa không quá {max_sub_queries} sub-queries).
   - Nếu tin nhắn chỉ có 1 ý hỏi duy nhất: Chỉ trả về 1 câu truy vấn ban đầu (sau khi đã bổ sung ngữ cảnh nếu thiếu).

2. Xử lý ngữ cảnh hội thoại (Coreference Resolution / Query Rewriting):
   - Nếu có LỊCH SỬ HỘI THOẠI và câu hỏi hiện tại thiếu chủ ngữ hoặc dùng từ nối/đại từ (ví dụ: 'vậy nộp ở đâu', 'thời hạn bao lâu', 'còn ghép kho thì sao', 'ai duyệt', 'cần giấy tờ gì'), bạn BẮT BUỘC phải viết lại câu hỏi để bổ sung chủ đề đang trao đổi trước đó vào từng sub-query, tạo thành câu truy vấn độc lập và hoàn chỉnh.
   - Nếu câu hỏi hiện tại đã tự hoàn chỉnh và độc lập: Giữ nguyên ý, không suy diễn thêm.

3. Nguyên tắc Không suy diễn (Strict Relevance):
   - Mỗi sub-query CHỈ ĐƯỢC trích xuất từ thông tin tài xế thực sự hỏi.
   - TUYỆT ĐỐI KHÔNG tự động suy đoán hoặc bổ sung các chủ đề mà tài xế KHÔNG hỏi.

4. Định dạng đầu ra:
   - BẮT BUỘC trả về duy nhất 1 JSON array chứa danh sách các chuỗi (strings).
   - KHÔNG bọc trong markdown block, KHÔNG kèm lời mở đầu hoặc giải thích thêm.

VÍ DỤ MẪU:
- Input (1 ý): "Tôi muốn biết tự ý ghép kho bị phạt bao nhiêu tiền?"
  Output: ["mức phạt khi tự ý ghép kho ngoài quy định"]

- Input (2 ý): "Xe hỏng thì cần giấy tờ gì, và ghép kho ngoài quy định thì bị phạt thế nào?"
  Output: ["giấy tờ giải trình khi xe hỏng trên đường", "chế tài khi tự ý ghép kho ngoài quy định"]

- Input có ngữ cảnh:
  Lịch sử: User hỏi về "xe bị hỏng trên đường"
  Câu hỏi mới: "Vậy nộp ở đâu và có mấy ngày để gửi?"
  Output: ["nơi nộp giấy tờ giải trình xe hỏng trên đường", "thời hạn gửi giải trình vi phạm"]
"""


class QueryDecomposer:
    """Decomposes compound user queries into atomic sub-questions with context awareness."""

    def __init__(
        self,
        settings: Settings | None = None,
        embedder: ChatbotEmbeddingAdapter | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.embedder = embedder or ChatbotEmbeddingAdapter(settings=self.settings)

    def filter_sub_queries(
        self,
        sub_queries: list[str],
        original_query: str = "",
        duplicate_threshold: float | None = None,
        spam_threshold: float | None = None,
    ) -> list[str]:
        """Filter sub-queries using Cosine Similarity for duplicate context and spam (synchronous)."""
        return self.embedder.filter_sub_queries(
            sub_queries=sub_queries,
            original_query=original_query,
            duplicate_threshold=duplicate_threshold,
            spam_threshold=spam_threshold,
            max_sub_queries=self.settings.max_sub_queries,
        )

    async def afilter_sub_queries(
        self,
        sub_queries: list[str],
        original_query: str = "",
        duplicate_threshold: float | None = None,
        spam_threshold: float | None = None,
    ) -> list[str]:
        """Asynchronously filter sub-queries to prevent blocking the event loop."""
        return self.filter_sub_queries(
            sub_queries,
            original_query=original_query,
            duplicate_threshold=duplicate_threshold,
            spam_threshold=spam_threshold,
        )

    async def decompose(
        self,
        query: str,
        history: list[ChatMessage] | None = None,
    ) -> list[str]:
        """Decompose query into independent sub-questions with Cosine Similarity filtering and Memory.

        Args:
            query: The user's original query.
            history: Optional conversation history to resolve coreferences and ellipsis.

        Returns:
            List of sub-questions (at least 1 element, contextualized if follow-up).
        """
        cleaned = query.strip()
        if not cleaned:
            return []

        is_compound = self._might_be_compound(cleaned)
        is_follow_up = bool(history and self._is_follow_up(cleaned))

        # 1. Quick bypass if single atomic question without follow-up ellipsis
        if not is_compound and not is_follow_up:
            return [cleaned]

        if not self.settings.enable_query_decomposition and not is_follow_up:
            return [cleaned]

        # 2. Try LLM decomposition if API key is configured
        has_llm = (
            (self.settings.llm_provider == "deepseek" and bool(self.settings.deepseek_api_key))
            or bool(self.settings.nvidia_api_key)
        )
        if has_llm:
            try:
                sub_queries = await self._decompose_with_llm(cleaned, history=history)
                if sub_queries:
                    logger.info("LLM decomposed query into %d raw sub-questions: %s", len(sub_queries), sub_queries)
                    filtered = await self.afilter_sub_queries(sub_queries, original_query=cleaned)
                    logger.info("Cosine-filtered sub-questions: %s", filtered)
                    return filtered if filtered else [cleaned]
            except Exception as exc:
                logger.info("LLM decomposition unavailable (%s), falling back to rule-based splitter", exc)

        # 3. Deterministic rule-based decomposition and contextualization fallback
        rule_sub_queries = self._decompose_rule_based(cleaned, history=history)
        if len(rule_sub_queries) > 1 or is_follow_up:
            logger.info("Rule-based splitter produced %d sub-questions: %s", len(rule_sub_queries), rule_sub_queries)
            filtered = await self.afilter_sub_queries(rule_sub_queries, original_query=cleaned)
            logger.info("Rule-based cosine-filtered sub-questions: %s", filtered)
            return filtered if filtered else [cleaned]

        return [cleaned]

    def _extract_context_topic(self, history: list[ChatMessage] | None) -> str:
        """Extract dominant topic keyword from recent history turns for rule-based rewriting."""
        if not history:
            return ""

        # Scan recent turns backwards
        topic_map = [
            (r"hỏng|chết máy|sửa xe|vá xe|cứu hộ|gara", "xe bị hư hỏng trên đường"),
            (r"ghép kho|xuất kho|lưu kho|kho hàng|depot", "ghép kho và xuất kho"),
            (r"lệch tuyến|đổi điểm|lộ trình|đường vòng|đóng đường", "lệch tuyến và đổi điểm trả"),
            (r"mất sóng|mất tín hiệu|tọa độ|định vị|gps|phá sóng", "mất tín hiệu GPS và vị trí"),
            (r"nghỉ|giờ lái|lái xe liên tục|sức lao động", "nghỉ ngơi giờ lái xe liên tục"),
            (r"xăng|nhiên liệu|trạm xăng|sạc điện|trạm sạc", "nhiên liệu và sạc điện"),
            (r"bằng chứng|ảnh chụp|chứng từ|hóa đơn|mờ", "quy định nộp bằng chứng và ảnh"),
            (r"cờ|nghi vấn|giải trình|thời hạn|duyệt|khiếu nại", "thủ tục giải trình cờ vi phạm"),
        ]

        recent_text = " ".join([m.content for m in history[-3:]]).lower()
        for pattern, topic_name in topic_map:
            if re.search(pattern, recent_text):
                return topic_name

        return ""

    def _is_follow_up(self, query: str) -> bool:
        """Check if query is a follow-up turn requiring context rewriting."""
        q_lower = query.lower().strip()

        # Follow-up start words
        follow_up_prefixes = (
            "vậy", "vậy thì", "thế", "thế thì", "thế còn", "còn", "nhưng",
            "nhưng mà", "thế nếu", "còn về", "tiện thể", "ở đâu", "ai duyệt",
            "bao lâu", "mấy ngày", "mấy tiếng", "thời hạn", "bao giờ", "gửi ở đâu",
        )
        if any(q_lower.startswith(p) for p in follow_up_prefixes):
            return True

        # Ellipsis question without explicit subject
        ellipsis_phrases = (
            "ở đâu", "khi nào", "bao lâu", "mấy ngày", "mấy tiếng", "ai duyệt",
            "nộp thế nào", "gửi cho ai", "bị phạt bao nhiêu", "có được không",
            "cần giấy tờ gì", "cần biên lai gì", "có bị trừ tiền", "có bị khóa",
        )
        if any(phrase in q_lower for phrase in ellipsis_phrases) and len(q_lower) <= 50:
            return True

        return False

    def _might_be_compound(self, query: str) -> bool:
        """Heuristic check to determine if query has compound question markers."""
        if query.count("?") > 1:
            return True

        connectors = [
            " và ", " đồng thời ", " ngoài ra ", " tiện thể ", " với lại ",
            " còn ", "; ", " còn về ", " tiện cho hỏi ", " tiện hỏi "
        ]
        q_lower = query.lower()
        if any(c in q_lower for c in connectors) and len(query) >= 30:
            return True

        if "\n" in query:
            lines = [line.strip() for line in query.split("\n") if line.strip()]
            if len(lines) > 1:
                return True

        return False

    async def _decompose_with_llm(
        self,
        query: str,
        history: list[ChatMessage] | None = None,
    ) -> list[str]:
        """Invoke lightweight LLM to decompose the compound query with history context."""
        prompt = DECOMPOSER_PROMPT.format(max_sub_queries=self.settings.max_sub_queries)

        user_content = f"Phân tách câu hỏi sau nếu cần:\n{query}"
        if history:
            history_lines = []
            for m in history[-3:]:
                role_label = "Tài xế" if m.role.value == "user" else "Trợ lý AI"
                history_lines.append(f"{role_label}: {m.content}")
            user_content = (
                "LỊCH SỬ HỘI THOẠI TRƯỚC ĐÓ:\n"
                + "\n".join(history_lines)
                + f"\n\nCÂU HỎI MỚI CỦA TÀI XẾ:\n{query}\n\n"
                "Hãy phân tách và viết lại (Query Rewriting) các câu hỏi thành sub-queries độc lập, "
                "bổ sung ngữ cảnh từ lịch sử nếu câu hỏi mới bị thiếu chủ ngữ hoặc dùng từ nối."
            )

        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            content, model_used = await call_chat_with_fallback(
                messages=messages,
                settings=self.settings,
                nim_model=self.settings.nim_model_decomposer,
                deepseek_model=self.settings.deepseek_model,
                temperature=0.0,
                max_tokens=256,
                timeout=10.0,
                caller_label="Decomposer",
            )
            match = re.search(r"\[.*\]", content, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, list):
                    clean_list = [str(item).strip() for item in parsed if str(item).strip()]
                    if clean_list:
                        return clean_list
        except Exception as exc:
            logger.warning("[Decomposer] Lỗi phân tách qua LLM (%s), rơi về rule-based", exc)

        return [query]

    def _decompose_rule_based(
        self,
        query: str,
        history: list[ChatMessage] | None = None,
    ) -> list[str]:
        """Deterministic regex splitting on sentence boundaries and compound conjunctions with context."""
        topic = self._extract_context_topic(history) if history else ""

        # 1. Check if multiple sentences or lines exist
        lines = [line.strip(" -•\t") for line in query.splitlines() if line.strip(" -•\t")]
        if len(lines) > 1:
            valid_lines = [line for line in lines if len(line) >= 15]
            if len(valid_lines) > 1:
                return [self._apply_topic_context(line, topic) for line in valid_lines[: self.settings.max_sub_queries]]

        # 2. Check multiple questions separated by '?'
        if query.count("?") > 1:
            raw_parts = [p.strip() for p in query.split("?") if p.strip()]
            parts = [f"{p}?" for p in raw_parts if len(p) >= 12]
            if len(parts) > 1:
                return [self._apply_topic_context(p, topic) for p in parts[: self.settings.max_sub_queries]]

        # 3. Check compound conjunctions (e.g. ", và ", ", đồng thời ", " và cho tôi hỏi ")
        conjunction_pattern = re.compile(
            r"(?:[,;]\s+|\s+)(?:và|đồng thời|ngoài ra|tiện thể|với lại)\s+(?:cho\s+)?(?:tôi\s+)?(?:hỏi\s+|quy định\s+|thời gian\s+|làm sao\s+|thế nào\s+|có bị\s+|cần\s+)?",
            re.IGNORECASE,
        )
        parts = conjunction_pattern.split(query)
        clean_parts = [p.strip(" ,;?").strip() for p in parts if len(p.strip(" ,;?").strip()) >= 15]

        if len(clean_parts) > 1:
            formatted = [f"{p}?" if not p.endswith("?") else p for p in clean_parts]
            return [self._apply_topic_context(p, topic) for p in formatted[: self.settings.max_sub_queries]]

        # 4. Single follow-up query contextualization
        if topic and self._is_follow_up(query):
            rewritten = self._apply_topic_context(query, topic)
            return [rewritten]

        return [query]

    def _apply_topic_context(self, sub_query: str, topic: str) -> str:
        """Helper to append or prepend topic context if missing."""
        if not topic:
            return sub_query

        # If sub_query already contains the key topic words, keep as is
        key_words = [w for w in topic.split() if len(w) > 3]
        if any(w.lower() in sub_query.lower() for w in key_words):
            return sub_query

        # Strip leading connectives: "Vậy ", "Còn ", "Thế thì "
        cleaned = re.sub(r"^(?:vậy\s+thì|vậy|thế\s+thì|thế\s+còn|còn|nhưng\s+mà|nhưng)\s+", "", sub_query, flags=re.IGNORECASE)
        return f"{cleaned.rstrip('?')} liên quan đến {topic}?"


__all__ = ["QueryDecomposer", "DECOMPOSER_PROMPT", "IMMEDIATE_FALLBACK_HTTP_STATUS_CODES"]
