"""Stage 3 of Chatbot RAG: Grounded Response Generation with Strict Citation.

Generates driver-facing answers strictly grounded in retrieved policy clauses.
Enforces Article/Clause citations and anti-hallucination guardrails.
Dynamically injects top frequent questions and contextual actions from the 100 cases.
"""
from __future__ import annotations

import logging
import re
from typing import Any

import httpx

from backend.config import Settings, get_settings
from backend.chatbot_rag.prompts import CHATBOT_SYNTHESIS_SYSTEM_PROMPT
from backend.chatbot_rag.suggester import CaseFAQEngine
from schemas.chatbot import ChatMessage, ChatbotResponse, CitationRef, MessageRole
from schemas.rag import ScoredChunk
from langfuse import get_client, observe

logger = logging.getLogger(__name__)

# Maintain backward compatibility
CHATBOT_SYSTEM_PROMPT = CHATBOT_SYNTHESIS_SYSTEM_PROMPT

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


class ChatbotGenerator:
    """Generates strictly grounded answers with citations for the driver chatbot."""

    def __init__(
        self,
        settings: Settings | None = None,
        suggester: CaseFAQEngine | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.suggester = suggester or CaseFAQEngine(settings=self.settings)
        self.langfuse = get_client()

    @observe(
        name="chatbot-rag-response",
        capture_input=False,
        capture_output=False,
    )
    async def generate_response(
        self,
        query: str,
        scored_chunks: list[ScoredChunk],
        history: list[ChatMessage] | None = None,
        case_info: dict[str, Any] | None = None,
        sub_queries: list[str] | None = None,
    ) -> ChatbotResponse:
        """Generate grounded response from relevant chunks and conversation history."""
        # 1. Check for friendly conversational greeting -> suggest Top 5 most frequent questions from 100 cases
        try :
            cleaned_query = query.strip().casefold()
            greeting_words = {"hello", "hi", "xin chào", "chào", "chào bạn", "alo", "helo", "ê", "chào ad", "chào bot"}
            if cleaned_query in greeting_words:
                top_5_questions = self.suggester.get_top_frequent_questions(top_k=5)
                return ChatbotResponse(
                    answer=(
                        "👋 Chào bạn. Tôi là Manucian AI chuyên trách hỗ trợ giải trình cờ vi phạm và giải đáp chính sách, quy chế chuyến đi dành cho đối tác tài xế.\n\n"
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

                # Use formatted citation_tag from deduplication layer if available
                citation_tag = meta.get("citation_tag") or f"([{clause_id}] thuộc {policy_id})"
                context_parts.append(
                    f"- {citation_tag}: {chunk.text}"
                )

            context_str = "\n".join(context_parts)
            self.langfuse.update_current_span(
                metadata={
                    "retrieved_chunks": len(scored_chunks),
                    "max_score": round(max_score, 4),
                    "provider": self.settings.llm_provider,
                }
            )

            # 4. Call LLM or use grounded fallback
            # Sẵn sàng gọi LLM nếu có cấu hình DeepSeek hoặc NVIDIA NIM
            has_llm = bool(
                (self.settings.llm_provider == "deepseek" and self.settings.deepseek_api_key)
                or self.settings.nvidia_api_key
                or (self.settings.llm_provider == "nvidia" and self.settings.deepseek_api_key)
            )
            if has_llm:
                answer, model_used = await self._call_llm(
                    query=query,
                    context=context_str,
                    history=history,
                    case_info=case_info,
                    sub_queries=sub_queries,
                    scored_chunks=scored_chunks,
                )
            else:
                answer = self._generate_fallback_answer(
                    query=query,
                    scored_chunks=scored_chunks,
                    sub_queries=sub_queries,
                )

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
        
        finally:
            # Bắt buộc đẩy toàn bộ event trong buffer lên Langfuse server ngay lập tức
            try:
                self.langfuse.flush()
            except Exception:
                pass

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
        history: list[ChatMessage] | None = None,
        case_info: dict[str, Any] | None = None,
        sub_queries: list[str] | None = None,
        scored_chunks: list[ScoredChunk] | None = None,
    ) -> tuple[str, str]:
        """Call LLM Chat Completions endpoint (DeepSeek or NVIDIA NIM)."""
        messages: list[dict[str, str]] = [
            {"role": "system", "content": CHATBOT_SYSTEM_PROMPT}
        ]

        # Add recent conversation history (up to settings limit)
        if history:
            limit = self.settings.chatbot_max_history_turns
            for msg in history[-limit:]:
                messages.append({"role": msg.role.value, "content": msg.content})

        if sub_queries and len(sub_queries) > 1:
            sub_q_prompts = "\n".join(
                f"🔹 {idx}. {sq.strip(' ?')}?" for idx, sq in enumerate(sub_queries[:2], 1)
            )
            user_content = (
                f"CONTEXT CHÍNH SÁCH QUY ĐỊNH:\n{context}\n\n"
                f"{'THÔNG TIN HỒ SƠ: ' + str(case_info) + chr(10) + chr(10) if case_info else ''}"
                f"CÂU HỎI GỐC CỦA TÀI XẾ:\n{query}\n\n"
                f"CÁC Ý HỎI BẮT BUỘC TRẢ LỜI ĐỘC LẬP:\n{sub_q_prompts}\n\n"
                f"QUY TẮC ĐỊNH DẠNG BẮT BUỘC:\n"
                f"1. Phân tách câu hỏi: BẮT BUỘC trích dẫn lại từng câu hỏi con theo định dạng:\n"
                f"   🔹 1. [Trích nguyên văn câu hỏi con 1]?\n"
                f"   [Nội dung trả lời trực tiếp bên dưới câu hỏi con 1, cuối mỗi ý/câu bắt buộc mở ngoặc đơn trích dẫn nguồn ([MÃ_ĐIỀU_KHOẢN] thuộc TÊN_POLICY)]\n\n"
                f"   🔹 2. [Trích nguyên văn câu hỏi con 2]?\n"
                f"   [Nội dung trả lời trực tiếp bên dưới câu hỏi con 2, cuối mỗi ý/câu bắt buộc mở ngoặc đơn trích dẫn nguồn ([MÃ_ĐIỀU_KHOẢN] thuộc TÊN_POLICY)]\n\n"
                f"2. Gộp trích dẫn nếu cùng nội dung quy định: ví dụ ([DEPOT_05] thuộc DEMO_POLICY_21, [DEPOT_02] thuộc DEMO_POLICY_02).\n"
                f"3. TUYỆT ĐỐI KHÔNG đưa điểm tin cậy hay thông số kỹ thuật nội bộ vào câu trả lời.\n"
                f"4. Kết thúc bằng phần:\n"
                f"📌 Hướng dẫn thực hiện / Lưu ý hồ sơ:\n"
                f"- [Lưu ý 1 ngắn gọn]\n"
                f"- [Lưu ý 2 ngắn gọn]"
            )
        else:
            user_content = (
                f"CONTEXT CHÍNH SÁCH QUY ĐỊNH:\n{context}\n\n"
                f"{'THÔNG TIN HỒ SƠ CỦA BẠN: ' + str(case_info) + chr(10) + chr(10) if case_info else ''}"
                f"CÂU HỎI CỦA TÀI XẾ:\n{query}\n\n"
                f"YÊU CẦU ĐỊNH DẠNG BẮT BUỘC:\n"
                f"- Trả lời thẳng vào câu hỏi, cuối câu/ý trích dẫn nguồn ([MÃ_ĐIỀU_KHOẢN] thuộc TÊN_POLICY).\n"
                f"- TUYỆT ĐỐI KHÔNG đưa bất kỳ tham số kỹ thuật (score, grounded) vào câu trả lời.\n"
                f"- Kết thúc bằng phần:\n"
                f"📌 Hướng dẫn thực hiện / Lưu ý hồ sơ:\n"
                f"- [Lưu ý ngắn gọn]"
            )

        messages.append({"role": "user", "content": user_content})

        # Xác định danh sách provider cần thử theo thứ tự ưu tiên (Primary -> Fallback)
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
                    "payload_extra": {},
                })
            else:
                logger.warning(
                    "DeepSeek provider được cấu hình nhưng thiếu DEEPSEEK_API_KEY. Tự động chuyển thẳng sang NVIDIA NIM."
                )

            # Fallback sang NVIDIA NIM nếu DeepSeek không có key hoặc gọi gặp lỗi
            if self.settings.nvidia_api_key:
                providers_to_try.append({
                    "provider": "NVIDIA NIM",
                    "url": f"{self.settings.nvidia_base_url}/v1/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.nim_model_agent,
                    "payload_extra": {"top_p": self.settings.nim_top_p},
                })
            else:
                logger.debug("NVIDIA_API_KEY chưa cấu hình; phương án fallback NIM không khả dụng")
        else:
            # NVIDIA NIM là primary
            if self.settings.nvidia_api_key:
                providers_to_try.append({
                    "provider": "NVIDIA NIM",
                    "url": f"{self.settings.nvidia_base_url}/v1/chat/completions",
                    "headers": {
                        "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                        "Content-Type": "application/json",
                    },
                    "model": self.settings.nim_model_agent,
                    "payload_extra": {"top_p": self.settings.nim_top_p},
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
                    "payload_extra": {},
                })

        for p_idx, p_config in enumerate(providers_to_try):
            provider = p_config["provider"]
            url = p_config["url"]
            headers = p_config["headers"]
            model_name = p_config["model"]

            payload = {
                "model": model_name,
                "messages": messages,
                "temperature": self.settings.chatbot_temperature,
                "max_tokens": 1024,
                "stream": False,
                **p_config.get("payload_extra", {}),
            }

            logger.info("👉 [Chatbot LLM Call] Provider: %s | Model: %s | URL: %s", provider, model_name, url)

            try:
                with self.langfuse.start_as_current_observation(
                    as_type="generation",
                    name="chatbot-generation",
                    model=model_name,
                    input={
                        "query": query,
                        "provider": provider,
                        "messages": messages,
                    },
                ) as generation:
                    async with httpx.AsyncClient(timeout=45.0) as client:
                        resp = await client.post(
                            url,
                            headers=headers,
                            json=payload,
                        )

                    if resp.status_code == 200:
                        data = resp.json()
                        choices = data.get("choices", [])

                        if choices:
                            content = choices[0].get("message", {}).get("content")
                            if content:
                                actual_model = data.get("model", model_name)
                                usage = data.get("usage", {})

                                generation.update(
                                    output=content,
                                    model=actual_model,
                                    usage_details={
                                        "input": usage.get("prompt_tokens", 0),
                                        "output": usage.get("completion_tokens", 0),
                                        "total": usage.get("total_tokens", 0),
                                    },
                                )
                                return content.strip(), actual_model

                            generation.update(
                                level="WARNING",
                                status_message="empty content",
                            )
                            logger.warning("[%s] API trả về status 200 nhưng nội dung trống", provider)
                    else:
                        err_text = resp.text[:200]
                        if resp.status_code == 429:
                            status_msg = f"HTTP 429 (Rate Limit): Kích hoạt fallback sang NIM ngay lập tức - {err_text}"
                            logger.warning(
                                "🚨 [%s] Gặp mã lỗi HTTP 429 (Rate Limit / Quá tải). "
                                "Kích hoạt fallback sang NVIDIA NIM ngay lập tức!",
                                provider,
                            )
                        elif resp.status_code in IMMEDIATE_FALLBACK_HTTP_STATUS_CODES:
                            status_msg = f"HTTP {resp.status_code} (Fallback trigger): {err_text}"
                            logger.warning(
                                "⚠️ [%s] Gặp mã lỗi HTTP %d nằm trong danh sách kích hoạt fallback sang NIM ngay lập tức: %s",
                                provider,
                                resp.status_code,
                                err_text,
                            )
                        else:
                            status_msg = f"HTTP {resp.status_code}: {err_text}"
                            logger.warning(
                                "[%s] API gọi thất bại (status code: %d): %s",
                                provider,
                                resp.status_code,
                                err_text,
                            )
                        generation.update(
                            level="ERROR",
                            status_message=status_msg,
                        )

            except Exception as exc:
                logger.warning("[%s] Lỗi khi gọi API (%s): %s", provider, type(exc).__name__, exc)

            # Nếu còn provider fallback tiếp theo, ghi log cảnh báo chuyển đổi
            if p_idx + 1 < len(providers_to_try):
                next_p = providers_to_try[p_idx + 1]
                logger.warning(
                    "⚠️ Model %s (%s) bị lỗi hoặc không khả dụng. Tự động chuyển sang fallback model %s (%s)...",
                    model_name,
                    provider,
                    next_p["model"],
                    next_p["provider"],
                )

        logger.info("Tất cả LLM provider đã thử đều lỗi hoặc không khả dụng, sử dụng câu trả lời fallback cục bộ")
        return (
            self._generate_fallback_answer(
                query=query,
                scored_chunks=scored_chunks or [],
                sub_queries=sub_queries,
            ),
            "local_fallback",
        )

    def _generate_fallback_answer(
        self,
        query: str,
        scored_chunks: list[ScoredChunk],
        sub_queries: list[str] | None = None,
    ) -> str:
        """Deterministic grounded answer conforming strictly to driver-facing format."""
        if sub_queries and len(sub_queries) > 1:
            sections = []
            for idx, sq in enumerate(sub_queries[:2], 1):
                sq_clean = sq.strip(" ?")
                sq_words = set(re.findall(r"\w+", sq_clean.casefold()))

                # Find chunks matching this sub-query
                matches: list[tuple[int, ScoredChunk]] = []
                for sc in scored_chunks:
                    text_words = set(re.findall(r"\w+", sc.chunk.text.casefold()))
                    title_words = set(re.findall(r"\w+", sc.chunk.metadata.get("title", "").casefold()))
                    clause_words = set(re.findall(r"\w+", sc.chunk.metadata.get("clause_id", "").casefold()))
                    overlap = len(sq_words & (text_words | title_words | clause_words))
                    matches.append((overlap, sc))
                matches.sort(key=lambda x: x[0], reverse=True)

                matched_sc = matches[0][1] if matches and matches[0][0] > 0 else (
                    scored_chunks[idx - 1] if idx - 1 < len(scored_chunks) else scored_chunks[0]
                )
                tag = (
                    matched_sc.chunk.metadata.get("citation_tag")
                    or f"([{matched_sc.chunk.metadata.get('clause_id')}] thuộc {matched_sc.chunk.metadata.get('policy_id')})"
                )

                sections.append(
                    f"🔹 {idx}. {sq_clean}?\n"
                    f"{matched_sc.chunk.text} {tag}."
                )

            body = "\n\n".join(sections)
            return (
                f"{body}\n\n"
                f"📌 Hướng dẫn thực hiện / Lưu ý hồ sơ:\n"
                f"1. Cờ nghi vấn chỉ dùng để tạo hồ sơ rà soát, chưa phải kết luận vi phạm của bạn.\n"
                f"2. Bạn có quyền gửi giải trình chi tiết và đính kèm bằng chứng (ví dụ: ảnh chụp màn hình ứng dụng lúc khách đổi điểm trả, biên nhận cứu hộ/sửa chữa hoặc phiếu kho).\n"
                f"3. Chuyên viên thẩm định sẽ trực tiếp đối soát chứng từ và phản hồi kết quả."
            )
        else:
            # Single query format
            unique_tags = []
            for sc in scored_chunks[:3]:
                t = sc.chunk.metadata.get("citation_tag") or f"([{sc.chunk.metadata.get('clause_id')}] thuộc {sc.chunk.metadata.get('policy_id')})"
                if t not in unique_tags:
                    unique_tags.append(t)
            tag_summary = ", ".join(unique_tags) or "[Quy chế hiện hành]"

            clauses_list = []
            for sc in scored_chunks[:3]:
                meta = sc.chunk.metadata
                clause_tag = meta.get("citation_tag") or f"([{meta.get('clause_id')}] thuộc {meta.get('policy_id')})"
                clauses_list.append(f"• {sc.chunk.text} {clause_tag}.")
            clauses_summary = "\n".join(clauses_list)

            return (
                f"Căn cứ theo quy định tại {tag_summary}, nội dung này được quy định cụ thể như sau:\n\n"
                f"{clauses_summary}\n\n"
                f"📌 Hướng dẫn thực hiện / Lưu ý hồ sơ:\n"
                f"1. Cờ nghi vấn chỉ dùng để tạo hồ sơ rà soát, chưa phải kết luận vi phạm của bạn.\n"
                f"2. Bạn có quyền gửi giải trình chi tiết và đính kèm bằng chứng xác minh.\n"
                f"3. Chuyên viên thẩm định sẽ trực tiếp đối soát chứng từ và phản hồi kết quả."
            )


__all__ = ["ChatbotGenerator", "CHATBOT_SYSTEM_PROMPT"]
