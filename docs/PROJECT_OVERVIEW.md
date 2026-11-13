# Tài liệu dự án: Trợ lý AI kiểm chứng & thẩm định giải trình tài xế

## 1. Tổng quan

Tài xế nhận một case bị gắn cờ, hỏi chatbot RAG để hiểu lý do, gửi giải trình (văn bản + 1–3 ảnh). AI judge đưa ra đánh giá **tham khảo (advisory)**, và **reviewer là người quyết định cuối cùng**.

- Pilot use case: `DEMO_TRIP_ROUTE_REVIEW` (rà soát lộ trình / thay đổi điểm trả).
- Vai trò: `DRIVER` (chỉ thấy case của mình) và `REVIEWER`.
- Toàn bộ dữ liệu trong `data/` là dữ liệu tổng hợp (`DEMO_*`).
- Tài liệu, prompt, giao diện và thông báo lỗi dùng tiếng Việt.
- Nguồn thiết kế: [workflow.md](workflow.md) (spec mục tiêu), [../plan.md](../plan.md) (KPI, bất biến). `README.md` / `START_HERE.md` mô tả starter kit cũ, một phần đã lỗi thời.

## 2. Kiến trúc

| Lớp | Công nghệ / thành phần | Ghi chú |
|---|---|---|
| Backend | FastAPI, entrypoint `backend/api.py` | `backend/main.py` chỉ re-export; `backend/server.py` là server cũ theo `docs/openapi.json` (api.py vẫn phục vụ các route legacy) |
| DB | SQLAlchemy, mặc định `sqlite:///./data/app.db` | Tạo bảng và seed case/user lúc khởi động |
| Frontend | Next.js 14 (App Router) + Tailwind, `web/driver-app` | `app/page.tsx` chuyển tab giữa các `components/*View.tsx` |
| LLM | DeepSeek ↔ NVIDIA NIM | Qua `backend/chatbot_rag/llm_common.py`, tự fallback khi 429/5xx/lỗi auth, tùy chọn Langfuse |
| Schemas | `schemas/*.py` (pydantic) + `schemas/*.schema.json` | Đổi contract phải sửa cả hai |

Cấu hình: `backend/config.py` (`Settings`, pydantic-settings, đọc `.env`, truy cập qua `get_settings()`). Mặc định `data_dir=./data/synthetic_100`.

Frontend: `next.config.mjs` rewrite `/api`, `/cases`, `/analyses`, `/chatbot` sang backend `127.0.0.1:8001`. Riêng SSE chat đi qua route Node `app/api/chat/stream` vì rewrite làm đệm (buffer) luồng.

Auth: cookie session (`backend/auth.py`); user được seed từ dữ liệu tổng hợp chỉ khi đặt `DEMO_USER_PASSWORD`. Chat và login có rate limiter trong bộ nhớ.

## 3. Luồng thẩm định giải trình

Hàm `_run_ai_assessment` trong `backend/api.py`:

1. `backend/loaders/` đọc JSONL/CSV; `CaseAssembler` ghép case + trip + GPS + events + explanations + evidence.
2. `backend/ocr` (`build_adapter`: `mock | parse | vlm | fallback`) trích xuất nội dung ảnh.
3. `PolicyRetriever` (`backend/rag`) lấy điều khoản chính sách đã `APPROVED`, lọc theo tenant / market / use_case và ngày hiệu lực.
4. `JudgeAdapter.evaluate()` (`backend/judge`):
   - Trước hết áp **luật xác định** (`_deterministic_outcome`): sự kiện `SYSTEM_VERIFIED` khớp / mâu thuẫn lý do gắn cờ; lệch điểm trả ≥ 0,85 km.
   - Chỉ ca mơ hồ mới giao cho VLM.
   - Không có API key → trả `INSUFFICIENT_EVIDENCE` (thận trọng).
5. `suggestion_to_assessment` → `AssessmentSchema`. `backend/baseline.py` là baseline luật còn dùng làm fallback.
6. Reviewer duyệt: nhận dự thảo, chỉnh hoặc quyết định.

