"""Interactive Terminal CLI for Driver Chatbot RAG (backend/chatbot_rag).

Allows interacting with the Two-Stage RAG Chatbot directly from the command line.

Usage:
  # Chế độ tương tác liên tục (mặc định dùng data/synthetic_100):
  python scripts/chat_cli.py

  # Gắn với một hồ sơ vi phạm cụ thể:
  python scripts/chat_cli.py --case DEMO_C001

  # Chạy câu hỏi đơn lẻ (one-shot query):
  python scripts/chat_cli.py --query "Tại sao chuyến đi của tôi bị cờ vi phạm?"

  # Chạy với dataset khác (ví dụ: data/synthetic):
  python scripts/chat_cli.py --data-dir ./data/synthetic
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

# Cấu hình UTF-8 cho Windows Terminal
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Đảm bảo import được backend và schemas từ thư mục gốc
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import Settings, get_settings
from backend.chatbot_rag import CaseFAQEngine, ChatbotRAGPipeline
from backend.loaders.case_loader import CaseLoader
from schemas.chatbot import (
    ChatMessage,
    ChatbotQueryRequest,
    ChatbotResponse,
    ChatbotStreamChunkType,
    MessageRole,
)


# ANSI Color Codes cho giao diện Terminal đẹp mắt
RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[32m"
CYAN = "\033[36m"
YELLOW = "\033[33m"
MAGENTA = "\033[35m"
RED = "\033[31m"
GRAY = "\033[90m"


def print_banner(case_info: dict | None, offline: bool, data_dir: Path, faq_engine: CaseFAQEngine) -> None:
    print(f"\n{CYAN}{BOLD}===================================================================={RESET}")
    print(f"{CYAN}{BOLD}   TRỢ LÝ AI HỖ TRỢ TÀI XẾ KHÁNG NGHỊ & TƯ VẤN CHÍNH SÁCH (RAG)      {RESET}")
    print(f"{CYAN}{BOLD}===================================================================={RESET}")
    if offline:
        mode_text = f"{YELLOW}[CHẾ ĐỘ OFFLINE LOCAL]{RESET}"
    else:
        s = get_settings()
        prov = s.llm_provider.upper()
        mode_text = f"{GREEN}[CHẾ ĐỘ {prov} CLOUD LLM (AUTO-FALLBACK NIM)]{RESET}"
    print(f"Trạng thái kết nối : {mode_text}")
    print(f"Cơ sở dữ liệu RAG  : {BOLD}{data_dir}{RESET}")
    if case_info:
        print(f"Hồ sơ đang chọn    : {BOLD}{case_info.get('case_id')}{RESET} (Tài xế: {case_info.get('driver_ref')})")
        print(f"Lý do gắn cờ      : {YELLOW}{case_info.get('flag_reason')}{RESET}")
        print(f"Phạm vi áp dụng   : Tenant={case_info.get('tenant_id')}, Market={case_info.get('market')}")
    else:
        print(f"Hồ sơ mặc định     : DEMO_TENANT / Thị trường VN / Lộ trình đổi điểm trả")

    # Hiển thị Top 5 câu hỏi thường gặp nhất từ 100 test case
    top_5_questions = faq_engine.get_top_frequent_questions(top_k=5)
    print(f"\n{YELLOW}{BOLD}🔥 TOP 5 CÂU HỎI HAY GẶP NHẤT TRONG 100 CA VI PHẠM THỰC TẾ:{RESET}")
    for idx, q in enumerate(top_5_questions, 1):
        print(f"  {CYAN}{idx}.{RESET} {q}")

    print(f"\n{GRAY}Gõ 'exit' hoặc 'quit' để thoát. Gõ 'history' để xem lại hội thoại.{RESET}")
    print(f"{CYAN}--------------------------------------------------------------------{RESET}\n")


def display_metadata(res: ChatbotResponse, debug: bool = False) -> None:
    # Hiển thị trích dẫn căn cứ quy định
    if res.citations:
        print(f"\n{MAGENTA}{BOLD}[CĂN CỨ ĐIỀU KHOẢN TRÍCH DẪN] ({len(res.citations)} điều khoản):{RESET}")
        for idx, cit in enumerate(res.citations, 1):
            print(f"  {BOLD}{idx}. [{cit.clause_id}] {cit.policy_id}{RESET}")
            print(f"     {GRAY}\"{cit.text}\"{RESET}")
            print(f"     Nguồn: {CYAN}{cit.source_ref}{RESET}")

    # Gợi ý động (Top câu hỏi thường gặp & hành động theo ngữ cảnh từ 100 cases)
    if res.suggested_actions:
        print(f"\n{YELLOW}{BOLD}[GỢI Ý CÂU HỎI TIẾP THEO & HƯỚNG DẪN HỒ SƠ]:{RESET}")
        for act in res.suggested_actions:
            print(f"  • {act}")


def display_response(res: ChatbotResponse, debug: bool = False) -> None:
    print(f"\n{GREEN}{BOLD}[TRỢ LÝ AI]:{RESET}")
    print(f"{res.answer}\n")
    display_metadata(res, debug=debug)



async def interactive_chat(case_id: str | None, offline: bool, data_dir: str | None = None, debug: bool = False) -> None:
    # 1. Nạp cấu hình
    settings = get_settings()
    if offline:
        settings.nvidia_api_key = ""
        settings.deepseek_api_key = ""
    if data_dir:
        settings.data_dir = Path(data_dir)

    # 2. Nạp case nếu được chỉ định
    case_info = None
    tenant_id = "DEMO_TENANT"
    market = "VN"
    use_case_code = "DEMO_TRIP_ROUTE_REVIEW"

    if case_id:
        try:
            loader = CaseLoader(data_dir=settings.data_dir)
            case_info = loader.load(case_id, data_dir=settings.data_dir)
            tenant_id = case_info.get("tenant_id", tenant_id)
            market = case_info.get("market", market)
            use_case_code = case_info.get("use_case_code", use_case_code)
        except Exception as e:
            print(f"{RED}Không thể tải hồ sơ {case_id}: {e}{RESET}")
            return

    # 3. Khởi tạo pipeline & FAQ engine
    faq_engine = CaseFAQEngine(settings=settings, data_dir=settings.data_dir)
    pipeline = ChatbotRAGPipeline(settings=settings)
    history: list[ChatMessage] = []

    print_banner(case_info, offline, settings.data_dir, faq_engine)
    print(f"\n{GREEN}{BOLD}[TRỢ LÝ AI]:{RESET} Chào bạn. Tôi là Manucian AI chuyên trách hỗ trợ giải trình cờ vi phạm và giải đáp chính sách, quy chế chuyến đi dành cho đối tác tài xế.")
    print(f"{GRAY}Gõ 'exit' hoặc 'quit' để thoát. Gõ 'history' để xem lại lịch sử.{RESET}\n")

    # 4. Vòng lặp đàm thoại
    while True:
        try:
            query = input(f"{BOLD}[TÀI XẾ]:{RESET} ").strip()
            if not query:
                continue

            if query.lower() in {"exit", "quit", "q"}:
                print(f"{CYAN}Tạm biệt! Chúc bạn vạn dặm bình an.{RESET}")
                break

            if query.lower() == "history":
                print(f"\n{BOLD}LỊCH SỬ HỘI THOẠI ({len(history)} lượt):{RESET}")
                for h in history:
                    print(f"  [{h.role.value.upper()}]: {h.content}")
                print()
                continue

            # Xây dựng request
            request = ChatbotQueryRequest(
                message=query,
                case_id=case_id,
                driver_ref=case_info.get("driver_ref") if case_info else None,
                tenant_id=tenant_id,
                market=market,
                use_case_code=use_case_code,
                history=history,
            )

            print(f"{GRAY}Đang tra cứu cơ sở chính sách và xử lý...{RESET}", end="\r")
            print(f"\n{GREEN}{BOLD}[TRỢ LÝ AI]:{RESET} ", end="", flush=True)

            final_response = None
            async for chunk in pipeline.answer_query_stream(request, case_info=case_info):
                if chunk.type == ChatbotStreamChunkType.TOKEN:
                    print(chunk.token, end="", flush=True)
                elif chunk.type == ChatbotStreamChunkType.DONE:
                    final_response = chunk.response

            print()

            if final_response:
                display_metadata(final_response, debug=debug)
                # Cập nhật lịch sử đàm thoại
                history.append(ChatMessage(role=MessageRole.USER, content=query))
                history.append(ChatMessage(role=MessageRole.ASSISTANT, content=final_response.answer))

        except (KeyboardInterrupt, EOFError):
            print(f"\n{CYAN}Đã ngắt phiên chat.{RESET}")
            break
        except Exception as exc:
            print(f"\n{RED}Lỗi xảy ra trong quá trình xử lý: {exc}{RESET}\n")


async def single_query(query: str, case_id: str | None, offline: bool, data_dir: str | None = None, debug: bool = False) -> None:
    settings = get_settings()
    if offline:
        settings.nvidia_api_key = ""
        settings.deepseek_api_key = ""
    if data_dir:
        settings.data_dir = Path(data_dir)

    case_info = None
    tenant_id = "DEMO_TENANT"
    market = "VN"
    use_case_code = "DEMO_TRIP_ROUTE_REVIEW"

    if case_id:
        try:
            loader = CaseLoader(data_dir=settings.data_dir)
            case_info = loader.load(case_id, data_dir=settings.data_dir)
            tenant_id = case_info.get("tenant_id", tenant_id)
            market = case_info.get("market", market)
            use_case_code = case_info.get("use_case_code", use_case_code)
        except Exception:
            pass

    pipeline = ChatbotRAGPipeline(settings=settings)
    request = ChatbotQueryRequest(
        message=query,
        case_id=case_id,
        tenant_id=tenant_id,
        market=market,
        use_case_code=use_case_code,
    )
    print(f"\n{BOLD}[TÀI XẾ HỎI]:{RESET} {query}")
    print(f"{GRAY}Đang tra cứu cơ sở chính sách và xử lý...{RESET}", end="\r")
    print(f"\n{GREEN}{BOLD}[TRỢ LÝ AI]:{RESET} ", end="", flush=True)

    final_response = None
    async for chunk in pipeline.answer_query_stream(request, case_info=case_info):
        if chunk.type == ChatbotStreamChunkType.TOKEN:
            print(chunk.token, end="", flush=True)
        elif chunk.type == ChatbotStreamChunkType.DONE:
            final_response = chunk.response

    print()
    if final_response:
        display_metadata(final_response, debug=debug)


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy Chatbot RAG tư vấn chính sách cho tài xế.")
    parser.add_argument("--case", default=None, help="Mã hồ sơ cụ thể (ví dụ: DEMO_C001, DEMO_C004)")
    parser.add_argument("--query", "-q", default=None, help="Câu hỏi đơn lẻ (không vào vòng lặp interactive)")
    parser.add_argument("--offline", action="store_true", help="Chạy chế độ offline không gọi NIM API")
    parser.add_argument("--debug", action="store_true", help="Hiển thị thông số kỹ thuật nội bộ (score, grounded)")
    parser.add_argument("--data-dir", default="./data/synthetic_100", help="Đường dẫn thư mục dữ liệu (mặc định: ./data/synthetic_100)")
    args = parser.parse_args()

    if args.query:
        asyncio.run(single_query(args.query, args.case, args.offline, args.data_dir, debug=args.debug))
    else:
        asyncio.run(interactive_chat(args.case, args.offline, args.data_dir, debug=args.debug))


if __name__ == "__main__":
    main()
