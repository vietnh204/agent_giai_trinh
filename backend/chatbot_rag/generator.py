"""Stage 3 of Chatbot RAG: Grounded Response Generation with Strict Citation.

Generates driver-facing answers strictly grounded in retrieved policy clauses.
Enforces Article/Clause citations and anti-hallucination guardrails.
Dynamically injects top frequent questions and contextual actions from the 100 cases.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.config import Settings, get_settings
from backend.chatbot_rag.suggester import CaseFAQEngine
from schemas.chatbot import ChatMessage, ChatbotResponse, CitationRef, MessageRole
from schemas.rag import ScoredChunk

logger = logging.getLogger(__name__)

CHATBOT_SYSTEM_PROMPT = """Bạn là Trợ lý AI Hỗ trợ Tài xế giải trình cờ vi phạm (Driver Appeal & Policy Assistant).
Nhiệm vụ của bạn:
1. Giải thích lý do tài xế bị cảnh báo/gắn cờ (ví dụ: thay đổi điểm trả, sai lệch GPS, lộ trình bất thường, bảo trì, ghép kho) một cách lịch sự, thấu hiểu và rõ ràng.
2. Hướng dẫn tài xế các bước kháng nghị và những bằng chứng cần chuẩn bị (ảnh chụp màn hình ứng dụng lúc khách đổi điểm, tin nhắn khách, hóa đơn, xác nhận kho...).
3. BẮT BUỘC TRÍCH DẪN ĐIỀU/KHOẢN: Mọi thông tin quy định bạn cung cấp PHẢI kèm trích dẫn chính xác định dạng [Mã điều khoản - Tên quy định] dựa TRỰC TIẾP trên các điều khoản chính sách trong CONTEXT.
4. NGUYÊN TẮC BẢO VỆ & CHỐNG SUY ĐOÁN:
   - Bạn KHÔNG ĐƯỢC kết luận tài xế có gian lận hay vi phạm hay không. Quyết định thuộc về chuyên viên thẩm định.
   - CHỈ trả lời dựa trên CONTEXT được cung cấp. Tuyệt đối KHÔNG tự bịa đặt điều khoản hay chính sách không có trong tài liệu.
   - Nếu CONTEXT không chứa thông tin phù hợp, hãy thông báo rõ ràng rằng hiện chưa tìm thấy điều khoản quy định tương ứng và hướng dẫn tài xế liên hệ bộ phận hỗ trợ hoặc nộp giải trình kèm chứng từ.
5. NGUYÊN TẮC HỘI THOẠI & PHONG CÁCH TRẢ LỜI:
   - Trả lời thẳng vào trọng tâm câu hỏi của tài xế.
   - TUYỆT ĐỐI KHÔNG lặp lại câu chào giới thiệu bản thân ("Chào bạn. Tôi là Manucian AI...", "Chào bạn, về thắc mắc của bạn...") ở các câu hỏi tiếp theo. Chỉ tập trung trả lời rõ ràng điều khoản và hướng dẫn bằng chứng.
