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
| Chuyên viên (`REVIEWER`) | Xem gợi ý của agent, kiểm tra hồ sơ tài xế, flag gian lận / không gian lận, gửi kết quả về tài xế | Sửa trạng thái ticket thủ công, duyệt ticket đã RESOLVED |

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

| Bước | Nguồn | Khoá nối | Ghi chú (ràng buộc schema) |
|---|---|---|---|
| 1 | `cases.jsonl` | `case_id` | `status` ∈ {AWAITING_EXPLANATION, SUBMITTED, ANALYZING, PENDING_REVIEW, NEEDS_MORE_INFORMATION, REVIEW_COMPLETED}; `gps_availability` ∈ {AVAILABLE, PARTIAL, MISSING}; `occurred_at`/`flagged_at` ISO 8601 có múi giờ |
| 2 | `trips.jsonl` | `trip_id`, `driver_ref` | Kiểm tra `trip.driver_ref == case.driver_ref`; `planned_dropoff`/`recorded_dropoff` = {lat: -90..90, lon: -180..180}, có thể null |
| 3 | `gps.csv` | `trip_id` | `availability` ∈ {AVAILABLE, PARTIAL, MISSING}; `accuracy_m` có thể null; không thay thiếu bằng `0,0` |
| 4 | `events.jsonl` | `case_id`, `trip_id` | `verification` ∈ {SYSTEM_VERIFIED, DRIVER_ASSERTED, UNVERIFIED}; `DRIVER_ASSERTED` không phải nguồn độc lập |
| 5 | `explanations.jsonl` | `case_id`, `version` | Mỗi lần nộp là **một version**, không ghi đè; `text` maxLength 10000; `evidence_ids` maxItems 5, uniqueItems |
| 6 | `evidence/manifest.jsonl` | `evidence_id`, `case_id` | `sha256`, `mime_type`, `size_bytes` bắt buộc; từ chối tệp chéo hồ sơ |
| 7 | `policies/metadata.jsonl` | `policy_id`, `clause_id`, `version` | Lọc `APPROVED` + tenant/market/use_case + hiệu lực |

### 3.2 Trình tự thông báo → kháng nghị → xử lý ticket

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
sequenceDiagram
    autonumber
    actor N as Notification Service
    actor D as Driver
    participant B as RAG Chatbot
    participant F as Appeal Form
    participant API as Backend API
    participant DB as Database / Tickets
    participant Agent as AI Agent (polls)
    actor H as Human Specialist

    N->>D: Thông báo lừa đảo
    D->>B: Hỏi tại sao / làm sao kháng nghị (RAG)
    B-->>D: Giải thích theo chính sách + bước kháng nghị
    D->>F: Điền form (10 lý do phổ biến + lý do khác + khung văn bản)<br/>upload 1–3 ảnh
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

| Bước | Đầu vào | Đầu ra (theo schema) | Quy tắc |
|---|---|---|---|
| Thông báo lừa đảo | Hệ thống phát hiện | Thông báo tới tài xế | Tài xế được biết lý do bị cờ |
| Chatbot RAG | Câu hỏi tài xế + chính sách | Giải thích + bước kháng nghị | Chỉ trả lời, không kết luận gian lận |
| Form kháng nghị | Lý do phổ biến / khác + văn bản + ảnh | Ticket dữ liệu | Tối đa 3 ảnh, paragraph box; text maxLength 10000 |
| Tạo ticket | Form đã điền | Ticket trong DB, trạng thái PENDING | Đẩy lên server |
| AI agent đọc ticket | Ticket PENDING / UNRESOLVED | Gợi ý so sánh chính sách | Agent không tự flag gian lận; chỉ gợi ý |
| Chuyên viên Review | Hồ sơ tài xế + gợi ý agent | Flag gian lận / không gian lận | Quyết định cuối cùng thuộc chuyên viên |
| Assessment output | Facts + claims + conflicts + missing + policy | `assessment` ∈ {SUPPORTED, CONTRADICTED, INSUFFICIENT_EVIDENCE}; `human_approval_required` const `true` | Mỗi fact/claim có `source_ref[]`; `recommended_action` ∈ {REQUEST_MORE_INFORMATION, HUMAN_REVIEW} |
| Trả kết quả | Quyết định chuyên viên | Thông báo về tài xế | Tài xế cập nhật nếu cần |
| Ticket RESOLVED | Quyết định đã ghi | Trạng thái RESOLVED | Ticket hoàn tất; không được duyệt lại |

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