Nhãn kết quả đánh giá **lời giải trình**, không đánh giá việc vi phạm:

| Nhãn | Ý nghĩa |
|---|---|
| `SUPPORTED` | Bằng chứng ủng hộ lời giải trình |
| `CONTRADICTED` | Bằng chứng mâu thuẫn lời giải trình |
| `INSUFFICIENT_EVIDENCE` | Thiếu bằng chứng, hệ thống từ chối kết luận |

## 4. Chatbot RAG

Stream qua SSE tại `POST /api/chat/stream` (`backend/chatbot_rag/pipeline.py`):

1. Kiểm tra guardrail / lời chào.
2. `QueryDecomposer`: viết lại câu hỏi theo ngữ cảnh nhiều lượt, tách câu hỏi ghép.
3. `ChatbotRetriever`: tìm kiếm lai trên `PolicyVectorRepository` (in-memory).
4. `deduplicator` loại trùng.
5. `ChatbotReranker` với ngưỡng tin cậy `RAG_NO_ANSWER_THRESHOLD` (dưới ngưỡng → không trả lời).
6. `ChatbotGenerator` sinh câu trả lời kèm trích dẫn điều khoản.
7. Lưu phiên qua `ChatRepository`.

`CaseFAQEngine` (`suggester`) cung cấp gợi ý cho `/api/chat/suggestions`. Tham số chi tiết: [chatbot_tham_so.md](chatbot_tham_so.md).

## 5. Cài đặt, chạy, kiểm thử

Python 3.11, venv `.venv`. Chạy mọi lệnh từ thư mục gốc repo (module import dạng `backend.*`, `schemas.*`, `scripts.*`).

```bash
pip install -r requirements.txt
cp .env.example .env            # điền key; test/mock chạy được không cần key

python -m backend.api           # backend 127.0.0.1:8001
cd web/driver-app && npm install && npm run dev    # frontend :3000
cd web/driver-app && npm run lint && npm run build
```

```bash
python -m pytest tests -v
python -m pytest tests/test_full_module.py -v      # golden cases qua toàn pipeline
python scripts/evaluate_full_workflow.py synthetic_100 fallback   # accuracy/F1/citation so với gold_labels
python scripts/evaluate_ragas.py                   # đánh giá RAGAS cho chatbot
python scripts/chat_cli.py [--case DEMO_C001] [--query "..."]
python scripts/verify_package.py                   # kiểm tra toàn vẹn dữ liệu
```

Test không gọi mạng thật: HTTP được mock bằng `respx` (ví dụ `tests/test_llm_fallback.py`).

## 6. KPI nghiệm thu (theo plan.md)

| Chỉ số | Mục tiêu |
|---|---|
| Hồ sơ kiểm thử có nhãn | ≥ 100 |
| Đồng thuận nhãn AI – chuyên viên | ≥ 85% |
| Tỷ lệ chấp thuận dự thảo (ACCEPT/EDIT nhẹ) | ≥ 70% |
| Độ bao phủ trích dẫn | 100% |
| Giảm thời gian xử lý trung vị | ≥ 30% |
| Tỷ lệ trùng lặp gửi lại (`Idempotency-Key`) | 0% |

## 7. Bất biến nghiệp vụ và an toàn (không được phá vỡ)

- AI chỉ soạn thảo: `human_approval_required` luôn `true`; không tự phạt, khóa tài khoản hay kết luận gian lận.
- Mọi fact / conflict / claim phải có `source_refs`; thiếu bằng chứng → `INSUFFICIENT_EVIDENCE`.
- GPS thiếu/thưa, không có ảnh, OCR `UNREADABLE` không bao giờ là bằng chứng gian lận.
- Sự kiện `DRIVER_ASSERTED` chỉ là lời khai; chỉ `SYSTEM_VERIFIED` được tính là bằng chứng độc lập.
- Giải trình được lưu theo phiên bản (chỉ thêm, không ghi đè); bằng chứng của case khác bị từ chối.
- Không ghi log API key, header Authorization, connection string hay URL có token.
