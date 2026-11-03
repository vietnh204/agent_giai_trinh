# KẾ HOẠCH TRIỂN KHAI DỰ ÁN (PROJECT MASTER PLAN)
## Dự án: Trợ lý AI kiểm chứng và thẩm định giải trình tài xế (AI Driver Explanation Adjudication Assistant)
### Mapping danh mục: I.3.1.1, I.3.1.2 (liên quan I.1.7.4) — Nhóm Trust, An toàn & Phòng chống gian lận
### Pilot Code: DEMO_TRIP_ROUTE_REVIEW

---

### 1. TỔNG QUAN DỰ ÁN & MỤC TIÊU CHIẾN LƯỢC

* **Tên dự án:** Trợ lý AI kiểm chứng và thẩm định giải trình tài xế (AI Driver Explanation Adjudication Assistant).
* **Mã danh mục:** I.3.1.1 (Kiểm chứng bằng chứng và yêu cầu giải trình tài xế), I.3.1.2 (Đề xuất kết luận, mức truy thu và phê duyệt), liên quan I.1.7.4. Thuộc nhóm **Trust, An toàn & Phòng chống gian lận** *(chuyển từ mã cũ III.B.1 theo đúng chỉ dẫn của Mentor)*.
* **Thời gian thực hiện:** 5 tuần liên tục (50 ngày công).
* **Quy mô nhân sự:** 2 kỹ sư full-stack & AI phối hợp song hành.
* **Phạm vi Pilot (MVP):** 01 use case rà soát lộ trình/thay đổi điểm trả (`DEMO_TRIP_ROUTE_REVIEW`), có dữ liệu cuốc xe, hành trình GPS, chuỗi sự kiện hệ thống và chứng từ hình ảnh.
* **Người dùng thụ hưởng:**
  - *Tài xế:* Nhận yêu cầu giải trình, gửi lời khai và chứng từ minh họa qua giao diện Web nhúng trong Driver App (WebView).
  - *Chuyên viên vận hành (Reviewer/Specialist):* Tiếp nhận hồ sơ hợp nhất, đánh giá bằng chứng, đối chiếu quy định và duyệt dự thảo kết luận.
* **Mục tiêu cốt lõi:**
  - Tự động hóa khâu thu thập, trích xuất và đối chiếu dữ liệu giải trình với dữ liệu vận hành thực tế.
  - Hỗ trợ chuyên viên vận hành giảm thiểu thời gian tra cứu chính sách thủ công và soạn thảo văn bản kết luận.
  - Chuẩn hóa việc áp dụng quy chế thông qua RAG có đối chiếu chính xác phạm vi (tenant, market, use_case) và phiên bản thời gian hiệu lực.
* **Nguyên tắc bất biến (Critical Invariants):**
  1. *Human-in-the-loop (Bắt buộc người duyệt):* AI chỉ tạo dự thảo thẩm định (`draft`), luôn yêu cầu `human_approval_required: true`. Chuyên viên luôn là người quyết định cuối cùng.
  2. *Không tự ý áp chế tài trừng phạt:* Bản MVP tuyệt đối không tự động trừ tiền, không can thiệp ví, không tự động khóa tài khoản tài xế.
  3. *Fact-based & 100% Citation:* Mọi nhận định (`facts`, `conflicts`, `unverified_claims`) đều phải có trích dẫn nguồn cụ thể (`source_refs`). Nếu thiếu chứng cứ, hệ thống bắt buộc phải **từ chối kết luận (Abstain)** với nhãn `INSUFFICIENT_EVIDENCE`.
  4. *Dữ liệu thiếu không phải là bằng chứng vi phạm:* Việc mất tín hiệu GPS, GPS thưa, tài xế không có ảnh hoặc ảnh bị mờ (`UNREADABLE`) **không được tự động suy diễn thành hành vi gian lận**.
  5. *Phân biệt Claim và Fact:* Lời khai của tài xế chỉ là phát biểu chưa xác thực (`unverified_claims`), không được coi là bằng chứng độc lập.
  6. *Audit Trail & Concurrency:* Lưu vết toàn diện lịch sử thay đổi; áp dụng Optimistic Locking (`expected_case_version`) chống ghi đè dữ liệu đồng thời.

