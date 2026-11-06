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

logger = logging.getLogger(__name__)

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

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def decompose(self, query: str) -> list[str]:
        """Decompose query into independent sub-questions.
        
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
        if self.settings.nvidia_api_key:
            try:
                sub_queries = await self._decompose_with_llm(cleaned)
                if sub_queries and len(sub_queries) > 1:
                    logger.info("LLM decomposed query into %d sub-questions: %s", len(sub_queries), sub_queries)
                    return sub_queries[: self.settings.max_sub_queries]
            except Exception as exc:
                logger.info("LLM decomposition unavailable (%s), falling back to rule-based splitter", exc)

        # 3. Deterministic rule-based decomposition fallback
        rule_sub_queries = self._decompose_rule_based(cleaned)
        if len(rule_sub_queries) > 1:
            logger.info("Rule-based splitter separated query into %d sub-questions: %s", len(rule_sub_queries), rule_sub_queries)
            return rule_sub_queries[: self.settings.max_sub_queries]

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
        url = f"{self.settings.nvidia_base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key}",
            "Content-Type": "application/json",
        }
        prompt = DECOMPOSER_PROMPT.format(max_sub_queries=self.settings.max_sub_queries)
        payload = {
            "model": self.settings.nim_model_decomposer,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Phân tách câu hỏi sau nếu cần:\n{query}"},
            ],
            "temperature": 0.0,
            "max_tokens": 256,
        }

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                choices = data.get("choices", [])
                if choices:
                    content = choices[0]["message"]["content"].strip()
                    # Extract JSON array
                    match = re.search(r"\[.*\]", content, re.DOTALL)
                    if match:
                        parsed = json.loads(match.group(0))
                        if isinstance(parsed, list):
                            clean_list = [str(item).strip() for item in parsed if str(item).strip()]
                            if clean_list:
                                return clean_list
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
