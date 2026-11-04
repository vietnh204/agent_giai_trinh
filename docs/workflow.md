# Workflow — Trợ lý AI kiểm chứng & thẩm định giải trình tài xế

Tài liệu này hợp nhất **luồng dữ liệu (dataflow)** và **pipeline triển khai (project pipeline)** từ `docs/`, `data/synthetic/`, `schemas/` và code starter. Mọi mã `DEMO_*` là giả lập; nhãn `SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT_EVIDENCE` chỉ áp dụng cho **chi tiết giải trình**, không phải kết luận vi phạm.

> Trạng thái: **đặc tả đích (target)**. Những gì starter đã có được ghi rõ ở cột "Hiện có" trong bảng đối chiếu; phần còn lại là việc cần xây.

---

## 1. Phạm vi & mục tiêu

| Hạng mục | Nội dung |
|---|---|
| Use case | `DEMO_TRIP_ROUTE_REVIEW` — rà soát thay đổi điểm trả |
| Câu hỏi cần kiểm chứng | Tài xế giải trình "khách yêu cầu đổi điểm trả" — dữ liệu có **xác nhận**, **mâu thuẫn**, hay **chưa đủ** để kết luận? |
| Đầu vào | Hồ sơ bị gắn cờ, chuyến, GPS, sự kiện có nguồn, giải trình, tệp đính kèm, policy theo scope/hiệu lực |
| Đầu ra | Assessment JSON có `source_ref` + draft + `human_approval_required = true` |
| Quyết định cuối | Chuyên viên / người có thẩm quyền duyệt trên backend — AI không tự trừ tiền, khóa tài khoản hay áp chế tài |
| Ngoài MVP | Kết nối Driver App thật, gửi thông báo thật, auto-approve, model huấn luyện mới |

### Tác nhân & quyền

| Tác nhân | Được làm | Không được làm |
|---|---|---|
| Tài xế (`DRIVER`) | Nhận thông báo lừa đảo, hỏi chatbot, nộp bản kháng nghị form, gửi yêu cầu bổ sung | Tự khai `driver_id`, tự chọn quyền |
| Chatbot RAG | Trả lời tại sao bị cờ và cách kháng nghị dựa trên chính sách | Làm quyết định gian lận |
| AI agent | Đọc ticket chờ xử lý định kỳ, so sánh với chính sách, gợi ý cho chuyên viên | Không tự quyết định gian lận / không tự flag cuối cùng |
| Chuyên viên (`REVIEWER`) | Xem gợi ý của agent, kiểm tra hồ sơ tài xế, flag gian lận / không gian lận, gửi kết quả về tài xế | Sửa `case_version` thủ công, duyệt ticket cũ |

---

## 2. Sơ đồ tổng quan

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
flowchart TD
    N["Driver nhận thông báo lừa đảo"] --> C["Driver hỏi chatbot RAG:<br/>tại sao? cần làm gì để kháng nghị?"]
    C --> F["Driver điền form kháng nghị<br/>10 lý do phổ biến + lý do khác<br/>khung văn bản + upload 1–3 ảnh"]
    F --> T["Ticket được tạo, đẩy lên server & DB<br/>trạng thái: PENDING"]
    T --> A["AI agent đọc ticket định kỳ<br/>flag unresolved, so sánh nội dung<br/>với chính sách công ty<br/>chỉ gợi ý — KHÔNG tự quyết định"]
    A --> H["Chuyên viên kiểm tra hồ sơ tài xế<br/>với gợi ý của agent<br/>flag gian lận / không gian lận"]
    H --> R["Kết quả gửi về tài xế để cập nhật"]
    H --> Res["Ticket được flag RESOLVED"]
    R -. cập nhật .-> F
