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
| Tài xế (`DRIVER`) | Xem hồ sơ được phép, upload evidence, nộp giải trình, xem yêu cầu bổ sung | Xem kết luận nội bộ, tự khai `driver_id`, tự chọn quyền |
| Chuyên viên (`REVIEWER`) | Xem analysis, duyệt/sửa/yêu cầu bổ sung kèm lý do, xem history | Sửa `case_version` thủ công, duyệt analysis `STALE` |
| Worker (`WORKER`) | Chạy analysis job | Duyệt kết luận |
| Hệ thống ngoài | Gắn cờ, cung cấp trip/GPS/event/policy | Được coi là "đúng" nếu thiếu `verification` |

---

## 2. Sơ đồ tổng quan

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
flowchart LR
    subgraph EXT["Nguồn ngoài / fixture"]
        RULE["Rule engine<br/>gắn cờ"]
        TRIP["Trip / GPS / Event<br/>đã ẩn danh"]
        POL["Policy<br/>metadata + documents"]
    end

    subgraph FE["Giao diện"]
        DW["Driver Web / WebView<br/>nộp giải trình"]
        RW["Reviewer Web<br/>danh sách + chi tiết"]
    end

    subgraph API["Backend API (FastAPI)"]
        AUTH["Session + phân quyền<br/>theo hồ sơ"]
        CASES["/cases/{id}<br/>/history"]
        EVID["/cases/{id}/evidence<br/>upload + kiểm tra"]
        EXPL["/cases/{id}/explanations<br/>idempotency + version"]
        ANAL["/cases/{id}/analyses<br/>job 202"]
        REV["/cases/{id}/reviews<br/>duyệt có lý do"]
    end

    subgraph CORE["Lõi xử lý"]
        SNAP["Snapshot theo<br/>case_version"]
        OCR["OCR adapter<br/>OK / UNREADABLE / N/A / ERROR"]
        FACT["Fact checker (code)<br/>facts / conflicts / missing"]
        RETR["Retrieval theo clause<br/>lọc scope + hiệu lực"]
        ASSESS["Assessor / Agent<br/>assessment JSON"]
        VAL["Validator<br/>schema + source_ref"]
    end

    subgraph DATA["Lưu trữ"]
        DB[("SQLite/Postgres<br/>cases, versions,<br/>analyses, reviews")]
        FILES[("Evidence store<br/>sha256 + MIME")]
        IDX[("Policy index<br/>clause_id + version")]
    end

    RULE -->|"case + flag"| CASES
    TRIP --> CASES
    POL --> IDX

    DW -->|"text + evidence_ids"| EXPL
    DW -->|"file"| EVID
    EVID --> FILES
    EXPL --> DB
    CASES --> DB
    RW -->|"xem + quyết định"| REV

    EXPL -->|"case_version mới"| SNAP
    SNAP --> OCR
    SNAP --> FACT
    IDX --> RETR
    FACT --> ASSESS
    OCR --> ASSESS
    RETR --> ASSESS
    ASSESS --> VAL
    VAL -->|"SUCCEEDED"| DB
    VAL -->|"FAILED / STALE"| DB
    DB --> RW
    REV --> DB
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
    actor D as Tài xế
    participant W as Driver Web
    participant API as Backend API
    participant DB as Store
    participant Q as Analysis Worker
    participant O as OCR Adapter
    participant F as Fact Checker
    participant P as Policy Retriever
    participant A as Assessor
    actor R as Chuyên viên

    D->>W: Nhập giải trình + chọn ảnh
    W->>API: POST /cases/{id}/evidence (multipart)
    API->>API: Kiểm tra MIME thật, size, sha256, quyền hồ sơ
    API->>DB: Lưu evidence + manifest
    API-->>W: evidence_id

    W->>API: POST /cases/{id}/explanations<br/>text + evidence_ids + expected_case_version<br/>Idempotency-Key
    alt case_version lệch
        API-->>W: 409 Conflict
    else hợp lệ
        API->>DB: Tạo explanation version mới, tăng case_version
        API-->>W: 201 explanation_id + case_version mới
    end

    D->>W: Hoàn tất
    W->>API: POST /cases/{id}/analyses (expected_case_version)
    API->>DB: Tạo analysis QUEUED + snapshot case_version
    API-->>W: 202 analysis_id

    Q->>DB: Lấy snapshot (case + trip + GPS + events + explanation + evidence)
    Q->>O: OCR evidence (nếu có)
    O-->>Q: status + fields + bbox + source_ref
    Q->>F: Tính facts / conflicts / missing
    F-->>Q: facts có source_ref, claims tách riêng
    Q->>P: Retrieve policy theo scope + thời điểm
    P-->>Q: top-5 clause + version + source_ref (hoặc rỗng)
    Q->>A: Tổng hợp assessment
    A-->>Q: SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE
    Q->>Q: Validate schema + source_ref + policy version

    alt case_version đã đổi trong lúc chạy
        Q->>DB: analysis = STALE
    else hợp lệ
        Q->>DB: analysis = SUCCEEDED + kết quả
    end

    R->>API: GET /analyses/{analysis_id}
    API-->>R: Kết quả + facts/claims/conflicts/missing/policy/draft
    R->>API: POST /cases/{id}/reviews<br/>decision + reasons + analysis_id + expected_case_version
    alt analysis STALE hoặc version lệch
        API-->>R: 409 Conflict
    else hợp lệ
        API->>DB: Ghi review + actor từ session
        API-->>R: 201
    end
