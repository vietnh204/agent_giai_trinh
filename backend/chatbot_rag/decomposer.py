"""Query Decomposition / Sub-Question Splitting Module for Two-Stage RAG.

Decomposes complex, multi-intent, or compound questions into distinct,
independent sub-questions. Enables multi-retrieval and pooled reranking
to provide comprehensive answers covering all sub-aspects.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from backend.config import Settings, get_settings
from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter

logger = logging.getLogger(__name__)

# Danh sách mã lỗi HTTP kích hoạt fallback sang NIM ngay lập tức (bao gồm 429 Rate Limit)
IMMEDIATE_FALLBACK_HTTP_STATUS_CODES: set[int] = {
    429,  # Too Many Requests / Rate Limit -> Kích hoạt fallback sang NIM ngay lập tức
    408,  # Request Timeout
    500,  # Internal Server Error
    502,  # Bad Gateway
    503,  # Service Unavailable
    504,  # Gateway Timeout
    400,  # Bad Request
    401,  # Unauthorized
    403,  # Forbidden
    404,  # Not Found / Model not available
}

DECOMPOSER_PROMPT = """Bạn là bộ phân tích và tách truy vấn (Query Decomposer) cho hệ thống tra cứu quy chế vi phạm của tài xế.

NHIỆM VỤ:
Phân tích tin nhắn của tài xế và tách thành các câu truy vấn tìm kiếm độc lập phục vụ tra cứu quy chế.

NGUYÊN TẮC BẮT BUỘC:
1. Số lượng truy vấn (Sub-queries):
   - Tạo số lượng sub-queries tương ứng chính xác với số lượng ý hỏi độc lập trong tin nhắn của tài xế (Tối đa không quá 3-4 sub-queries).
   - Nếu tin nhắn chỉ có 1 ý hỏi duy nhất: Chỉ trả về 1 câu truy vấn ban đầu.

2. Nguyên tắc Không suy diễn (Strict Relevance):
   - Mỗi sub-query CHỈ ĐƯỢC trích xuất từ thông tin tài xế thực sự hỏi.
   - TUYỆT ĐỐI KHÔNG tự động suy đoán, suy diễn hoặc bổ sung các chủ đề mà tài xế KHÔNG hỏi (ví dụ: không tự thêm câu hỏi về bằng chứng, thủ tục nộp giấy tờ, trừ điểm thưởng... nếu tài xế không đề cập).

