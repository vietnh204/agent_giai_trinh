# PRD: Trợ lý AI kiểm chứng và thẩm định giải trình tài xế

## Thông Tin Chung

| Hạng mục | Nội dung |
|---|---|
| Mã dự án | III.B.1 |
| Thời gian | 5 tuần |
| Nhân sự | 2 người |
| Phạm vi MVP | 01 use case vi phạm tài xế lỗi thông thường |
| Người dùng | Tài xế và chuyên viên xử lý giải trình |
| Sản phẩm | Web tài xế trong WebView, Web chuyên viên, Backend/API, AI Verification và AI Decisioning |

### Phân công

| Thành viên | Phần sản phẩm | Phần AI |
|---|---|---|
| Người 1 | Web tài xế, WebView bridge, upload, API giải trình | OCR và kiểm chứng giải trình với dữ liệu chuyến/GPS |
| Người 2 | Web chuyên viên, workflow và trạng thái hồ sơ | RAG chính sách, đề xuất kết luận và đánh giá |

Hai người cùng thiết kế API contract, tích hợp end-to-end, kiểm thử và tài liệu bàn giao.

## Tổng Quan & Mục Tiêu

### Bài toán

Chuyên viên hiện phải đọc giải trình, kiểm tra bằng chứng, đối chiếu dữ liệu chuyến/GPS, tra cứu quy định và soạn kết luận thủ công. Quy trình tốn thời gian và có thể thiếu nhất quán.

### Mục tiêu MVP

Xây dựng luồng:

> Tài xế gửi giải trình trong WebView → AI kiểm chứng bằng chứng → RAG tra cứu chính sách → AI đề xuất kết luận → chuyên viên duyệt hoặc yêu cầu bổ sung.

### KPI mục tiêu

| Chỉ số | Mục tiêu |
|---|---:|
| Hồ sơ đánh giá có nhãn | ≥100 |
| Đồng thuận AI và chuyên viên | ≥85% |
| Dự thảo không sửa hoặc chỉ sửa câu chữ | ≥70% |
| Nhận định có nguồn dẫn hoặc cờ thiếu bằng chứng | 100% |
| Giảm thời gian rà soát trung vị | ≥30% |
| Hồ sơ trùng do gửi lại | 0 |

Các KPI chất lượng phụ thuộc vào việc dữ liệu, nhãn và chính sách được cung cấp đúng hạn.

### Nguyên tắc

- Chuyên viên quyết định cuối cùng.
- AI không kết luận khi thiếu dữ liệu.
- Mọi kết luận phải có bằng chứng và nguồn chính sách.
- Lưu phiên bản model, prompt và chính sách.
- Các AI service trao đổi bằng JSON theo schema thống nhất.

## Phạm Vi & Giả Định

### Trong phạm vi

- 01 use case có quy định rõ và dữ liệu chuyến/GPS để kiểm chứng.
- Web mobile cho tài xế và Web chuyên viên.
- Bridge hỗ trợ chụp ảnh, chọn ảnh và đóng màn hình.
- Upload nhiều ảnh, retry và chống gửi trùng.
- OCR baseline cho 1 đến 2 loại chứng từ.
- AI kiểm chứng mâu thuẫn và thông tin thiếu.
- RAG tra cứu đúng phiên bản chính sách.
- AI đề xuất kết luận và mức truy thu theo rule.
- Luồng duyệt, sửa dự thảo và yêu cầu bổ sung.
- App mẫu và API mock nếu chưa có sandbox thật.

### Ngoài phạm vi

- Tích hợp production với Driver App/Admin Portal.
- Nhiều use case hoặc phê duyệt nhiều cấp.
- Phát hiện ảnh giả, nhận diện khuôn mặt.
- Tự động truy thu hoặc khóa tài khoản.
- Fine-tuning mô hình riêng.

### Giả định và phụ thuộc

- Use case, nhãn và rule truy thu được chốt trong tuần 1.
- Có chính sách kèm phiên bản và ngày hiệu lực.
- Có tối thiểu 100 hồ sơ đã gán nhãn từ đầu tuần 2.
- Có API schema hoặc dữ liệu mock cho chuyến/GPS.
- Dữ liệu kiểm thử đã ẩn danh hoặc giả danh hóa.
- Nghiệp vụ có người phân xử các hồ sơ bất đồng.

## Yêu Cầu Nghiệp Vụ