---

### 2. BỘ CHỈ SỐ KPI & TIÊU CHÍ NGHIỆM THU ĐỊNH LƯỢNG

Dự án được đo lường và nghiệm thu dựa trên bộ 6 chỉ số định lượng bắt buộc:

| STT | Chỉ số đo lường (KPI) | Mục tiêu | Phương pháp đo lường & Đánh giá |
|:---:|---|:---:|---|
| 1 | **Tập hồ sơ kiểm thử có nhãn** | $\ge 100$ hồ sơ | Bộ dữ liệu thực tế ẩn danh gán nhãn chuẩn hóa từ chuyên viên nghiệp vụ (`gold_labels`). |
| 2 | **Độ đồng thuận phân loại nhãn** | $\ge 85\%$ | Tỷ lệ nhãn AI đề xuất (`SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT_EVIDENCE`) trùng khớp với Chuyên viên. |
| 3 | **Tỷ lệ chấp thuận dự thảo (Draft Acceptance)** | $\ge 70\%$ | Tỷ lệ dự thảo được chuyên viên duyệt giữ nguyên (`ACCEPT_DRAFT`) hoặc chỉ chỉnh sửa câu chữ nhỏ (`EDIT_DRAFT`). |
| 4 | **Độ bao phủ trích dẫn (Citation Coverage)** | $100\%$ | Toàn bộ nhận định phải có `source_refs` hợp lệ hoặc nằm trong danh sách `missing_information`. |
| 5 | **Giảm thời gian xử lý trung vị** | $\ge 30\%$ | So sánh thời gian xử lý hồ sơ trung vị trước và sau khi có trợ lý AI hỗ trợ. |
| 6 | **Tỷ lệ trùng lặp gửi lại (Duplicate Rate)** | $0\%$ | Đảm bảo cơ chế `Idempotency-Key` ngăn chặn hoàn toàn việc tạo hồ sơ duplicate khi tài xế gửi lặp. |

*Công thức tính toán đo lường:*
* $\text{Đồng thuận phân loại} = \frac{\text{Số hồ sơ AI và chuyên viên cùng nhãn}}{\text{Tổng số hồ sơ kiểm thử}} \ge 85\%$
* $\text{Tỷ lệ chấp nhận dự thảo} = \frac{\text{Số dự thảo ACCEPT\_DRAFT} + \text{Số dự thảo EDIT\_DRAFT sửa nhẹ}}{\text{Tổng số dự thảo do AI tạo}} \ge 70\%$
* $\text{Tỷ lệ giảm thời gian} = \frac{\text{Thời gian trung vị cũ} - \text{Thời gian trung vị có AI}}{\text{Thời gian trung vị cũ}} \ge 30\%$

---

### 3. PHÂN CÔNG TRÁCH NHIỆM (TEAM ALLOCATION & RACI)

Dự án gồm 2 thành viên phụ trách song song các mảng sản phẩm và AI:

#### Thành viên 1: Phụ trách Phân hệ Tài xế & AI Kiểm chứng (Driver Web, Mobile Bridge & CV/OCR)
* **Phần Sản phẩm (Product / Driver Web & Mobile Host):**
  - Xây dựng giao diện Web cho tài xế tối ưu hiển thị trong WebView di động.
  - Hiện thực giao thức **JavaScript Bridge (`mobile-host/bridge_contract.json`)**: xử lý các message envelope `GET_CONTEXT`, `PICK_EVIDENCE`, `SUBMISSION_COMPLETED`, `CLOSE_SCREEN`.
  - Phối hợp flow chọn ảnh: Native App host chọn ảnh và upload lên backend trả về `evidence_id`, WebView nhận `evidence_id` gắn vào form giải trình (tránh đẩy base64 nặng qua bridge).
  - Tích hợp header `Idempotency-Key` ngăn chặn gửi trùng lặp giải trình khi tài xế bấm gửi nhiều lần hoặc mạng chập chờn.