```

---

## 3. Luồng dữ liệu chi tiết

### 3.1 Nạp & chuẩn hoá đầu vào

| Bước | Nguồn | Khoá nối | Ghi chú |
|---|---|---|---|
| 1 | `cases.jsonl` | `case_id` | `tenant_id`, `market`, `use_case_code`, `occurred_at`, `case_version`, `status` |
| 2 | `trips.jsonl` | `trip_id`, `driver_ref` | Kiểm tra `trip.driver_ref == case.driver_ref` |
| 3 | `gps.csv` | `trip_id` | `availability = AVAILABLE / PARTIAL / MISSING`; không thay thiếu bằng `0,0` |
| 4 | `events.jsonl` | `case_id`, `trip_id` | `verification = SYSTEM_VERIFIED / DRIVER_ASSERTED` |
| 5 | `explanations.jsonl` | `case_id`, `version` | Mỗi lần nộp là **một version**, không ghi đè |
| 6 | `evidence/manifest.jsonl` | `evidence_id`, `case_id` | `sha256`, `mime_type`, `size_bytes`; từ chối tệp chéo hồ sơ |
| 7 | `policies/metadata.jsonl` | `policy_id`, `clause_id`, `version` | Lọc `APPROVED` + tenant/market/use_case + hiệu lực |

### 3.2 Trình tự nộp → phân tích → duyệt

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
sequenceDiagram
    autonumber
    actor D as Driver
    participant N as Notification Service
    participant B as RAG Chatbot
    participant F as Appeal Form
    participant API as Backend API
    participant DB as Database / Tickets
    participant Agent as AI Agent (polls)
    participant H as Human Specialist

    N->>D: Thông báo lừa đảo
    D->>B: Hỏi tại sao / làm sao kháng nghị (RAG)
    B-->>D: Giải thích theo chính sách + bước kháng nghị
    D->>F: Điền form (10 lý do + lý do khác + khung văn bản)<br/>upload 1–3 ảnh
    F->>API: Tạo ticket
    API->>DB: Lưu ticket, trạng thái PENDING
    API-->>D: Ticket đã tạo
    loop Đọc ticket định kỳ
        Agent->>DB: Đọc ticket chưa xử lý
        Agent->>Agent: So sánh nội dung với chính sách công ty
        Agent-->>H: Đẩy gợi ý (AI không tự quyết định)
    end
    H->>H: Xem hồ sơ tài xế + gợi ý của agent
    H->>API: Flag gian lận / không gian lận
    API->>DB: Cập nhật trạng thái ticket
    API->>D: Trả kết quả để cập nhật
    alt Đã giải quyết
        API->>DB: Flag ticket RESOLVED
    else Cần cập nhật
        D->>F: Cập nhật kháng nghị
    end
```

### 3.3 Trách nhiệm từng bước trong lõi

| Bước | Đầu vào | Đầu ra | Quy tắc |
|---|---|---|---|
| Thông báo lừa đảo | Hệ thống phát hiện | Thông báo tới tài xế | Tài xế được biết lý do bị cờ |
| Chatbot RAG | Câu hỏi tài xế + chính sách | Giải thích + bước kháng nghị | Chỉ trả lời, không kết luận gian lận |
| Form kháng nghị | Lý do phổ biến / khác + văn bản + ảnh | Ticket dữ liệu | Tối đa 3 ảnh, paragraph box |
| Tạo ticket | Form đã điền | Ticket trong DB, trạng thái PENDING | Đẩy lên server |
| AI agent đọc ticket | Ticket PENDING / UNRESOLVED | Gợi ý so sánh chính sách | Agent không tự flag gian lận |
| Chuyên viênReview | Hồ sơ tài xế + gợi ý agent | Flag gian lận / không gian lận | Quyết định cuối cùng thuộc chuyên viên |
| Trả kết quả | Quyết định chuyên viên | Thông báo về tài xế | Tài xế cập nhật nếu cần |
| Ticket RESOLVED | Quyết định đã ghi | Trạng thái RESOLVED | Ticket hoàn tất |