1. **Gửi giải trình:** tài xế nhập nội dung, đính kèm bằng chứng và nhận trạng thái gửi.
2. **Bổ sung thông tin:** chuyên viên nêu rõ yêu cầu; tài xế gửi thêm mà không mất dữ liệu cũ.
3. **Hồ sơ hợp nhất:** chuyên viên xem giải trình, bằng chứng, dữ liệu chuyến/GPS, kết quả AI và nguồn chính sách trên một màn hình.
4. **Kiểm chứng:** AI phân biệt nội dung tự khai, OCR, dữ liệu API và dữ kiện đã xác nhận.
5. **Kết luận:** hỗ trợ `NO_VIOLATION`, `VIOLATION_CONFIRMED`, `NEED_MORE_INFO`, `UNABLE_TO_ASSESS`.
6. **Mức truy thu:** lấy từ rule nghiệp vụ, không để LLM tự tính.
7. **Phê duyệt:** chuyên viên được duyệt, sửa, từ chối hoặc yêu cầu bổ sung; thay đổi nghiệp vụ phải có lý do.
8. **Truy vết:** lưu trạng thái, người thao tác, thời gian, đầu vào/đầu ra AI và các phiên bản liên quan.
9. **Đo lường:** lưu dữ liệu để tính độ đồng thuận, tỷ lệ sửa dự thảo và thời gian xử lý.

## Yêu Cầu Chức Năng (và Các Trường Hợp Kiểm Thử Kỹ Thuật)

### 1. WebView và upload

- Nhận token, `driver_id` và `case_id` từ app mẫu.
- Bridge: `takePhoto()`, `pickImage()`, `closeWebView()`.
- Hỗ trợ JPEG/PNG, tối đa 10 MB/ảnh và 5 ảnh/lượt.
- Có tiến trình upload và retry riêng từng ảnh.
- Sử dụng `Idempotency-Key` để gửi lại không tạo trùng.

**Kiểm thử chính:** token hết hạn, truy cập chéo hồ sơ, từ chối quyền camera, file sai định dạng, mất mạng, retry, request song song và cùng key nhưng payload khác.

### 2. Workflow hồ sơ

```text
DRAFT → SUBMITTED → AI_VERIFYING → AI_DECISIONING
→ READY_FOR_REVIEW → APPROVED

READY_FOR_REVIEW → NEED_MORE_INFO → RESUBMITTED → AI_VERIFYING
```

- Chặn chuyển trạng thái trái phép.
- Dùng optimistic locking khi hai chuyên viên thao tác đồng thời.
- Lưu audit log và không xóa kết quả AI cũ khi chạy lại.

### 3. Verification AI

Đầu vào gồm giải trình, OCR, dữ liệu chuyến và GPS. Đầu ra gồm:

- `verified_facts`
- `contradictions`
- `missing_information`
- `source_errors`
- confidence và nguồn của từng dữ kiện

**Kiểm thử chính:** ảnh mờ, OCR confidence thấp, GPS lỗi, sai múi giờ, output sai schema và nội dung tự khai bị nhận nhầm thành fact.

### 4. RAG và Decisioning AI

- Lọc chính sách theo mã vi phạm, ngày sự kiện và phiên bản hiệu lực.
- `VIOLATION_CONFIRMED` bắt buộc có citation hợp lệ.
- Thiếu bằng chứng phải trả `NEED_MORE_INFO`.
- `recovery_amount` lấy từ rule engine.
- Output sai schema được retry hữu hạn rồi chuyển `UNABLE_TO_ASSESS`.

**Kiểm thử chính:** nhiều phiên bản chính sách, không tìm thấy chính sách, citation không tồn tại, prompt injection và mức truy thu ngoài rule.

### 5. Web chuyên viên

- Danh sách và bộ lọc hồ sơ.
- Chi tiết gồm giải trình, ảnh, OCR, dữ liệu chuyến/GPS, mâu thuẫn, thông tin thiếu, kết luận và citation.
- Cho phép duyệt, sửa dự thảo, thay đổi kết luận hoặc yêu cầu bổ sung.
- Lưu nội dung trước và sau khi sửa.

### API tối thiểu

```http
POST /api/cases/{caseId}/explanations
POST /api/cases/{caseId}/evidence
POST /api/cases/{caseId}/verify-evidence
POST /api/cases/{caseId}/propose-decision
POST /api/cases/{caseId}/request-more-information
POST /api/cases/{caseId}/approve
GET  /api/cases
GET  /api/cases/{caseId}
GET  /api/cases/{caseId}/history
```