```

### 3.3 Trách nhiệm từng bước trong lõi

| Bước | Đầu vào | Đầu ra | Quy tắc |
|---|---|---|---|
| Snapshot | `case_version` | Bản sao bất biến của hồ sơ | Mọi analysis trỏ đúng version; đổi version → `STALE` |
| OCR | Ảnh/PDF trong manifest | `OK` / `UNREADABLE` / `NOT_APPLICABLE` / `ERROR` + fields/bbox | `UNREADABLE` ≠ "nội dung không tồn tại"; `ERROR` là lỗi kỹ thuật, được retry |
| Fact checker | Trip, GPS, events, explanation | `facts[]`, `unverified_claims[]`, `conflicts[]`, `missing_information[]` | So sánh bằng code; mỗi fact có `source_ref`; claim tài xế không thành fact |
| Policy retrieval | `tenant_id`, `market`, `use_case_code`, thời điểm | Top-5 clause + `clause_id`/`version`/`source_ref` | Lọc scope **trước** khi rank; không có clause phù hợp → trả rỗng (no-answer gating) |
| Assessor | Facts + claims + conflicts + missing + policy | Assessment JSON | Chỉ dùng dữ liệu được cấp; thiếu căn cứ → `INSUFFICIENT_EVIDENCE` |
| Validator | Assessment JSON | `SUCCEEDED` hoặc `FAILED` | Schema hợp lệ, mọi `source_ref` tồn tại/đúng quyền, policy đúng version |
| Review | Analysis + quyết định | `REVIEW_COMPLETED` hoặc `NEEDS_MORE_INFORMATION` | Actor lấy từ session server; duyệt phải kèm `analysis_id` |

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
    [*] --> AWAITING_EXPLANATION: Hồ sơ bị gắn cờ
    AWAITING_EXPLANATION --> SUBMITTED: Tài xế nộp giải trình
    SUBMITTED --> ANALYZING: Chuyên viên/worker tạo analysis
    ANALYZING --> PENDING_REVIEW: Analysis SUCCEEDED
    ANALYZING --> SUBMITTED: Analysis FAILED (lỗi kỹ thuật)
    PENDING_REVIEW --> REVIEW_COMPLETED: ACCEPT_DRAFT / EDIT_DRAFT
    PENDING_REVIEW --> NEEDS_MORE_INFORMATION: REQUEST_MORE_INFORMATION
    NEEDS_MORE_INFORMATION --> SUBMITTED: Tài xế nộp version mới
    REVIEW_COMPLETED --> [*]
```

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'fontFamily': '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif' }}}%%
stateDiagram-v2
    state "Analysis job (tách khỏi trạng thái hồ sơ)" as JOB {
        [*] --> QUEUED
        QUEUED --> RUNNING
        RUNNING --> SUCCEEDED
        RUNNING --> FAILED: lỗi tool/schema
        RUNNING --> STALE: case_version đổi
        SUCCEEDED --> STALE: case_version đổi
    }
```

**Bất biến:** lỗi kỹ thuật (`FAILED`) **không** được ghi thành `INSUFFICIENT_EVIDENCE`; `STALE` không được duyệt.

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
10. `case_version` đổi → analysis `STALE`; duyệt phải kèm `analysis_id` + `expected_case_version`.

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
