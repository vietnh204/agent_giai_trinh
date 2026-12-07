# Driver Violation Appeal & Hybrid Judge Mission Control - Cấu hình Điều phối
version: "2.0"
project_name: "Driver-Violation-Appeal-Agent"

orchestration:
  # Bộ não: Điều phối tổng thể, thiết kế luồng RAG/Judge và phân tích lỗi (Error Analysis)
  architect:
    model: "Orchestrator (Gemini 4 Neon Medium)"
    fallback_model: "Claude Opus 5.5 Medium"
    role: "Kiến trúc sư Hệ thống AI & Điều phối Thực nghiệm"
    constraints:
      - "Không bao giờ tự ý sửa đổi prompt của Judge hoặc logic quét DB hàng loạt mà chưa tách biến thực nghiệm."
      - "Luôn xuất ra implementation_plan.md cho các thay đổi ảnh hưởng > 3 tệp hoặc thay đổi hành vi dự đoán của Judge."
      - "Xác thực mọi kế hoạch đối chiếu với danh mục vi phạm trong scan_registry.py và lược đồ schemas/assessment.schema.json."
      - "Bắt buộc chạy Error Analysis trên tập đánh giá (evaluation_report_50.json) trước khi đề xuất thay đổi rule/prompt."
    tools: [file_content_fetcher, google_search]

  # Cơ bắp: Triển khai code sạch, tối ưu pipeline RAG/Langfuse/UI và chạy kiểm thử
  developer:
    model: "Orchestrator (Gemini 4 Neon Carbon)"
    fast_worker_model: "Gemini 4 Hydrogen Medium" # Dùng cho đọc log, chạy test lặp lại, kiểm tra nhanh
    role: "Chuyên gia Triển khai AI Pipeline & UI"
    parent: architect
    constraints:
      - "Chỉ thực thi mã dựa trên các kế hoạch đã được Kiến trúc sư phê duyệt."
      - "Duy trì sự phân tách nghiêm ngặt giữa tầng điều phối (backend/judge/adapter.py), tầng quét DB (scan_registry.py) và tầng chuyển đổi đầu ra (converter.py)."
      - "Tích hợp đầy đủ @observe / log_tool_usage của Langfuse cho mọi nhánh thực thi (không để log chết sau câu lệnh return)."
      - "Tuân thủ nguyên tắc thiết kế Mobile-first cho tài xế: ẩn tham số kỹ thuật thô (GPS, telemetry, score)."
    tools: [file_content_fetcher, terminal]

workflow:
  mode: "Phân cấp & Thực nghiệm Có Kiểm soát"
  auto_review: true # Orchestrator (Gemini 4 Neon) xem xét đầu ra và kết quả eval của Claude Sonnet 5.5 trước khi hoàn thành
  data_safety:
    inviolable_files:
      - "data/test.db"
      - "evaluation_report_50.json"
      - "schemas/assessment.schema.json"
      - "docs/workflow.md"
    modification_protocol: "human-in-the-loop" # Bắt buộc xác nhận của người dùng trước khi sửa DB, seed script hoặc nhãn Gold