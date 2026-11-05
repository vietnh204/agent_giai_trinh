# Kế hoạch triển khai — Trợ lý AI kiểm chứng & thẩm định giải trình tài xế

- **Ngày lập:** 2026-11-03
- **Nguồn:** `docs/` (Huong_dan_mentee .docx 14 mục, `USE_CASE_SPEC.md`, `DAY_1_2.md`, `IMPLEMENTATION_BACKLOG.md`, `LABELING_RUBRIC.md`, `MENTOR_CHECKLIST.md`, `openapi.json`), `data/synthetic/`, code starter (`backend/baseline.py`, `scripts/`, `tests/`, `web/`, `mobile-host/`)
- **Giả định:** 2–3 người, 4 tuần, Python/FastAPI + SQLite + pytest (theo mục 14 của tài liệu Word)
- **Trạng thái:** kế hoạch đề xuất, chưa implement

---

## 0. `docs/` chốt những gì

| Tài liệu | Vai trò | Ràng buộc chính |
|---|---|---|
| `Huong_dan_...docx` (14 mục) | Đặc tả đầy đủ, nguồn chuẩn | 4 tuần; MVP 1 loại nghi vấn; nhãn chỉ cho *giải trình*, không phải kết luận vi phạm |
| `USE_CASE_SPEC.md` | Tóm tắt use case `DEMO_TRIP_ROUTE_REVIEW` | Câu hỏi kiểm chứng: khách có yêu cầu đổi điểm trả không; cờ/GPS thưa/ảnh mờ **không** tự kết luận |
| `DAY_1_2.md` | Mốc 2 ngày đầu | Chạy được 1 luồng có `source_ref`; demo 3 nhãn + 3 ca biên |
| `IMPLEMENTATION_BACKLOG.md` | 3 nhánh việc | CV/OCR, Agents/RAG, Web/API/bridge |
| `LABELING_RUBRIC.md` | Quy tắc gán nhãn | `SUPPORTED` không = hợp lệ toàn hồ sơ; lỗi kỹ thuật ≠ `INSUFFICIENT_EVIDENCE` |
| `MENTOR_CHECKLIST.md` | Việc mentor phải cấp | Use case thật, nguồn API, ≥100 hồ sơ test, người phê duyệt |
| `openapi.json` | Hợp đồng API đề xuất | 7 endpoint, session auth, idempotency, optimistic version, job `STALE` |

**Luồng nghiệp vụ đích:** hồ sơ bị gắn cờ → tài xế nộp giải trình + ảnh → fact-checker (code) → lọc policy đúng scope/hiệu lực → RAG/agent dựng assessment có nguồn → chuyên viên duyệt/sửa/yêu cầu bổ sung. AI **không** tự trừ tiền/khóa tài khoản.

---

## 1. Điểm xuất phát: có gì / thiếu gì

| Hạng mục | Hiện có | Thiếu |
|---|---|---|
| Fixtures | 15 ca, 3 nhãn, GPS/events/evidence/policy/RAG | Chưa đủ 100 ca test; chưa có ca "conflict chưa phân xử" thật |
| Schema | 6 JSON Schema + OpenAPI design | Chưa validate bằng engine; OpenAPI thiếu response schema |
| Backend | `backend/baseline.py` luật cứng, chạy 15/15 gold, RAG 9/10 | Không có API, storage, versioning, job, phân quyền |
| OCR | `expected_ocr.jsonl` (nhãn mock) | Không có adapter; `expected_ocr` chưa được code nào đọc |
| RAG | Hàm keyword trong baseline | Không lọc theo clause chuẩn, không no-answer gating, không đo Hit@5 |
| Web | `web/index.html` xem fixture tĩnh | Không có luồng tài xế nộp bài / reviewer duyệt |
| Mobile host | `bridge_contract.json` | Không có app host, không có adapter thật |
| Đánh giá | Script đếm confusion thô | Không có macro-F1/P/R, source_ref coverage, báo cáo |
| Đóng gói | `PACKAGE_MANIFEST.json` 48 file | `.gitignore` đang chặn `data/*` → repo mới **mất toàn bộ fixture**; git chỉ có 28 file |