3. Định dạng đầu ra:
   - BẮT BUỘC trả về duy nhất 1 JSON array chứa danh sách các chuỗi (strings).
   - KHÔNG bọc trong markdown block (không dùng ```json), KHÔNG kèm lời mở đầu hoặc giải thích thêm.

VÍ DỤ MẪU:
- Input (1 ý): "Tôi muốn biết tự ý ghép kho bị phạt bao nhiêu tiền?"
  Output: ["mức phạt khi tự ý ghép kho ngoài quy định"]

- Input (2 ý): "Xe hỏng thì cần giấy tờ gì, và ghép kho ngoài quy định thì bị phạt thế nào?"
  Output: ["giấy tờ giải trình khi xe hỏng trên đường", "chế tài khi tự ý ghép kho ngoài quy định"]

- Input (3 ý): "Xe hỏng cần giấy tờ gì, ghép kho bị phạt thế nào, và thời hạn gửi giải trình là mấy ngày?"
  Output: ["giấy tờ giải trình khi xe hỏng trên đường", "chế tài khi tự ý ghép kho ngoài quy định", "thời hạn gửi giải trình vi phạm"]

"""


class QueryDecomposer:
    """Decomposes compound user queries into atomic sub-questions."""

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
        """Filter sub-queries using Cosine Similarity for duplicate context and spam."""
        return self.embedder.filter_sub_queries(
            sub_queries=sub_queries,
            original_query=original_query,
            duplicate_threshold=duplicate_threshold,
            spam_threshold=spam_threshold,
            max_sub_queries=self.settings.max_sub_queries,
        )

    async def decompose(self, query: str) -> list[str]:
        """Decompose query into independent sub-questions with Cosine Similarity filtering.
        
        Args:
            query: The user's original query.
            
        Returns:
            List of sub-questions (at least 1 element, which is the original query if atomic).
        """
        cleaned = query.strip()
        if not cleaned:
            return []

        # 1. Quick check: If query is short or doesn't have compound indicators, avoid unnecessary LLM calls
        if not self._might_be_compound(cleaned):
            return [cleaned]

        if not self.settings.enable_query_decomposition:
            return [cleaned]

        # 2. Try LLM decomposition if API key is configured
        has_llm = (
            (self.settings.llm_provider == "deepseek" and bool(self.settings.deepseek_api_key))
            or bool(self.settings.nvidia_api_key)
        )
        if has_llm:
            try:
                sub_queries = await self._decompose_with_llm(cleaned)
                if sub_queries and len(sub_queries) > 1:
                    logger.info("LLM decomposed query into %d raw sub-questions: %s", len(sub_queries), sub_queries)
                    # Apply Cosine Similarity filter for duplicate context and spam
                    filtered = self.filter_sub_queries(sub_queries, original_query=cleaned)
                    logger.info("Cosine-filtered sub-questions: %s", filtered)
                    return filtered if filtered else [cleaned]
            except Exception as exc:
                logger.info("LLM decomposition unavailable (%s), falling back to rule-based splitter", exc)

        # 3. Deterministic rule-based decomposition fallback
        rule_sub_queries = self._decompose_rule_based(cleaned)
        if len(rule_sub_queries) > 1:
            logger.info("Rule-based splitter separated query into %d raw sub-questions: %s", len(rule_sub_queries), rule_sub_queries)
            # Apply Cosine Similarity filter for duplicate context and spam
            filtered = self.filter_sub_queries(rule_sub_queries, original_query=cleaned)
            logger.info("Rule-based cosine-filtered sub-questions: %s", filtered)
            return filtered if filtered else [cleaned]

        return [cleaned]

    def _might_be_compound(self, query: str) -> bool:
        """Heuristic check to determine if query has compound question markers."""
        # Multiple question marks
        if query.count("?") > 1:
            return True

        # Common compound conjunctions in Vietnamese
        connectors = [
            " và ", " đồng thời ", " ngoài ra ", " tiện thể ", " với lại ",
            " còn ", "; ", " còn về ", " tiện cho hỏi ", " tiện hỏi "
        ]
        q_lower = query.lower()
        if any(c in q_lower for c in connectors) and len(query) >= 30:
            return True

        # Newline separating lines
        if "\n" in query:
            lines = [line.strip() for line in query.split("\n") if line.strip()]
            if len(lines) > 1:
                return True

        return False

    async def _decompose_with_llm(self, query: str) -> list[str]:
        """Invoke lightweight LLM to decompose the compound query."""
        prompt = DECOMPOSER_PROMPT.format(max_sub_queries=self.settings.max_sub_queries)

        providers_to_try: list[dict[str, Any]] = []
        if self.settings.llm_provider == "deepseek":
            if self.settings.deepseek_api_key:
                providers_to_try.append({
                    "provider": "DeepSeek",
                    "url": f"{self.settings.deepseek_base_url}/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.deepseek_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.deepseek_model,
                })
            else:
                logger.warning(
                    "DeepSeek provider được cấu hình nhưng thiếu DEEPSEEK_API_KEY. Tự động chuyển phân tách câu hỏi sang NVIDIA NIM."
                )

            if self.settings.nvidia_api_key:
                providers_to_try.append({
                    "provider": "NVIDIA NIM",
                    "url": f"{self.settings.nvidia_base_url}/v1/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.nim_model_decomposer,
                })
        else:
            if self.settings.nvidia_api_key:
                providers_to_try.append({
                    "provider": "NVIDIA NIM",
                    "url": f"{self.settings.nvidia_base_url}/v1/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.nim_model_decomposer,
                })
            if self.settings.deepseek_api_key:
                providers_to_try.append({
                    "provider": "DeepSeek",
                    "url": f"{self.settings.deepseek_base_url}/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.deepseek_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.deepseek_model,
                })

        for p_idx, p_config in enumerate(providers_to_try):
            provider = p_config["provider"]
            url = p_config["url"]
            headers = p_config["headers"]
            model_name = p_config["model"]

            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": f"Phân tách câu hỏi sau nếu cần:\n{query}"},
                ],
                "temperature": 0.0,
                "max_tokens": 256,
            }

            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        choices = data.get("choices", [])
                        if choices:
                            content = choices[0]["message"]["content"].strip()
                            match = re.search(r"\[.*\]", content, re.DOTALL)
                            if match:
                                parsed = json.loads(match.group(0))
                                if isinstance(parsed, list):
                                    clean_list = [str(item).strip() for item in parsed if str(item).strip()]
                                    if clean_list:
                                        return clean_list
                    else:
                        if resp.status_code == 429:
                            logger.warning(
                                "🚨 [%s Decomposer] Gặp mã lỗi HTTP 429 (Rate Limit / Quá tải). "
                                "Kích hoạt fallback sang NVIDIA NIM ngay lập tức!",
                                provider,
                            )
                        elif resp.status_code in IMMEDIATE_FALLBACK_HTTP_STATUS_CODES:
                            logger.warning(
                                "⚠️ [%s Decomposer] Gặp mã lỗi HTTP %d nằm trong danh sách kích hoạt fallback sang NIM: %s",
                                provider,
                                resp.status_code,
                                resp.text[:200],
                            )
                        else:
                            logger.warning(
                                "[%s Decomposer] Gọi API thất bại với mã %d: %s",
                                provider,
                                resp.status_code,
                                resp.text[:200],
                            )
            except Exception as exc:
                logger.warning("[%s Decomposer] Lỗi khi gọi API phân tách: %s", provider, exc)

            if p_idx + 1 < len(providers_to_try):
                next_p = providers_to_try[p_idx + 1]
                logger.warning(
                    "⚠️ Decomposer model %s (%s) lỗi hoặc không khả dụng. Tự động chuyển sang fallback model %s (%s)...",
                    model_name,
                    provider,
                    next_p["model"],
                    next_p["provider"],
                )

        return [query]

    def _decompose_rule_based(self, query: str) -> list[str]:
        """Deterministic regex splitting on sentence boundaries and compound conjunctions."""
        # 1. Check if multiple sentences or lines exist
        lines = [line.strip(" -•\t") for line in query.splitlines() if line.strip(" -•\t")]
        if len(lines) > 1:
            valid_lines = [line for line in lines if len(line) >= 15]
            if len(valid_lines) > 1:
                return valid_lines[: self.settings.max_sub_queries]

        # 2. Check multiple questions separated by '?'
        if query.count("?") > 1:
            raw_parts = [p.strip() for p in query.split("?") if p.strip()]
            parts = [f"{p}?" for p in raw_parts if len(p) >= 12]
            if len(parts) > 1:
                return parts[: self.settings.max_sub_queries]

        # 3. Check compound conjunctions (e.g. ", và ", ", đồng thời ", " và cho tôi hỏi ")
        conjunction_pattern = re.compile(
            r"(?:[,;]\s+|\s+)(?:và|đồng thời|ngoài ra|tiện thể|với lại)\s+(?:cho\s+)?(?:tôi\s+)?(?:hỏi\s+|quy định\s+|thời gian\s+|làm sao\s+|thế nào\s+|có bị\s+|cần\s+)?",
            re.IGNORECASE,
        )
        parts = conjunction_pattern.split(query)
        clean_parts = [p.strip(" ,;?").strip() for p in parts if len(p.strip(" ,;?").strip()) >= 15]
        
        if len(clean_parts) > 1:
            # Re-add question mark if needed and limit strictly to max_sub_queries
            formatted = [f"{p}?" if not p.endswith("?") else p for p in clean_parts]
            return formatted[: self.settings.max_sub_queries]

        return [query]


__all__ = ["QueryDecomposer"]