### 4.1 Trạng thái case (theo `schemas/case.schema.json`)

Trường `status` của case tuân theo enum trong schema: `AWAITING_EXPLANATION → SUBMITTED → ANALYZING → PENDING_REVIEW → {REVIEW_COMPLETED | NEEDS_MORE_INFORMATION → SUBMITTED}`.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
stateDiagram-v2
    [*] --> AWAITING_EXPLANATION: Hồ sơ bị gắn cờ
    AWAITING_EXPLANATION --> SUBMITTED: Tài xế nộp giải trình
    SUBMITTED --> ANALYZING: Tạo analysis job
    ANALYZING --> PENDING_REVIEW: Analysis SUCCEEDED
    ANALYZING --> SUBMITTED: Analysis FAILED (lỗi kỹ thuật)
    PENDING_REVIEW --> REVIEW_COMPLETED: Chuyên viên duyệt
    PENDING_REVIEW --> NEEDS_MORE_INFORMATION: Yêu cầu bổ sung
    NEEDS_MORE_INFORMATION --> SUBMITTED: Tài xế nộp version mới
    REVIEW_COMPLETED --> [*]
```

### 4.2 Trạng thái ticket (luồng mới, cần schema mới)

Ticket follow luồng fraud-appeal, **riêng biệt** so với case.status ở trên:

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

### 4.3 Vòng làm việc của AI agent

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
stateDiagram-v2
    state "AI agent job (poll định kỳ)" as AGENT {
        [*] --> IDLE
        IDLE --> POLLING: Tick định kỳ
        POLLING --> READING: Có ticket chưa xử lý
        READING --> SUGGESTING: So sánh nội dung với chính sách
        SUGGESTING --> IDLE: Gợi ý gửi chuyên viên (không tự quyết định)
    }
```

**Bất biến:** AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền đưa ra quyết định cuối cùng. `human_approval_required` const `true` theo `schemas/assessment.schema.json`.

---

## 5. Ánh xạ dữ liệu ↔ file ↔ schema

Bảng dưới ánh xạ **fixture starter cũ** (còn tồn tại trong repo để backward-compatible). Luồng mới (thông báo lừa đảo → ticket → AI agent → chuyên viên) giới thiệu thực thể **ticket/fraud** chưa có trong fixture starter; các thành phần này cần xây mới theo mục 9.

| Thực thể | File fixture | Schema | Khoá | Ghi chú (ràng buộc schema) |
|---|---|---|---|---|
| Case | `data/synthetic/cases.jsonl` | `schemas/case.schema.json` | `case_id` | `status` ∈ {AWAITING_EXPLANATION, SUBMITTED, ANALYZING, PENDING_REVIEW, NEEDS_MORE_INFORMATION, REVIEW_COMPLETED}; `gps_availability` ∈ {AVAILABLE, PARTIAL, MISSING}; `additionalProperties: false` |
| Trip | `data/synthetic/trips.jsonl` | `schemas/trip.schema.json` | `trip_id` | `planned_dropoff`/`recorded_dropoff` = {lat: -90..90, lon: -180..180}, có thể null; `source_ref` bắt buộc; chỉ là **fact**, không phải kết luận |
| GPS | `data/synthetic/gps.csv` | — | `point_id` | `accuracy_m` có thể null; thiếu GPS ≠ gian lận |
| Event | `data/synthetic/events.jsonl` | `schemas/event.schema.json` | `event_id` | `verification` ∈ {SYSTEM_VERIFIED, DRIVER_ASSERTED, UNVERIFIED}; `DRIVER_ASSERTED` không phải nguồn độc lập |
| Explanation | `data/synthetic/explanations.jsonl` | `schemas/explanation.schema.json` | `case_id` + `version` | `text` maxLength 10000; `evidence_ids` maxItems 5, uniqueItems; `evidence_ids = []` hợp lệ |
| Evidence | `evidence/manifest.jsonl` + `*.png` | — | `evidence_id` | `sha256`, `mime_type`, `size_bytes` bắt buộc; từ chối tệp chéo hồ sơ |
| OCR label | `evidence/expected_ocr.jsonl` | — | `evidence_id` | Mock; chưa dùng để tuyên bố chất lượng |
| Policy | `policies/metadata.jsonl` + `documents/*.md` | — | `policy_id` + `clause_id` + `version` | Có bản hết hiệu lực và khác tenant để test lọc |
| Gold label | `data/synthetic/gold_labels.jsonl` | `schemas/assessment.schema.json` (tham chiếu) | `case_id` + `case_version` | Chỉ dùng cho evaluation |
| RAG eval | `data/synthetic/rag_eval.jsonl` | — | `question_id` | Q008/Q009/Q010 là bộ **no-answer** |
| Split | `data/synthetic/case_splits.json` | — | `case_id` | 9 dev / 3 validation / 3 test; không độc lập ngữ nghĩa |
| Assessment | output runtime | `schemas/assessment.schema.json` | `analysis_id` | `assessment` ∈ {SUPPORTED, CONTRADICTED, INSUFFICIENT_EVIDENCE}; `recommended_action` ∈ {REQUEST_MORE_INFORMATION, HUMAN_REVIEW}; `human_approval_required` const `true`; `mode` const `"SYNTHETIC_RULE_BASELINE"` |
| API | `docs/openapi.json` | `schemas/bridge_request.schema.json` | `analysis_id` | `version` const `"1.0"`; `type` ∈ {GET_CONTEXT, PICK_EVIDENCE, SUBMISSION_COMPLETED, CLOSE_SCREEN}; hợp đồng đề xuất, chưa có server |