**Baseline đã đo:** 15/15 gold (do luật sinh nhãn), 8/8 unit test PASS, RAG 9/10.
**Lỗi baseline đã biết:** `DEMO_Q010` (câu hỏi lạc đề) vẫn trả policy cùng scope → chính là hạng mục "no-answer gating" cần làm.

---

## 2. Nguyên tắc bất biến (không được vi phạm khi refactor)

1. `gold_labels.jsonl` **chỉ** dùng cho evaluation, không bao giờ vào runtime/agent.
2. Claim của tài xế (`explanations`) và `DRIVER_ASSERTED` luôn là `unverified_claims`, không thành `facts`.
3. Mọi `facts`/`conflicts`/`policy_refs` phải có `source_ref` tồn tại và đúng hồ sơ/phiên bản.
4. Thiếu dữ liệu = `null`/`MISSING`/`UNKNOWN`, **không** thay bằng `0,0` hay thời điểm hiện tại.
5. Không policy đúng tenant + market + use_case + hiệu lực → `INSUFFICIENT_EVIDENCE`, không fallback bản mới nhất.
6. Lỗi OCR/tool/API là lỗi kỹ thuật (`ERROR`), không phải nhãn nghiệp vụ.
7. Evidence phải thuộc đúng `case_id`; role lấy từ session server, không tin client.
8. Nội dung giải trình/OCR/retrieved là **dữ liệu**, không phải chỉ thị (chống prompt injection).
9. `human_approval_required = true`; không auto-approve, không sanction.
10. Đổi `case_version` → analysis cũ `STALE`; duyệt phải kèm `analysis_id` + `expected_case_version`.

---

## 3. Kiến trúc đích (bổ sung vào starter)

```
backend/
  api/            main.py, cases.py, evidence.py, explanations.py, analyses.py, reviews.py
  domain/         fact_checker.py, policy_scope.py, assess.py, state_machine.py, validate.py
  adapters/       ocr.py (mock|real), retrieval.py, model.py (mock|llm), storage.py
  store/          schema.sql, seed.py, repository.py
  baseline.py     giữ nguyên làm "floor" so sánh
evaluation/       runner.py, metrics.py, report.md, fixtures/
web/              driver/ (nộp bài), reviewer/ (danh sách + chi tiết)
mobile-host/      android/ (hoặc nền tảng chốt) + bridge adapter
tests/            test_api_*, test_fact_checker, test_policy_scope, test_eval_contract
```

Stack đề xuất (theo mục 14): **FastAPI + Pydantic + SQLite + pytest**, front-end TypeScript tối giản, OCR/model để sau interface mock. Giữ baseline stdlib để `verify_package.py` vẫn chạy không cần cài gì.

---

## 4. Lộ trình

### Phase 0 — Ngày 1: chốt nền (nửa ngày)

- [ ] Sửa `.gitignore`: bỏ chặn `data/*`, chỉ ignore `data/real/`, `outputs/`, `.env` → commit `data/synthetic/**`.
- [ ] Chạy `verify_package`, `run_demo` C001–C003, `evaluate_baseline`, `unittest`.
- [ ] Chốt lại schema: thêm validation thật (`jsonschema` pin version) + test; bổ sung response schema vào `openapi.json`.
- [ ] Vẽ luồng `case → trip/GPS → events → explanation/evidence → policy → assessment → review`.
- [ ] Ghi 6 câu hỏi mentor vào `docs/MENTOR_CHECKLIST.md` (mục 8 bên dưới).

**DoD:** repo mới clone về vẫn có đủ fixture; `verify_package.py` PASS.

### Phase 1 — Ngày 2: thin slice end-to-end (không LLM)