"""


class ChatbotGenerator:
    """Generates strictly grounded answers with citations for the driver chatbot."""

    def __init__(
        self,
        settings: Settings | None = None,
        suggester: CaseFAQEngine | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.suggester = suggester or CaseFAQEngine(settings=self.settings)

    async def generate_response(
        self,
        query: str,
        scored_chunks: list[ScoredChunk],
        history: list[ChatMessage] | None = None,
        case_info: dict[str, Any] | None = None,
    ) -> ChatbotResponse:
        """Generate grounded response from relevant chunks and conversation history."""
        # 1. Check for friendly conversational greeting -> suggest Top 5 most frequent questions from 100 cases
        cleaned_query = query.strip().casefold()
        greeting_words = {"hello", "hi", "xin chào", "chào", "chào bạn", "alo", "helo", "ê", "chào ad", "chào bot"}
        if cleaned_query in greeting_words:
            top_5_questions = self.suggester.get_top_frequent_questions(top_k=5)
            return ChatbotResponse(
                answer=(
                    "Chào bạn. Tôi là Manucian AI chuyên trách hỗ trợ giải trình và giải đáp chính sách, quy chế chuyến đi dành cho đối tác tài xế.\n\n"
                    "Tôi có thể hỗ trợ bạn:\n"
                    "• Tra cứu lý do chuyến đi bị hệ thống gắn cờ cảnh báo rà soát\n"
                    "• Tìm hiểu quy định về thay đổi điểm trả, mất sóng GPS, bảo trì xe, ghép kho\n"
                    "• Hướng dẫn chuẩn bị các bằng chứng và thủ tục để gửi giải trình khiếu nại\n\n"
                    "Dưới đây là 5 câu hỏi thường gặp nhất từ các trường hợp thực tế trong hệ thống. "
                    "Bạn có thể chọn hoặc gõ câu hỏi của mình:"
                ),
                citations=[],
                confidence_score=1.0,
                has_grounding=True,
                suggested_actions=top_5_questions,
            )

        # 2. Check if we have valid grounded context
        if not scored_chunks:
            return self._build_ungrounded_response(query)

        # 3. Build citations list
        citations: list[CitationRef] = []
        max_score = 0.0
        context_parts: list[str] = []

        for sc in scored_chunks:
            chunk = sc.chunk
            meta = chunk.metadata
            score = sc.score
            if score > max_score:
                max_score = score

            clause_id = meta.get("clause_id", "N/A")
            policy_id = meta.get("policy_id", "N/A")
            source_ref = chunk.source_ref or f"policy:{policy_id}:{clause_id}"

            citation = CitationRef(
                policy_id=policy_id,
                clause_id=clause_id,
                section=meta.get("section", ""),
                title=meta.get("title", ""),
                text=chunk.text,
                source_ref=source_ref,
                score=round(score, 4),
            )
            citations.append(citation)
            context_parts.append(
                f"- [{clause_id}] (Thuộc {policy_id}): {chunk.text}"
            )

        context_str = "\n".join(context_parts)

        # 4. Call LLM or use grounded fallback
        if self.settings.nvidia_api_key:
            answer = await self._call_llm(query, context_str, history, case_info)
        else:
            answer = self._generate_fallback_answer(query, context_parts, citations)

        # 5. Dynamically select suggested actions & follow-up questions from the 100 cases
        suggested_actions = self.suggester.get_contextual_suggestions(
            query=query,
            scored_chunks=scored_chunks,
            case_info=case_info,
            top_k=4,
        )

        return ChatbotResponse(
            answer=answer,
            citations=citations,
            confidence_score=round(max_score, 4),
            has_grounding=True,
            suggested_actions=suggested_actions,
        )

    def _build_ungrounded_response(self, query: str) -> ChatbotResponse:
        """Strict fallback when no retrieved chunks meet the confidence threshold."""
        logger.info("No chunks passed confidence threshold for query: %r", query)
        # Dynamically retrieve top frequent questions from 100 cases
        top_questions = self.suggester.get_top_frequent_questions(top_k=4)

        answer = (
            "Hệ thống hiện không tìm thấy điều khoản quy định hoặc chính sách nào "
            "phù hợp trực tiếp với câu hỏi của bạn trong cơ sở dữ liệu quy chế hiện tại.\n\n"
            "Để được hỗ trợ chính xác nhất, bạn vui lòng liên hệ tổng đài hỗ trợ đối tác tài xế "
            "hoặc gửi biểu mẫu giải trình kèm chứng từ chuyến đi để chuyên viên kiểm tra trực tiếp."
        )
        return ChatbotResponse(
            answer=answer,
            citations=[],
            confidence_score=0.0,
            has_grounding=False,
            suggested_actions=top_questions,
        )

    async def _call_llm(
        self,
        query: str,
        context: str,
        history: list[ChatMessage] | None,
        case_info: dict[str, Any] | None,
    ) -> str:
        """Call NVIDIA NIM Chat Completions endpoint."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": CHATBOT_SYSTEM_PROMPT}
        ]

        # Add recent conversation history (up to settings limit)
        if history:
            limit = self.settings.chatbot_max_history_turns
            for msg in history[-limit:]:
                messages.append({"role": msg.role.value, "content": msg.content})

        user_content = f"CONTEXT CHÍNH SÁCH QUY ĐỊNH:\n{context}\n\n"
        if case_info:
            user_content += f"THÔNG TIN HỒ SƠ CỦA BẠN: {case_info}\n\n"
        user_content += f"CÂU HỎI CỦA TÀI XẾ:\n{query}\n\nHãy trả lời chi tiết và kèm trích dẫn Điều/Khoản chính sách rõ ràng."

        messages.append({"role": "user", "content": user_content})

        url = f"{self.settings.nvidia_base_url}/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.nvidia_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.nim_model_agent,
            "messages": messages,
            "temperature": self.settings.chatbot_temperature,
            "top_p": self.settings.nim_top_p,
            "max_tokens": self.settings.nim_max_tokens,
            "stream": False,
        }

        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    choices = data.get("choices", [])
                    if choices:
                        content = choices[0].get("message", {}).get("content")
                        if content:
                            return content.strip()
                        logger.warning("LLM API returned empty content, falling back to local synthesis")
                        return self._generate_fallback_answer(query, [context], [])
                logger.warning("LLM API returned status %d, falling back to local synthesis", resp.status_code)
        except Exception as exc:
            logger.warning("Error invoking LLM API: %s, falling back to local synthesis", exc)

        return self._generate_fallback_answer(query, [context], [])

    def _generate_fallback_answer(
        self,
        query: str,
        context_parts: list[str],
        citations: list[CitationRef],
    ) -> str:
        """Deterministic grounded answer directly answering the question without repeating greeting."""
        clauses_summary = "\n".join(f"• {c}" for c in context_parts[:3])
        citation_tags = ", ".join(f"[{c.clause_id}]" for c in citations[:3]) or "[Quy chế hiện hành]"

        return (
            f"Căn cứ theo quy định tại {citation_tags}, nội dung này được quy định cụ thể như sau:\n\n"
            f"{clauses_summary}\n\n"
            f"📌 **Hướng dẫn thực hiện:**\n"
            f"1. Cờ nghi vấn chỉ dùng để tạo hồ sơ rà soát, chưa phải kết luận vi phạm của bạn.\n"
            f"2. Bạn có quyền gửi giải trình chi tiết và đính kèm bằng chứng (ví dụ: ảnh chụp màn hình ứng dụng lúc khách đổi điểm trả, biên nhận cứu hộ/sửa chữa hoặc phiếu kho).\n"
            f"3. Chuyên viên thẩm định sẽ trực tiếp đối soát chứng từ và phản hồi kết quả."
        )


__all__ = ["ChatbotGenerator", "CHATBOT_SYSTEM_PROMPT"]