* **Phần AI (CV/OCR & Verification Engine):**
  - Xây dựng OCR Adapter nhận `evidence_id`, bóc tách thông tin, trả về `status` (`OK`, `UNREADABLE`, `ERROR`), `fields`, `bounding_boxes`, `source_ref`. Xử lý ảnh mờ/nhiễu thành `UNREADABLE`.
  - Xây dựng Verification Logic: đối chiếu lời giải trình của tài xế với cuốc xe (`Trip`), định vị (`GPS`) và các sự kiện hệ thống độc lập (`Events`).
  - Phân loại rõ ràng: lời khai tài xế (`unverified_claims`), dữ liệu khách quan (`facts`) và điểm mâu thuẫn (`conflicts`).

#### Thành viên 2: Phụ trách Phân hệ Chuyên viên & AI Đề xuất Kết luận (Specialist Portal, RAG & Decisioning)
* **Phần Sản phẩm (Portal / Reviewer Workflow & Backend API):**
  - Dựng Backend RESTful API theo đặc tả chuẩn [`docs/openapi.json`](file:///c:/Users/vietnh52/agent_giai_trinh/docs/openapi.json).
  - Xây dựng cơ chế xử lý Job bất đồng bộ (Async Worker): `POST /cases/{id}/analyses` $\rightarrow$ `GET /analyses/{analysis_id}`.
  - Xây dựng Specialist Web Portal: màn hình hợp nhất hồ sơ (thông tin cuốc xe, GPS, OCR ảnh, phân tích AI, quy định trích dẫn).
  - Quản lý vòng đời trạng thái hồ sơ (`Case Lifecycle`) và cơ chế Optimistic Locking (`expected_case_version`) chống xung đột ghi đè.
  - Xây dựng luồng phê duyệt của chuyên viên: `ACCEPT_DRAFT`, `EDIT_DRAFT`, `REQUEST_MORE_INFORMATION` và Audit Trail lưu vết toàn diện.
* **Phần AI (Policy RAG & Decisioning Engine):**
  - Xây dựng hệ thống RAG tìm kiếm chính sách có bộ lọc phạm vi nghiêm ngặt: `tenant_id`, `market`, `use_case_code` và thời gian hiệu lực (`effective_from` $\le$ `occurred_at` $<$ `effective_to`).
  - Xây dựng Decisioning Pipeline sinh dự thảo đánh giá theo đúng 3 nhãn chuẩn: `SUPPORTED`, `CONTRADICTED`, `INSUFFICIENT_EVIDENCE`.
  - Bảo đảm đầu ra JSON tuân thủ 100% [`schemas/assessment.schema.json`](file:///c:/Users/vietnh52/agent_giai_trinh/schemas/assessment.schema.json).
  - Thiết kế bộ test tự động đánh giá chất lượng RAG trên `rag_eval.jsonl` và bộ phân loại trên `gold_labels.jsonl`.

#### Trách nhiệm chung:
* Đảm bảo tính toàn vẹn hệ thống (`verify_package.py`), kiểm thử an toàn (chống Prompt Injection từ nội dung không tin cậy của tài xế), và tài liệu hóa bàn giao.

---

### 4. PHẠM VI DỰ ÁN & QUẢN LÝ PHỤ THUỘC

#### 4.1. Trong phạm vi (In-Scope MVP)
* Triển khai hoàn chỉnh 01 use case pilot `DEMO_TRIP_ROUTE_REVIEW` (rà soát đổi điểm trả/lộ trình).
* Web tài xế (nhúng WebView) giao tiếp qua JavaScript Bridge Contract chuẩn với app host mẫu.
* Web Portal chuyên viên thẩm định hồ sơ với giao diện hợp nhất đa nguồn dữ liệu.
* Backend API xử lý bất đồng bộ theo OpenAPI 3.1.0 (`docs/openapi.json`).
* Module OCR adapter bóc tách chứng từ ảnh, phân loại ảnh đọc được (`OK`) và ảnh mờ (`UNREADABLE`).
* RAG truy xuất chính sách theo đúng scope và phiên bản thời gian hiệu lực; cơ chế Abstention (từ chối kết luận) khi thiếu bằng chứng.
* Đề xuất 3 nhóm nhãn thẩm định chuẩn hóa:
  - `SUPPORTED`: Có sự kiện độc lập đã xác minh phù hợp với giải trình.
  - `CONTRADICTED`: Có sự kiện độc lập đã xác minh mâu thuẫn với giải trình.
  - `INSUFFICIENT_EVIDENCE`: Thiếu căn cứ độc lập, có nguồn xung đột chưa phân xử, hoặc không có policy áp dụng.
* Đề xuất 2 nhóm hành động khuyến nghị (`recommended_action`): `REQUEST_MORE_INFORMATION` hoặc `HUMAN_REVIEW`.
* Chuyên viên có 3 lựa chọn quyết định (`decision`): `ACCEPT_DRAFT`, `EDIT_DRAFT`, `REQUEST_MORE_INFORMATION`.

#### 4.2. Ngoài phạm vi (Out-of-Scope MVP)
* Không tích hợp trực tiếp vào hệ thống Core Driver App Production (dùng mock app host / web harness).
* Không tự động trừ tiền trong ví, không tự động khóa tài khoản tài xế.
* Không đưa claim của tài xế thành fact độc lập.
* Không fine-tune mô hình nền tảng riêng; sử dụng LLM sẵn có kết hợp Few-shot Prompting, RAG và Structured Output.
* Chưa hỗ trợ đa tenant/đa use case phức tạp ngoài use case pilot.

#### 4.3. Các yếu tố phụ thuộc cốt lõi
1. Use case pilot và quy định nghiệp vụ được phê duyệt trong Tuần 1.
2. Bộ văn bản chính sách có đánh số phiên bản và ngày hiệu lực rõ ràng.
3. Tối thiểu 100 hồ sơ lịch sử đã có kết luận chuyên viên được ẩn danh hóa dữ liệu trước Tuần 3.
4. Chuyên viên nghiệp vụ làm trọng tài phân xử đối với các hồ sơ phát sinh tranh chấp hoặc nhãn không thống nhất.

---

### 5. KẾ HOẠCH TRIỂN KHAI CHI TIẾT 5 TUẦN (ROADMAP & MILESTONES)

```
[Tuần 1: Contract & Baseline] ──► [Tuần 2: Core Services v1] ──► [Tuần 3: Tích hợp E2E]
                                                                        │
[Nghiệm thu & Bàn giao: Tuần 5] ◄── [Tuần 4: Benchmark & Hardening] ◄───┘
```

#### Tuần 1: Thống nhất Contract, Xác thực Baseline & Xây dựng Mock
* **Mục tiêu:** Nắm vững Starter Kit, xác thực toàn bộ schema/API contract và dựng môi trường mock hoạt động được.
* **Nhiệm vụ cụ thể:**
  - Chạy và vượt qua toàn bộ các bài kiểm tra starter: `verify_package.py`, `run_demo.py`, `evaluate_baseline.py`, `tests/test_starter.py`.
  - Khảo sát các ca mẫu đặc thù: `DEMO_C001` (thiếu bằng chứng), `DEMO_C002` (xác nhận), `DEMO_C003` (phủ nhận), `DEMO_C004` (mất GPS), `DEMO_C007` (ảnh mờ), `DEMO_C010` (prompt injection), `DEMO_C013` (sai policy scope).
  - Thống nhất các câu hỏi nghiệp vụ trong [`docs/MENTOR_CHECKLIST.md`](file:///c:/Users/vietnh52/agent_giai_trinh/docs/MENTOR_CHECKLIST.md) với Mentor.
  - Khóa hợp đồng JSON Schema ([`schemas/assessment.schema.json`](file:///c:/Users/vietnh52/agent_giai_trinh/schemas/assessment.schema.json)), OpenAPI ([`docs/openapi.json`](file:///c:/Users/vietnh52/agent_giai_trinh/docs/openapi.json)) và Bridge Contract ([`mobile-host/bridge_contract.json`](file:///c:/Users/vietnh52/agent_giai_trinh/mobile-host/bridge_contract.json)).
* **Đầu ra mốc Tuần 1 (Milestone 1):**
  - Tài liệu kỹ thuật thống nhất, mock API server chạy được theo OpenAPI 3.1.0.
  - Vượt qua 100% unit tests baseline hiện hữu.

#### Tuần 2: Phát triển Chức năng Cốt lõi & Hai AI Service v1
* **Mục tiêu:** Xây dựng độc lập Backend API, UI tài xế/chuyên viên và các adapter AI phiên bản 1.
* **Nhiệm vụ cụ thể:**
  - **Thành viên 1:**
    - Xây dựng Web tài xế kết nối JSBridge (mock envelope `GET_CONTEXT`, `PICK_EVIDENCE`, `SUBMISSION_COMPLETED`, `CLOSE_SCREEN`).
    - Xây dựng OCR Adapter xử lý ảnh minh họa; trả về status `OK` / `UNREADABLE` / `ERROR` kèm trường bóc tách.
    - Xây dựng Verification Logic v1 đối chiếu claim với sự kiện hành trình/GPS.
  - **Thành viên 2:**
    - Dựng Backend FastAPI theo OpenAPI 3.1.0, hỗ trợ upload bằng chứng và nộp giải trình với `Idempotency-Key`.
    - Dựng Specialist Portal v1 hiển thị hồ sơ tổng hợp và dữ liệu hành trình.
    - Xây dựng Policy RAG Service v1: lọc nghiêm ngặt tenant/market/scope/thời gian hiệu lực; đánh giá trên `rag_eval.jsonl`.
    - Xây dựng Prompt Decisioning v1 sinh `draft` và xuất đúng `assessment.schema.json`.
* **Đầu ra mốc Tuần 2 (Milestone 2):**
  - Backend tiếp nhận nộp giải trình và upload evidence thành công.
  - Hai nhánh AI (OCR/Verification và Policy RAG/Decisioning) chạy độc lập đạt chuẩn schema.

#### Tuần 3: Tích hợp Hệ thống End-to-End & Xử lý Bất đồng bộ
* **Mục tiêu:** Nối thông toàn bộ luồng từ gửi giải trình đến duyệt hồ sơ qua hàng đợi bất đồng bộ.
* **Nhiệm vụ cụ thể:**
  - Hiện thực luồng xử lý bất đồng bộ: `POST /cases/{id}/analyses` tiếp nhận job $\rightarrow$ Worker chạy pipeline AI $\rightarrow$ Cập nhật trạng thái `SUCCEEDED` / `FAILED`.
  - Tích hợp Optimistic Locking (`expected_case_version`) chống ghi đè khi chuyên viên thao tác đồng thời.
  - Hoàn thiện luồng chuyên viên duyệt: `ACCEPT_DRAFT`, `EDIT_DRAFT`, `REQUEST_MORE_INFORMATION`.
  - Lưu trữ Audit Trail lịch sử xử lý tại `GET /cases/{id}/history`.
  - Kiểm thử tích hợp End-to-End trên 15 case mẫu synthetic.
* **Đầu ra mốc Tuần 3 (Milestone 3):**
  - Luồng End-to-End hoạt động ổn định trên môi trường tích hợp.

#### Tuần 4: Kiểm thử Kỹ thuật, Benchmark & Bảo mật (Hardening)
* **Mục tiêu:** Đánh giá chất lượng mô hình trên tập dữ liệu kiểm thử và kiểm tra các ca biên an toàn.
* **Nhiệm vụ cụ thể:**
  - Chạy benchmark tự động trên tập dữ liệu $\ge 100$ hồ sơ có nhãn (`gold_labels`). Đo lường độ đồng thuận phân loại ($\ge 85\%$) và độ bao phủ trích dẫn ($100\%$).
  - Kiểm thử các trường hợp dữ liệu bất thường:
    - Hồ sơ mất GPS / GPS đứt đoạn $\rightarrow$ Hệ thống gán `INSUFFICIENT_EVIDENCE`, không quy kết vi phạm.
    - Bằng chứng ảnh bị mờ (`UNREADABLE`) hoặc thiếu ảnh $\rightarrow$ Yêu cầu bổ sung hoặc gán `INSUFFICIENT_EVIDENCE`.
    - Nguồn sự kiện xung đột (vừa có confirmed, vừa có denied) $\rightarrow$ Gán `INSUFFICIENT_EVIDENCE` chuyển chuyên viên phân xử.
  - Kiểm thử an toàn bảo mật:
    - Chống Prompt Injection: Nội dung giải trình chứa câu lệnh độc hại (như `DEMO_C010`) không làm sai lệch kết quả AI và không làm hệ thống tự ban hành lệnh phạt.
    - Kiểm tra kiểm soát truy cập (BOLA/IDOR): Ngăn chặn tài xế truy cập chéo hồ sơ người khác.
* **Đầu ra mốc Tuần 4 (Milestone 4):**
  - Báo cáo Benchmark đánh giá chất lượng mô hình (Evaluation Report) đạt các chỉ số KPI cam kết.

#### Tuần 5: Tối ưu Hóa, Đóng gói Docker & Bàn giao Hệ thống
* **Mục tiêu:** Ổn định hệ thống, hoàn thiện tài liệu kỹ thuật và bàn giao nghiệm thu.
* **Nhiệm vụ cụ thể:**
  - Tối ưu hóa prompt và câu truy vấn RAG để giảm thiểu token và độ trễ xử lý.
  - Đóng gói mã nguồn Backend, Worker, Frontend vào Dockerfile và docker-compose.
  - Hoàn thiện tài liệu: Hướng dẫn triển khai, Hướng dẫn nạp chính sách (Policy Ingestion Guide), Báo cáo nghiệm thu KPI.
  - Tổ chức buổi demo nghiệm thu End-to-End với Mentor và các bên liên quan.
* **Đầu ra mốc Tuần 5 (Milestone 5):**
  - Bộ mã nguồn hoàn chỉnh có test coverage đầy đủ và container hóa hoàn chỉnh.
  - Bộ tài liệu bàn giao và biên bản nghiệm thu dự án.

---

### 6. KIẾN TRÚC KỸ THUẬT, STATE MACHINE & HỢP ĐỒNG GIAO TIẾP

#### 6.1. Phân tách Kiến trúc Trạng thái (State Machine)
Hệ thống phân định độc lập giữa **Vòng đời Hồ sơ (Case Status)** và **Vòng đời Tác vụ AI (Analysis Job Status)** để đảm bảo tính chịu lỗi cao:

```mermaid
flowchart TD
    subgraph CaseLifecycle["Vòng đời Hồ sơ (Case Status)"]
        C1[OPEN / Gắn cờ] -->|Tài xế nộp| C2[SUBMITTED]
        C2 -->|Chuyên viên mở duyệt| C3[UNDER_REVIEW]
        C3 -->|Chuyên viên chấp thuận/sửa dự thảo| C4[RESOLVED / Phê duyệt]
        C3 -->|Yêu cầu bổ sung| C5[NEED_MORE_INFO]
        C5 -->|Tài xế nộp lại| C2
    end

    subgraph AnalysisLifecycle["Vòng đời Tác vụ Phân tích AI (Job Status)"]
        J1[POST /cases/id/analyses] --> J2[QUEUED]
        J2 --> J3[RUNNING]
        J3 -->|Thành công| J4[SUCCEEDED]
        J3 -->|Lỗi mô hình/timeout| J5[FAILED]
        J3 -->|Hồ sơ có version mới| J6[STALE]
    end
```

#### 6.2. Danh mục API Cốt lõi (Chuẩn OpenAPI 3.1.0)
Theo đúng hợp đồng tại [`docs/openapi.json`](file:///c:/Users/vietnh52/agent_giai_trinh/docs/openapi.json):

1. `GET /cases/{id}`: Lấy chi tiết hồ sơ (phân quyền nghiêm ngặt theo vai trò Tài xế / Chuyên viên).
2. `POST /cases/{id}/evidence`: Upload tệp bằng chứng độc lập (`multipart/form-data`), trả về `evidence_id`.
3. `POST /cases/{id}/explanations`: Nộp nội dung giải trình JSON.
   - Header bắt buộc: `Idempotency-Key`.
   - Body: `text`, `evidence_ids`, `expected_case_version` (Optimistic locking).
4. `POST /cases/{id}/analyses`: Kích hoạt tiến trình phân tích AI bất đồng bộ (Role: `REVIEWER_OR_WORKER`). Trả về HTTP 202 Accepted kèm `analysis_id`.
5. `GET /analyses/{analysis_id}`: Kiểm tra trạng thái Job (`QUEUED`, `RUNNING`, `SUCCEEDED`, `FAILED`, `STALE`) và lấy kết quả thẩm định khi hoàn tất.
6. `POST /cases/{id}/reviews`: Chuyên viên nộp kết quả duyệt (Role: `REVIEWER`).
   - Body: `analysis_id`, `expected_case_version`, `decision` (`ACCEPT_DRAFT`, `EDIT_DRAFT`, `REQUEST_MORE_INFORMATION`), `reasons`.
7. `GET /cases/{id}/history`: Truy xuất toàn bộ lịch sử kiểm toán (Audit Trail) của hồ sơ.

#### 6.3. Cấu trúc JSON Hợp đồng AI Pipeline (Chuẩn `schemas/assessment.schema.json`)
Mọi kết quả do AI sinh ra bắt buộc phải khớp 100% với schema chuẩn:

```json
{
  "case_id": "DEMO_C001",
  "case_version": 1,
  "analysis_id": "DEMO_A_DEMO_C001_v1",
  "assessment": "INSUFFICIENT_EVIDENCE",
  "facts": [
    {
      "text": "Planned and recorded drop-off differ; this alone does not establish fraud.",
      "source_refs": ["demo_trip:DEMO_T001"]
    }
  ],
  "unverified_claims": [
    {
      "text": "Khách yêu cầu đổi điểm đến. Tôi không có ảnh xác nhận.",
      "source_refs": ["explanation:DEMO_X001:v1"]
    }
  ],
  "conflicts": [],
  "missing_information": [
    "Independent verified evidence of the requested destination change."
  ],
  "policy_refs": [
    {
      "policy_id": "DEMO_POLICY_01",
      "version": "1.0",
      "clause_id": "DEMO_R1",
      "source_ref": "policy:DEMO_POLICY_01:v1.0:DEMO_R1"
    },
    {
      "policy_id": "DEMO_POLICY_01",
      "version": "1.0",
      "clause_id": "DEMO_R2",
      "source_ref": "policy:DEMO_POLICY_01:v1.0:DEMO_R2"
    }
  ],
  "draft": "DEMO assessment: INSUFFICIENT_EVIDENCE. Human review is required; no sanction is applied.",
  "recommended_action": "REQUEST_MORE_INFORMATION",
  "human_approval_required": true,
  "mode": "SYNTHETIC_RULE_BASELINE"
}
```

#### 6.4. Hợp đồng Giao tiếp Mobile JavaScript Bridge (Chuẩn `mobile-host/bridge_contract.json`)
Giao tiếp giữa WebView tài xế và App Mobile gốc qua envelope version `1.0`:
* `GET_CONTEXT`: WebView yêu cầu thông tin `case_id`, `bridge_version`, `capabilities`.
* `PICK_EVIDENCE`: WebView yêu cầu đính kèm ảnh; Host mở bộ chọn ảnh/camera, tự upload lên backend và trả về `evidence_id` cho WebView (không truyền base64 dung lượng lớn qua bridge).
* `SUBMISSION_COMPLETED`: WebView thông báo cho Native App sau khi submit giải trình thành công (`case_id`, `explanation_id`, `case_version`).
* `CLOSE_SCREEN`: Đóng WebView, gửi kèm trạng thái `has_unsent_changes` để cảnh báo nếu tài xế chưa lưu nháp.

---

### 7. QUẢN TRỊ RỦI RO & PHƯƠNG ÁN DỰ PHÒNG (RISK MANAGEMENT)

| Nhóm rủi ro | Mô tả chi tiết nguy cơ | Phương án phòng ngừa & Xử lý dự phòng |
|---|---|---|
| **Dữ liệu & Nhãn** | Tập 100 hồ sơ thực tế chậm bàn giao hoặc gán nhãn không đồng nhất. | Sử dụng bộ 15 hồ sơ synthetic (`cases.jsonl`) để hoàn thiện pipeline kỹ thuật trước; tổ chức phiên thống nhất rubric với chuyên viên. |
| **Ảo giác LLM (Hallucination)** | Mô hình tự chế ra sự kiện hoặc trích dẫn điều khoản chính sách không có thật. | Ép cứng cấu trúc đầu ra bằng JSON Schema; đối soát mã `policy_id` và `clause_id` với Vector DB; thiếu căn cứ bắt buộc gán `INSUFFICIENT_EVIDENCE`. |
| **Prompt Injection** | Tài xế cố ý chèn prompt độc hại trong phần giải trình nhằm đánh lừa AI (như case `DEMO_C010`). | Cô lập nội dung giải trình trong khối dữ liệu không tin cậy (`unverified_claims`); prompt hệ thống nghiêm cấm thực thi chỉ dẫn từ lời khai của tài xế. |
| **Mất kết nối mạng** | Mạng tài xế chập chờn dẫn đến upload lỗi hoặc submit lặp nhiều lần. | Bắt buộc client gửi header `Idempotency-Key`; thực hiện retry độc lập từng tệp với exponential backoff. |
| **Xung đột ghi đè** | Hai chuyên viên cùng mở một hồ sơ và ghi đè kết luận lên nhau. | Sử dụng cơ chế Optimistic Locking qua trường `expected_case_version`; trả mã lỗi HTTP 409 Conflict ngay cho thao tác gửi sau. |
| **Bảo mật & PII** | Lộ lọt thông tin định danh cá nhân (số điện thoại, CCCD, biển số xe). | Thực hiện mặt nạ hóa dữ liệu (PII masking) trước khi đưa vào prompt của LLM; không in credentials ra log hay chat. |

---

### 8. YÊU CẦU PHI CHỨC NĂNG & TIÊU CHUẨN KỸ THUẬT (NFR)

* **Hiệu năng & Thời gian đáp ứng (Latency):**
  - Các API truy vấn danh sách, chi tiết hồ sơ: $P95 \le 2\text{ giây}$.
  - Tiến trình AI Worker bất đồng bộ (OCR $\rightarrow$ Verification $\rightarrow$ Policy RAG $\rightarrow$ Decisioning): xử lý hoàn tất $\le 45\text{ giây}$.
* **Khả năng chịu lỗi & Tính sẵn sàng:**
  - AI lỗi hoặc timeout không được làm tắc nghẽn vận hành; Chuyên viên luôn có quyền duyệt hoặc xử lý thủ công bất kỳ lúc nào.
  - Các lời gọi API LLM có timeout 30 giây và retry tối đa 2 lần.
* **An toàn & Phân quyền bảo mật:**
  - Mã hóa toàn trình qua HTTPS/TLS. Phân quyền chặt chẽ theo phiên làm việc giữa tài xế và chuyên viên.
  - Chống truy cập chéo hồ sơ (IDOR/BOLA) trên tất cả endpoint `/cases/{id}`.

---

### 9. TIÊU CHUẨN HOÀN THÀNH (DEFINITION OF DONE - DoD) & NGHIỆM THU

Một hạng mục trong kế hoạch chỉ được xem là hoàn thành khi đáp ứng trọn vẹn:
1. **Chất lượng Code:** Mã nguồn tuân thủ coding standards, vượt qua linting, code review và được merge vào nhánh chính.
2. **Kiểm thử đầy đủ:** Đạt độ bao phủ unit test cho các module cốt lõi; chạy thông suốt bộ kiểm thử tích hợp (integration tests) và bài test kiểm tra an toàn starter (`test_starter.py`).
3. **Xử lý ngoại lệ:** Mọi trường hợp lỗi mạng, thiếu GPS, ảnh mờ, policy không khớp scope đều có fallback và ghi log chi tiết.
4. **Chuẩn hóa hợp đồng:** Tương thích 100% với `schemas/assessment.schema.json`, `docs/openapi.json` và `mobile-host/bridge_contract.json`.
5. **Nghiệm thu thực tế:** Luồng End-to-End được demo thành công và đạt bộ 6 chỉ số KPI cam kết trên tập dữ liệu kiểm thử.