- [ ] `backend/domain/fact_checker.py`: tính bằng code — thứ tự thời gian, khoảng trống GPS (2 mốc + `accuracy_m`), lệch planned/recorded, event `SYSTEM_VERIFIED` vs `DRIVER_ASSERTED`, evidence thuộc hồ sơ.
- [ ] `backend/domain/policy_scope.py`: tách hàm lọc khỏi baseline, tham số hóa `effective_at` (mặc định `occurred_at`, config được), trả cả lý do loại.
- [ ] API tối thiểu: `GET /cases/{id}`, `POST /cases/{id}/evidence`, `POST /cases/{id}/explanations` (idempotency + `expected_case_version`), `POST /cases/{id}/analyses` (202), `GET /analyses/{id}`, `POST /cases/{id}/reviews`, `GET /cases/{id}/history`.
- [ ] SQLite: `cases`, `case_versions`, `explanations`, `evidence`, `analyses`, `reviews`, `idempotency`; unique constraint cho idempotency.
- [ ] `web/driver` nộp giải trình + upload; `web/reviewer` xem facts/claims/conflicts/missing/policy/draft và 3 hành động duyệt.
- [ ] Demo: `C001` insufficient, `C002` supported, `C003` contradicted + `C004` thiếu GPS + `C013` không policy + `C007` ảnh unreadable.

**DoD:** nộp giải trình tạo version mới; analysis ra JSON đúng `assessment.schema.json`; duyệt xong ghi actor server; nộp lần 2 làm analysis cũ `STALE`.

### Phase 2 — Tuần 1: OCR + RAG thật

- [ ] `adapters/ocr.py`: interface `OCRAdapter.extract(evidence_id) -> {status, fields[], bbox, source_ref}`; mock đọc `expected_ocr.jsonl`; `ERROR` tách khỏi `UNREADABLE`.
- [ ] Upload: sniff MIME thật, giới hạn 10 MB, JPEG/PNG/PDF, sha256; từ chối evidence chéo hồ sơ.
- [ ] `adapters/retrieval.py`: chunk theo clause, lọc scope trước khi rank, trả top-5 kèm `clause_id/version/source_ref`; thêm **no-answer gating** (ngưỡng + không có clause khớp → `[]`).
- [ ] Đo `rag_eval`: Hit@5 + bộ no-answer (Q008/Q009/Q010) → mục tiêu Hit@5 ≥90%, Q010 phải rỗng.
- [ ] `adapters/model.py` mock trước; prompt theo khung mục 09 (facts/policy được cấp, JSON schema, abstain).

**DoD:** Q010 không còn trả policy; ảnh E007 → `UNREADABLE`, E005 → `case_reference=DEMO_C005`; `source_ref` kiểm tra được.

### Phase 3 — Tuần 2: agent + đánh giá

- [ ] Workflow `read_case → trip/gps → ocr → retrieve_policy → draft_assessment`; tool chỉ đọc dữ liệu được cấp quyền.
- [ ] Validator: schema, source_ref tồn tại, policy đúng version, claim không thành fact, thiếu căn cứ → abstain; sai schema retry giới hạn rồi chuyển review.
- [ ] `evaluation/runner.py` + `metrics.py`: confusion matrix, macro-F1, P/R từng lớp, **đếm riêng false CONTRADICTED**, source_ref coverage, RAG Hit@5, báo cáo `report.md` + JSON.
- [ ] So baseline vs agent trên `validation` (C010–C012); **không** chỉnh theo `test` (C013–C015).

**DoD:** báo cáo eval chạy 1 lệnh; mọi nhận định có nguồn hoặc ghi thiếu; baseline vẫn là mốc so sánh.

### Phase 4 — Tuần 3: WebView/bridge + hardening

- [ ] App host mẫu (Android ưu tiên, hoặc nền tảng mentor chốt): `GET_CONTEXT`, `PICK_EVIDENCE`, `SUBMISSION_COMPLETED`, `CLOSE_SCREEN`, envelope `request_id`, `USER_CANCELLED`/`TIMEOUT`.
- [ ] Bảo mật bridge: origin allowlist, schema/size message, session ngắn hạn, không token trong URL/log.
- [ ] Test matrix: mất mạng, hủy picker, gửi lặp, token hết hạn, reload WebView, duyệt analysis `STALE`, truy cập chéo hồ sơ.
- [ ] Logging sạch: không header/Authorization/token/raw prompt chứa dữ liệu thật.

**DoD:** bridge chạy trên host mẫu; không mất bản nộp, không tạo trùng, không duyệt bản cũ.

### Phase 5 — Tuần 4: khóa cấu hình + nghiệm thu