## Yêu Cầu Phi Chức Năng

| Nhóm | Yêu cầu chính |
|---|---|
| Hiệu năng | Trang/API thường P95 ≤3 giây; toàn pipeline AI mục tiêu ≤120 giây |
| Tin cậy | Không mất dữ liệu; retry không tạo trùng; AI lỗi không chặn xử lý thủ công |
| Bảo mật | HTTPS, RBAC, chống truy cập chéo, kiểm tra MIME, không log token/ảnh gốc |
| Quyền riêng tư | Ẩn danh dữ liệu đánh giá; chỉ gửi dữ liệu tối thiểu sang AI |
| Giải thích | Hiển thị nguồn dữ kiện và citation; không hiển thị chain-of-thought |
| Bảo trì | Version prompt/model/policy; rule truy thu tách khỏi prompt; có feature flag |
| Quan sát | Theo dõi latency, lỗi AI, retry, citation, thay đổi kết luận và trạng thái hồ sơ |

## Thiết Kế & Trải Nghiệm Người Dùng (UX/UI)

### Tài xế

Luồng tối đa 3 bước:

1. Xem vụ việc và hướng dẫn bằng chứng.
2. Nhập giải trình, chụp/chọn ảnh và theo dõi upload.
3. Kiểm tra, gửi và xem trạng thái.

Khi cần bổ sung, giao diện phải hiển thị rõ chuyên viên đang yêu cầu nội dung gì.

### Chuyên viên

Màn hình chi tiết chia thành:

1. Hồ sơ và dữ liệu chuyến.
2. Giải trình, ảnh và OCR.
3. Dữ kiện đã kiểm chứng, mâu thuẫn và thông tin thiếu.
4. Kết luận AI, mức truy thu, citation và thao tác phê duyệt.

Nhãn hiển thị ưu tiên: **Đã kiểm chứng**, **Có mâu thuẫn**, **Chưa đủ dữ liệu**, **Nguồn không khả dụng**, **AI đề xuất, cần xác nhận**.

## Kế Hoạch Phát Hành & Đo Lường

| Tuần | Công việc chính | Đầu ra |
|---|---|---|
| 1 | Chốt use case, nhãn, policy, schema; dựng UI/API mock | Hai giao diện chạy bằng mock |
| 2 | WebView, upload, OCR, Verification AI, RAG, Decisioning AI v1 | Các service chạy riêng lẻ |
| 3 | Idempotency, bổ sung bằng chứng, rule truy thu, tích hợp | Demo end-to-end |
| 4 | Kiểm thử và chạy tập hồ sơ có nhãn | Báo cáo baseline |
| 5 | Tối ưu, regression test, tài liệu và bàn giao | MVP nghiệm thu |

### Điều kiện phát hành

- Luồng end-to-end hoạt động.
- Upload retry và chống gửi trùng đạt yêu cầu.
- Citation truy ngược được tới nguồn.
- AI không tự kết luận khi thiếu căn cứ.
- Không có lỗi mất dữ liệu hoặc phân quyền nghiêm trọng.
- Có báo cáo đánh giá và tài liệu vận hành.

### Công thức đo

```text
Đồng thuận phân loại = Số hồ sơ AI và chuyên viên cùng nhãn / Tổng hồ sơ
Tỷ lệ chấp nhận dự thảo = Dự thảo giữ nguyên hoặc chỉ sửa câu chữ / Tổng dự thảo
Citation coverage = Nhận định có citation hợp lệ / Tổng nhận định cần căn cứ
Giảm thời gian = (Trung vị cũ - Trung vị có AI) / Trung vị cũ
```

## Phụ Lục

### JSON contract rút gọn

```json
{
  "case_id": "CASE-001",
  "verified_facts": [],
  "contradictions": [],
  "missing_information": [],
  "proposed_decision": "NEED_MORE_INFO",
  "violation_code": null,
  "recovery_amount": null,
  "confidence": 0.78,
  "draft": "Đề nghị tài xế bổ sung bằng chứng.",
  "citations": [],
  "model_version": "v1",
  "prompt_version": "v1",
  "policy_version": "2026.1"
}
```

### Definition of Done

- Code được review và merge.
- Có test, xử lý lỗi, log và metrics.
- API/schema được tài liệu hóa.
- Luồng liên quan đã kiểm thử tích hợp.
- Không còn lỗi blocker.