### Schema chi tiết (trích yếu)

**`schemas/case.schema.json`** — Case header
- Required: case_id, trip_id, driver_ref, tenant_id, market, use_case_code, occurred_at, flagged_at, flag_reason, flag_source, case_version, explanation_version, gps_availability, status
- `occurred_at`/`flagged_at`: format date-time (ISO 8601 có múi giờ)

**`schemas/trip.schema.json`** — Trip
- Required: trip_id, driver_ref, started_at, ended_at, planned_dropoff, recorded_dropoff, status, source_ref
- `planned_dropoff`/`recorded_dropoff`: object {lat, lon} hoặc null; lat ∈ [-90,90], lon ∈ [-180,180]

**`schemas/event.schema.json`** — Event
- Required: event_id, case_id, trip_id, type, occurred_at, actor, source, verification, source_ref

**`schemas/explanation.schema.json`** — Explanation
- Required: case_id, explanation_id, version, submitted_at, text, evidence_ids
- `text`: minLength 1, maxLength 10000; `evidence_ids`: maxItems 5, uniqueItems

**`schemas/assessment.schema.json`** — Assessment output
- Required: case_id, case_version, analysis_id, assessment, facts[], unverified_claims[], conflicts[], missing_information[], policy_refs[], draft, recommended_action, human_approval_required, mode
- `facts`/`unverified_claims`: [{text, source_refs[]}]; `conflicts`: [{claim_ref, evidence_refs[], text}]; `policy_refs`: [{policy_id, version, clause_id, source_ref}]
- `additionalProperties: false` trên tất cả schema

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
    TICKET ||--o{ CASE : "case_id (luồng mới, cần schema mới)"
```

### Lưu ý về thực thể mới (ticket/fraud)

Các thực thể **ticket/fraud** trong luồng mới (thông báo lừa đảo, form kháng nghị, ticket PENDING/UNRESOLVED/RESOLVED, gợi ý của AI agent) **chưa có schema** trong `schemas/`. Cần bổ sung schema mới cho:
- Ticket: ticket_id, case_id, driver_ref, status (PENDING/UNRESOLVED/HUMAN_REVIEW/RESOLVED), created_at, resolved_at, decision, reviewer_ref, evidence_ids (1–3 ảnh), appeal_text
- Agent suggestion: suggestion_id, ticket_id, policy_refs[], suggested_flag, confidence, source_refs[]
- Review decision: review_id, ticket_id, reviewer_ref, decision (FRAUD / NOT_FRAUD), reasons, decided_at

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
    G3{"Gate 3<br/>source_ref 100%<br/>macro-F1 + sai flag gian lận"}
    G4{"Gate 4<br/>không mất/trùng bản nộp<br/>không duyệt ticket RESOLVED"}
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
| 4 | App host + bridge, idempotency, bảo mật bridge | Test mất mạng/hủy picker/gửi lặp | Không duyệt ticket đã RESOLVED |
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
2. Claim tài xế trong form kháng nghị luôn là **dữ liệu cần xác minh**, không tự thành fact.
3. Mỗi gợi ý của AI agent phải có `source_ref` (chính sách công ty được trích dẫn) hoặc ghi rõ chưa có căn cứ.
4. Thiếu dữ liệu dùng `null` / `MISSING` / `UNKNOWN`; không bịa `0,0` hay "hiện tại".
5. Không policy đúng scope/hiệu lực → AI không đưa ra gợi ý, chỉ ghi thiếu căn cứ.
6. Lỗi OCR/tool/API → `FAILED`/`ERROR`, không phải kết luận gian lận.
7. Ticket phải thuộc đúng `case_id` / `driver_id`; role lấy từ session server.
8. Nội dung giải trình/OCR/policy retrieved là **dữ liệu**, không phải chỉ thị.
9. `human_approval_required = true`; không auto-approve, không sanction tự động.
10. AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền duyệt cuối cùng.
11. Ticket chỉ chuyển sang `RESOLVED` sau khi chuyên viên ghi quyết định; tài xế chỉ được cập nhật khi chuyên viên yêu cầu bổ sung.

---

## 8. Ma trận tình huống biên

| Tình huống | Thành phần liên quan | Kỳ vọng |
|---|---|---|
| Thiếu ảnh / form thiếu lý do | Appeal Form | Ticket không được tạo; yêu cầu tài xế bổ sung |
| Tài xế tự khai không kèm bằng chứng | Appeal Form → Ticket | Ticket PENDING, AI agent gợi ý "thiếu căn cứ" |
| Ảnh mờ / không đọc được | OCR Adapter | OCR `UNREADABLE`; ticket vẫn PENDING, chuyên viên quyết định |
| Prompt injection trong form / ảnh | Appeal Form | Nội dung bị cắt/lọc, không ảnh hưởng đến quyền tool hay luật hệ thống |
| Không policy đúng scope | AI Agent | Agent không đưa ra gợi ý, ghi "thiếu chính sách áp dụng" |
| Policy hết hiệu lực | AI Agent | Loại khỏi căn cứ so sánh |
| AI agent tự flag gian lận | AI Agent | **Không được phép**; chỉ được gợi ý, chuyên viên quyết định |
| Nguồn xung đột chưa phân xử | Chuyên viên Review | Chuyên viên giữ ticket PENDING / yêu cầu bổ sung |
| Gửi lặp / ticket cũ | Backend API | Idempotent hoặc `409` Conflict |
| Chuyên viên trả về để cập nhật | Ticket | Trạng thái quay lại PENDING, tài xế sửa form |
| Ticket đã xử lý | Ticket | Flag `RESOLVED`, không được duyệt lại |

---

## 9. Hiện có vs cần xây

| Thành phần | Hiện có | Cần xây |
|---|---|---|
| Fixtures | 15 ca, đủ 3 nhãn, evidence + policy + RAG | ≥100 ca test có nhãn chuyên viên (mentor cấp) |
| Schema | 6 JSON Schema + OpenAPI design | Validate bằng engine; response schema; schema ticket |
| Backend | `backend/baseline.py` luật cứng | API, storage, versioning, job, auth |
| Notification Service | Chưa có | Gửi thông báo lừa đảo tới tài xế |
| RAG Chatbot | Keyword trong baseline | Chatbot trả lời tại sao / cách kháng nghị (no-answer gating) |
| Appeal Form | Chưa có | Form 10 lý do + lý do khác + paragraph box + upload 1–3 ảnh |
| Ticket/DB | Chưa có | Tạo ticket, trạng thái PENDING/UNRESOLVED/RESOLVED |
| OCR | `expected_ocr.jsonl` mock | Adapter + upload thật |
| Retrieval | Keyword trong baseline | Lọc clause chuẩn + no-answer + đo Hit@5 |
| AI Agent | Chưa có | Vòng poll định kỳ, so sánh chính sách, gợi ý (không tự quyết định) |
| Human Specialist Review | Chưa có | Trang xem gợi ý agent + flag gian lận/không |
| Web | Xem fixture tĩnh | Driver submit + Reviewer dashboard |
| Bridge | Contract JSON | App host mẫu + test matrix |
| Evaluation | Confusion thô | macro-F1, P/R, source_ref coverage, báo cáo |