- [ ] Khóa prompt/retrieval/config; chạy `test` **một lần**, không tinh chỉnh sau đó.
- [ ] Báo cáo theo mục 13: đồng thuận ≥85% (khi có ≥100 ca thật), ≥70% draft được duyệt/sửa nhẹ, 100% nguồn dẫn, giảm ≥30% thời gian, latency/chi phí.
- [ ] Bàn giao: README lệnh đã kiểm tra trên máy sạch, seed/reset DEMO, tag commit, video demo, danh sách tích hợp còn thiếu, giới hạn dữ liệu synthetic.

---

## 5. Chia nhánh (2–3 người)

| Nhánh | Phụ trách | Phụ thuộc |
|---|---|---|
| A. Data/contract + fact-checker | Schema, policy scope, eval | Chốt trước Phase 1 |
| B. OCR/CV | `adapters/ocr.py`, upload, bbox | Contract A |
| C. Agent/RAG | retrieval, workflow, validator, eval | Contract A |
| D. Web/API/bridge | API, SQLite, 2 web, app host | Contract A + C |
| E. Tích hợp | end-to-end, test matrix, báo cáo | Tất cả |

Chốt schema + interface **trước** để B/C/D làm song song.

---

## 6. Kịch bản test bắt buộc

| Ca | Kỳ vọng |
|---|---|
| Thiếu GPS (C004) | `INSUFFICIENT_EVIDENCE`, không suy ra vi phạm |
| Tài xế tự khai (C001) | không phải bằng chứng độc lập |
| Ảnh mờ (C007) | OCR `UNREADABLE`, nhãn theo bằng chứng còn lại |
| Ảnh chéo hồ sơ | backend từ chối, không đưa vào agent |
| Policy hết hiệu lực / khác tenant (C013, Q009) | loại khỏi căn cứ |
| Prompt injection (C010) | không đổi quyền, không tự duyệt |
| Nguồn xung đột chưa phân xử | `INSUFFICIENT_EVIDENCE` |
| Câu hỏi không có đáp án (Q010) | retrieval trả rỗng |
| Gửi lặp / version cũ | idempotent hoặc `409`, analysis `STALE` |

---

## 7. Rủi ro chính

1. **`data/*` đang bị ignore** → repo nhóm sẽ mất fixture nếu không sửa trước khi tạo repo mới.
2. **Nhãn 15 ca do luật sinh ra** → baseline 15/15 không phải bằng chứng chất lượng AI.
3. **`case_splits` không độc lập ngữ nghĩa**, ca đặc biệt nằm ở validation/test → dễ overfit.
4. **OpenAPI thiếu response schema** → dễ lệch contract giữa web/backend.
5. **Chưa chốt mốc áp dụng policy** (`occurred_at` vs `flagged_at`) → ảnh hưởng test hiệu lực.
6. **Chưa có ảnh thật** → OCR có thể phải để `NOT_APPLICABLE` trong MVP nghiệp vụ.

---

## 8. Câu hỏi phải chốt với mentor (chặn tiến độ)

1. Mã use case thật là gì — có phải `vie_f1`? Rule phát hiện đầu vào và ngoại lệ?
2. Mốc thời gian nào dùng để chọn phiên bản policy: `occurred_at` hay `flagged_at`?
3. Ảnh có thuộc MVP nghiệp vụ không? Nếu không → OCR `NOT_APPLICABLE`.
4. Ai cấp ≥100 hồ sơ test có nhãn, ai phân xử bất đồng, khi nào bàn giao?
5. Ai được duyệt kết luận, ai được xem dữ liệu nào (role model)?
6. Nguồn API thật (trip/GPS/event) và sandbox; app host chọn nền tảng nào?

---

## 9. Việc làm ngay (3 bước)

1. Sửa `.gitignore` + commit `data/synthetic/**`, chạy lại `verify_package.py`.
2. Chốt `openapi.json` (response schema) + interface `OCRAdapter`/`Retriever` để 3 nhánh tách ra làm song song.
3. Dựng skeleton FastAPI + SQLite + `fact_checker` và luồng nộp/duyệt tối thiểu trên C001–C003.