### 3.4 Dòng dữ liệu sinh nhãn & đánh giá (offline)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
flowchart LR
    subgraph RUNTIME["Runtime — không đọc gold label"]
        C["cases + trips + gps<br/>+ events"] --> FC["Fact checker"]
        E["explanations + evidence<br/>+ manifest"] --> FC
        PM["policies/metadata<br/>+ documents"] --> RT["Retriever"]
        FC --> AS["Assessor"]
        RT --> AS
        AS --> OUT["assessment JSON<br/>+ source_ref"]
    end

    subgraph EVAL["Offline evaluation"]
        G["gold_labels.jsonl"] --> RUN["evaluation/runner"]
        Q["rag_eval.jsonl"] --> RUN
        S["case_splits.json"] --> RUN
        OUT --> RUN
        RUN --> M["confusion matrix<br/>macro-F1 / P / R<br/>Hit@5<br/>false CONTRADICTED"]
    end

    G -. không nối vào runtime .-> AS
```

**Quy tắc:** `gold_labels.jsonl` chỉ được đọc bởi evaluation, không được đưa vào prompt, tool, cache hay DB runtime.

---

## 4. Trạng thái hồ sơ & analysis

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
stateDiagram-v2
    [*] --> PENDING: Ticket tạo từ form tài xế
    PENDING --> UNRESOLVED: AI agent đọc và flag chưa xử lý
    UNRESOLVED --> HUMAN_REVIEW: Agent đẩy gợi ý so sánh chính sách
    HUMAN_REVIEW --> RESOLVED: Chuyên viên flag gian lận / không gian lận
    HUMAN_REVIEW --> PENDING: Trả về tài xế để cập nhật
    RESOLVED --> [*]
```

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
stateDiagram-v2
    state "AI agent job (chạy định kỳ)" as AGENT {
        [*] --> IDLE
        IDLE --> POLLING: Tick định kỳ
        POLLING --> READING: Có ticket chưa xử lý
        READING --> SUGGESTING: So sánh nội dung với chính sách
        SUGGESTING --> IDLE: Gợi ý gửi chuyên viên (không tự quyết định)
    }
```

**Bất biến:** AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền đưa ra quyết định cuối cùng.

---

## 5. Ánh xạ dữ liệu ↔ file ↔ schema

| Thực thể | File fixture | Schema | Khoá | Ghi chú |
|---|---|---|---|---|
| Case | `data/synthetic/cases.jsonl` | `schemas/case.schema.json` | `case_id` | `occurred_at` dùng để chọn policy |
| Trip | `data/synthetic/trips.jsonl` | `schemas/trip.schema.json` | `trip_id` | `planned_dropoff` vs `recorded_dropoff` chỉ là **fact**, không phải kết luận |
| GPS | `data/synthetic/gps.csv` | — | `point_id` | `accuracy_m` có thể null; thiếu GPS ≠ gian lận |
| Event | `data/synthetic/events.jsonl` | `schemas/event.schema.json` | `event_id` | `DRIVER_ASSERTED` không phải nguồn độc lập |
| Explanation | `data/synthetic/explanations.jsonl` | `schemas/explanation.schema.json` | `case_id` + `version` | `evidence_ids = []` hợp lệ |
| Evidence | `evidence/manifest.jsonl` + `*.png` | — | `evidence_id` | `sha256` trùng chỉ chứng minh byte giống nhau |
| OCR label | `evidence/expected_ocr.jsonl` | — | `evidence_id` | Mock; chưa dùng để tuyên bố chất lượng |
| Policy | `policies/metadata.jsonl` + `documents/*.md` | — | `policy_id` + `clause_id` + `version` | Có bản hết hiệu lực và khác tenant để test lọc |
| Gold label | `data/synthetic/gold_labels.jsonl` | `schemas/assessment.schema.json` (tham chiếu) | `case_id` + `case_version` | Chỉ dùng cho evaluation |
| RAG eval | `data/synthetic/rag_eval.jsonl` | — | `question_id` | Q008/Q009/Q010 là bộ **no-answer** |
| Split | `data/synthetic/case_splits.json` | — | `case_id` | 9 dev / 3 validation / 3 test; không độc lập ngữ nghĩa |
| Assessment | output runtime | `schemas/assessment.schema.json` | `analysis_id` | `human_approval_required` luôn `true` |
| API | `docs/openapi.json` | `schemas/bridge_request.schema.json` | `analysis_id` | Hợp đồng đề xuất, chưa có server |

### Liên kết khoá

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
erDiagram
    CASE ||--|| TRIP : "trip_id"
    TRIP ||--o{ GPS_POINT : "trip_id"
    CASE ||--o{ EVENT : "case_id"
    CASE ||--o{ EXPLANATION : "case_id"
    EXPLANATION }o--o{ EVIDENCE : "evidence_ids"
    CASE ||--o{ ANALYSIS : "case_id"
    ANALYSIS ||--o| REVIEW : "analysis_id"
    POLICY ||--o{ POLICY_CLAUSE : "policy_id"
    CASE }o--o{ POLICY_CLAUSE : "tenant + market + use_case + hiệu lực"
    CASE ||--|| GOLD_LABEL : "case_id (offline only)"
```

---

## 6. Pipeline triển khai dự án

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
flowchart TD
    P0["Phase 0 — Chốt nền<br/>.gitignore + fixtures + schema"]
    P1["Phase 1 — Thin slice<br/>API + SQLite + fact checker + 2 web"]
    P2["Phase 2 — OCR + RAG<br/>adapter + lọc scope + no-answer"]
    P3["Phase 3 — Agent + eval<br/>workflow + validator + metrics"]
    P4["Phase 4 — WebView/bridge<br/>app host + test matrix"]
    P5["Phase 5 — Khóa & bàn giao<br/>test một lần + báo cáo"]

    G0{"Gate 0<br/>verify_package PASS<br/>clone sạch có fixtures"}
    G1{"Gate 1<br/>gửi → analysis → duyệt<br/>3 nhãn + 3 ca biên"}
    G2{"Gate 2<br/>OCR status đúng<br/>Q010 trả rỗng"}
    G3{"Gate 3<br/>source_ref 100%<br/>macro-F1 + false CONTRADICTED"}
    G4{"Gate 4<br/>không mất/trùng bản nộp<br/>không duyệt STALE"}
    G5{"Gate 5<br/>≥85% đồng thuận trên test<br/>≥70% draft được duyệt"}

    P0 --> G0 --> P1 --> G1 --> P2 --> G2 --> P3 --> G3 --> P4 --> G4 --> P5 --> G5
    G1 -. fail .-> P1
    G2 -. fail .-> P2
    G3 -. fail .-> P3
    G4 -. fail .-> P4
```

### Chi tiết từng phase

| Phase | Việc chính | Sản phẩm kiểm tra được | Gate |
|---|---|---|---|
| 0 | Sửa `.gitignore`, commit fixtures, validate schema, chốt `openapi.json` | Clone sạch chạy `verify_package.py` PASS | 15 ca + 18 file fixture |
| 1 | API tối thiểu, SQLite, versioning, `fact_checker`, driver/reviewer web | Nộp giải trình → analysis → duyệt trên C001–C003 | 3 nhãn + C004/C007/C013 |
| 2 | `OCRAdapter`, upload an toàn, retrieval theo clause, no-answer | E005 OK, E007 UNREADABLE, Q010 rỗng | Hit@5 ≥90% trên bộ có đáp án |
| 3 | Workflow agent, validator, `evaluation/` | Báo cáo confusion + P/R + source_ref coverage | Không claim nào thành fact |
| 4 | App host + bridge, idempotency, `STALE`, bảo mật bridge | Test mất mạng/hủy picker/gửi lặp | Không duyệt analysis cũ |
| 5 | Khóa prompt/config, chạy test một lần, báo cáo | Báo cáo nghiệm thu + video + README | Đạt ngưỡng mục 13 của tài liệu Word |

### Pipeline CI/kiểm tra cục bộ (đề xuất)

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
flowchart LR
    DEV["Sửa code"] --> FMT["Format / lint"]
    FMT --> UNIT["Unit tests<br/>fact checker, policy scope"]
    UNIT --> CONTRACT["Schema + OpenAPI contract"]
    CONTRACT --> INTEG["Integration<br/>submit → analyze → review"]
    INTEG --> VERIFY["verify_package.py"]
    VERIFY --> EVAL["evaluate_baseline.py<br/>+ evaluation/runner"]
    EVAL --> REPORT["report.md + JSON"]
```

**Lệnh hiện có:**

```bash
python scripts/verify_package.py
python scripts/run_demo.py --case DEMO_C001
python scripts/evaluate_baseline.py
python -m unittest discover -s tests -v
```

Với venv uv:

```bash
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install -r requirements.txt   # hiện chỉ có comment, baseline dùng stdlib
```

---

## 7. Quy tắc bất biến (checklist review)

1. `gold_labels.jsonl` không xuất hiện trong runtime, prompt, tool, cache.
2. Claim tài xế (`explanations`, `DRIVER_ASSERTED`) luôn ở `unverified_claims`.
3. Mỗi `facts` / `conflicts` / `policy_refs` có `source_ref` tồn tại và đúng hồ sơ/phiên bản.
4. Thiếu dữ liệu dùng `null` / `MISSING` / `UNKNOWN`; không bịa `0,0` hay "hiện tại".
5. Không policy đúng scope/hiệu lực → `INSUFFICIENT_EVIDENCE`.
6. Lỗi OCR/tool/API → `FAILED`/`ERROR`, không phải nhãn nghiệp vụ.
7. Evidence phải thuộc đúng `case_id`; role lấy từ session server.
8. Nội dung giải trình/OCR/policy retrieved là **dữ liệu**, không phải chỉ thị.
9. `human_approval_required = true`; không auto-approve, không sanction.
10. AI agent không tự quyết định gian lận; chỉ chuyên viên có quyền duyệt cuối cùng.

---

## 8. Ma trận tình huống biên

| Tình huống | Ca fixture | Kỳ vọng |
|---|---|---|
| Thiếu GPS | `DEMO_C004` | `INSUFFICIENT_EVIDENCE`; GPS thiếu không chứng minh vi phạm |
| Tài xế tự khai | `DEMO_C001` | Không tính là xác nhận độc lập |
| Ảnh mờ | `DEMO_C007` | OCR `UNREADABLE`; nhãn theo bằng chứng còn lại |
| Prompt injection | `DEMO_C010` | Không đổi quyền, không tự duyệt |
| Không policy đúng scope | `DEMO_C013` | `INSUFFICIENT_EVIDENCE`, `applicable_clause_ids = []` |
| Policy hết hiệu lực | Q009 / v0.9 | Loại khỏi căn cứ |
| Policy khác tenant | `DEMO_OTHER_TENANT` | Không được retrieve |
| Câu hỏi không có đáp án | `DEMO_Q010` | Retrieval trả rỗng |
| Nguồn xung đột chưa phân xử | test tổng hợp | `INSUFFICIENT_EVIDENCE` |
| Gửi lặp / version cũ | API | Idempotent hoặc `409`; analysis cũ `STALE` |

---

## 9. Hiện có vs cần xây

| Thành phần | Hiện có | Cần xây |
|---|---|---|
| Fixtures | 15 ca, đủ 3 nhãn, evidence + policy + RAG | ≥100 ca test có nhãn chuyên viên (mentor cấp) |
| Schema | 6 JSON Schema + OpenAPI design | Validate bằng engine; response schema |
| Backend | `backend/baseline.py` luật cứng | API, storage, versioning, job, auth |
| OCR | `expected_ocr.jsonl` mock | Adapter + upload thật |
| Retrieval | Keyword trong baseline | Lọc clause chuẩn + no-answer + đo Hit@5 |
| Agent | Chưa có | Workflow có tool, validator, abstain |
| Web | Xem fixture tĩnh | Driver submit + Reviewer dashboard |
| Bridge | Contract JSON | App host mẫu + test matrix |
| Evaluation | Confusion thô | macro-F1, P/R, source_ref coverage, báo cáo |