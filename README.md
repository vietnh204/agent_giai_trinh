# Trợ Lý AI Kiểm Chứng & Thẩm Định Giải Trình Tài Xế
> **AI Driver Explanation Verification & Adjudication Assistant (Mã dự án: III.B.1)**  
> Giải pháp AI hỗ trợ chuyên viên vận hành thẩm định khiếu nại/giải trình vi phạm của tài xế thông qua đối chiếu đa nguồn (lời khai, chứng từ hình ảnh, GPS/chuyến đi) và tra cứu chính sách bằng RAG.

---

## 📌 Bối cảnh & Vấn đề

Trong quy trình vận hành dịch vụ gọi xe/giao hàng, khi tài xế phát sinh nghi vấn vi phạm (lỗi cuốc xe, gian lận cước, hủy chuyến bất thường, sai lệch hành trình...), tài xế gửi đơn giải trình kèm hình ảnh chứng từ. Hiện tại, chuyên viên vận hành (Operations/Agent) phải:
1. Đọc và phân loại nội dung giải trình thủ công.
2. Kiểm tra chứng từ (hóa đơn, biên nhận, ảnh chụp sự cố).
3. Mở nhiều hệ thống để đối chiếu log GPS, thời gian và dữ liệu chuyến đi.
4. Tra cứu văn bản chính sách quy chế theo từng thời kỳ hiệu lực.
5. Soạn thảo văn bản phản hồi và tính toán số tiền truy thu (nếu có).

**Hậu quả:** Tốn nhiều thời gian xử lý (kéo dài SLA), tính nhất quán giữa các chuyên viên không đồng đều, dễ bỏ sót dữ liệu đối chiếu hoặc áp dụng sai phiên bản chính sách.

---

## 🎯 Mục tiêu & KPI Đo Lường (MVP 5 Tuần)

Xây dựng hệ thống MVP trong **5 tuần** cho **01 use case vi phạm lỗi thông thường** với triết lý:
> **Human-in-the-loop:** AI đóng vai trò trợ lý tự động hóa kiểm chứng dữ liệu và đề xuất dự thảo; chuyên viên vận hành luôn là người đưa ra quyết định cuối cùng. Không tự động phạt/truy thu trên MVP.

### Chỉ số đánh giá cốt lõi

| Chỉ số (KPI) | Mục tiêu MVP | Ý nghĩa |
|---|:---:|---|
| **Hồ sơ đánh giá có nhãn** | $\ge 100$ | Tập dữ liệu chuẩn hóa làm baseline kiểm định |
| **Độ đồng thuận (AI vs Chuyên viên)** | $\ge 85\%$ | AI và chuyên viên ra cùng một phân loại kết luận |
| **Tỷ lệ giữ nguyên dự thảo kết luận** | $\ge 70\%$ | Chuyên viên duyệt mà không cần sửa hoặc chỉ sửa câu chữ |
| **Citation Coverage (Trích dẫn nguồn)** | $100\%$ | Toàn bộ nhận định kết luận đều có trích dẫn điều khoản chính sách hoặc gắn cờ thiếu chứng cứ |
| **Giảm thời gian xử lý trung vị** | $\ge 30\%$ | Tiết kiệm thời gian rà soát hồ sơ của chuyên viên |
| **Tỷ lệ trùng hồ sơ do gửi lại** | $0\%$ | Đảm bảo tính Idempotency khi mạng chập chờn / tài xế bấm gửi nhiều lần |

---

## 🏗️ Kiến trúc Hệ thống & Luồng Xử Lý

### 1. Luồng hoạt động End-to-End

```mermaid
flowchart TD
    A["Tài xế nhận thông báo vi phạm"] --> B["Mở WebView trên Driver App"]
    B --> C["Nhập giải trình & chụp/chọn ảnh chứng từ"]
    C --> D["Upload ảnh có Retry & Idempotency-Key"]
    D --> E["Backend ghi nhận hồ sơ: SUBMITTED"]
    
    subgraph AI Pipeline
        E --> F["AI Verification Service"]
        F --> F1["OCR trích xuất chứng từ"]
        F --> F2["Đối chiếu lời khai vs Dữ liệu chuyến/GPS"]
        F --> F3["Xác định: verified_facts, contradictions, missing_info"]
        
        F3 --> G["AI Decisioning & RAG Service"]
        G --> G1["RAG tra cứu chính sách theo mã vi phạm & ngày hiệu lực"]
        G --> G2["Đề xuất kết luận (NO_VIOLATION, VIOLATION_CONFIRMED...)"]
        G --> G3["Tính mức truy thu theo Business Rule Engine (không để LLM tự tính)"]
        G --> G4["Tạo dự thảo kết luận kèm Citations"]
    end
    
    G4 --> H["Trạng thái: READY_FOR_REVIEW"]
    
    subgraph Chuyên viên vận hành
        H --> I["Specialist Web Portal (Màn hình hợp nhất)"]
        I --> J{"Chuyên viên thẩm định"}
        J -- "Duyệt / Sửa dự thảo" --> K["APPROVED / Phản hồi tài xế"]
        J -- "Thiếu chứng cứ" --> L["NEED_MORE_INFO → Yêu cầu tài xế bổ sung"]
    end
    
    L --> B
```

### 2. Vòng đời Trạng thái Hồ sơ (State Machine)

```
[DRAFT] 
   └── (Gửi giải trình) ──► [SUBMITTED]
                               └──► [AI_VERIFYING]
                                       └──► [AI_DECISIONING]
                                               └──► [READY_FOR_REVIEW]
                                                       ├── (Phê duyệt) ─────────► [APPROVED]
                                                       └── (Yêu cầu bổ sung) ──► [NEED_MORE_INFO]
                                                                                       │
[READY_FOR_REVIEW] ◄── [AI_DECISIONING] ◄── [AI_VERIFYING] ◄── [RESUBMITTED] ◄────────┘
```

- **Optimistic Locking:** Chặn xung đột khi hai chuyên viên cùng mở và thao tác trên một hồ sơ.
- **Audit Logging:** Lưu trữ toàn bộ lịch sử thay đổi trạng thái, người thao tác, diff trước/sau khi sửa và phiên bản prompt/model/policy.

---

## 🧩 Các Phân Hệ Chính

| Phân hệ | Công nghệ / Nền tảng | Chức năng chính |
|---|---|---|
| **Driver WebView** | HTML5/React Mobile Web | - Nhúng trong app tài xế qua JSBridge (`takePhoto`, `pickImage`, `closeWebView`).<br>- Giới hạn tối đa 5 ảnh/lượt, 10MB/ảnh (JPEG/PNG).<br>- Upload từng ảnh có retry và chống gửi trùng (`Idempotency-Key`). |
| **Specialist Web Portal** | React/Next.js hoặc Vue Dashboard | - Màn hình hợp nhất: hiển thị lời khai, ảnh gốc + kết quả OCR, log chuyến đi/GPS, facts đã kiểm chứng, cảnh báo mâu thuẫn/thiếu dữ liệu.<br>- Giao diện duyệt, chỉnh sửa dự thảo kết luận, yêu cầu bổ sung bằng chứng. |
| **Backend API Service** | Python (FastAPI) / Node.js | - Quản lý hồ sơ, điều phối state machine, tích hợp Object Storage lưu ảnh.<br>- Thực thi Rule Engine tính toán mức truy thu chuẩn theo chính sách nội bộ. |
| **AI Verification Engine** | OCR + LLM (Gemini/OpenAI) | - Bóc tách thông tin từ ảnh chụp chứng từ (OCR baseline).<br>- Phân định rạch ròi giữa **lời khai tự báo**, **dữ liệu OCR**, **dữ liệu GPS/chuyến** và **dữ kiện đã xác minh** (`verified_facts`). |
| **RAG & Decisioning Engine** | Vector DB + LLM + Rule Engine | - Semantic Search chính sách nội bộ với metadata filtering (mã vi phạm, phiên bản, ngày hiệu lực).<br>- Đưa ra 1 trong 4 kết luận: `NO_VIOLATION`, `VIOLATION_CONFIRMED`, `NEED_MORE_INFO`, `UNABLE_TO_ASSESS`.<br>- Bắt buộc kèm citation chính xác (không hallucinate). |

---

## 📋 Đặc Tả Hợp Đồng Dữ Liệu (JSON Contract)

Kết quả trả về từ pipeline AI tuân thủ schema thống nhất:

```json
{
  "case_id": "CASE-20261102-001",
  "verified_facts": [
    {
      "fact": "Tài xế dừng tại điểm đón lúc 14:02:15, chờ 10 phút 12 giây",
      "source": "GPS_LOG",
      "confidence": 0.98
    },
    {
      "fact": "Biên lai thanh toán phí cầu đường hiển thị số tiền 35.000 VNĐ",
      "source": "RECEIPT_OCR",
      "confidence": 0.92
    }
  ],
  "contradictions": [
    {
      "claim": "Tài xế khai kẹt phà 45 phút",
      "actual": "Dữ liệu GPS cho thấy xe vẫn di chuyển đều với vận tốc 32 km/h",
      "severity": "HIGH"
    }
  ],
  "missing_information": [
    "Ảnh chụp đồng hồ hiển thị quãng đường cuốc xe"
  ],
  "proposed_decision": "NEED_MORE_INFO",
  "violation_code": "VIO_UNREASONABLE_DELAY",
  "recovery_amount": null,
  "confidence": 0.85,
  "draft": "Căn cứ vào dữ liệu định vị, xe vẫn di chuyển trong khung giờ giải trình. Đề nghị tài xế cung cấp thêm bằng chứng xác thực sự việc.",
  "citations": [
    {
      "policy_id": "POL_TRIP_DISPUTE_2026",
      "version": "2026.1",
      "clause": "Điều 4.2 - Quy định về căn cứ dừng chờ bất khả kháng"
    }
  ],
  "model_version": "gemini-1.5-pro",
  "prompt_version": "v1.2",
  "policy_version": "2026.1"
}
```

### Danh mục API Tối Thiểu

```http
POST /api/cases/{caseId}/explanations            # Tài xế gửi lời giải trình
POST /api/cases/{caseId}/evidence                # Upload chứng từ / hình ảnh
POST /api/cases/{caseId}/verify-evidence         # Kích hoạt pipeline kiểm chứng AI
POST /api/cases/{caseId}/propose-decision        # Kích hoạt RAG & đề xuất kết luận
POST /api/cases/{caseId}/request-more-info       # Chuyên viên yêu cầu bổ sung thông tin
POST /api/cases/{caseId}/approve                 # Chuyên viên phê duyệt kết luận
GET  /api/cases                                  # Danh sách hồ sơ & bộ lọc
GET  /api/cases/{caseId}                         # Chi tiết hồ sơ tích hợp
GET  /api/cases/{caseId}/history                 # Lịch sử thao tác & audit log
```

---

## 📅 Kế Hoạch 5 Tuần & Phân Công Nhân Sự

Dự án gồm **2 kỹ sư full-stack/AI** phối hợp chặt chẽ:

| Tuần | Trọng tâm | Thành viên 1 (Driver Web & Verification AI) | Thành viên 2 (Portal & Decisioning AI) | Đầu ra tuần |
|:---:|---|---|---|---|
| **W1** | **Chuẩn bị & Contract** | Dựng WebView mock, JSBridge contract, schema ảnh | Dựng UI Specialist mock, workflow states, schema RAG | Mock UI chạy thông suốt, thống nhất schema |
| **W2** | **Core Functions v1** | Tích hợp upload ảnh + OCR baseline + đối chiếu GPS | Vector DB ingestion policy + Prompt Decisioning v1 | Các service AI chạy độc lập |
| **W3** | **Tích hợp End-to-End** | Hoàn thiện retry, Idempotency-Key, gửi bổ sung ảnh | Rule engine truy thu, optimistic locking, audit trail | Bản Demo End-to-End hoàn chỉnh |
| **W4** | **Kiểm thử & Đánh giá** | Test kỹ thuật (mạng yếu, ảnh hỏng, sai timezone...) | Chạy đánh giá trên $\ge 100$ hồ sơ gán nhãn thực tế | Báo cáo Baseline KPI (độ đồng thuận, citation...) |
| **W5** | **Tối ưu & Nghiệm thu** | Fix lỗi regression, tối ưu latency pipeline | Hoàn thiện tài liệu OpenAPI, runbook, bàn giao | Nghiệm thu MVP & bàn giao hệ thống |

---

## 🔒 Yêu Cầu Bảo Mật & Phi Chức Năng (NFR)

1. **Bảo mật dữ liệu (Data Privacy & PII):**
   - Không đưa thông tin nhạy cảm định danh cá nhân (PII) không cần thiết vào prompt của LLM.
   - Dữ liệu tập đánh giá phải được ẩn danh hoặc giả danh hóa.
   - Phân quyền (RBAC) nghiêm ngặt: chuyên viên chỉ được xem hồ sơ thuộc phạm vi phân công; chặn hoàn toàn truy cập chéo hồ sơ.
2. **Độ tin cậy & Ổn định:**
   - Khi dịch vụ AI gặp sự cố hoặc timeout, hệ thống chuyển trạng thái sang `UNABLE_TO_ASSESS` và cho phép chuyên viên xử lý hoàn toàn thủ công (không làm gián đoạn vận hành).
   - Cơ chế Retry có kiểm soát (exponential backoff) cho upload ảnh và gọi LLM API.
3. **Hiệu năng (Latency):**
   - API thông thường / load trang chuyên viên: $P95 \le 3\text{ giây}$.
   - Toàn bộ pipeline AI (OCR + đối chiếu GPS + RAG + sinh kết luận): mục tiêu $\le 120\text{ giây}$.
4. **Truy vết & Giải thích được (Auditability & Explainability):**
   - Mọi kết luận đều lưu vết chính xác phiên bản model, system prompt, và phiên bản chính sách tại thời điểm ra quyết định.
   - Bắt buộc hiển thị rõ bằng chứng trích dẫn, không hiển thị suy nghĩ nội bộ (chain-of-thought) ra màn hình người dùng.

---

## 📂 Tài Liệu Chi Tiết Dự Án

- 📄 Chi tiết yêu cầu sản phẩm: xem [PRD.md](file:///c:/Users/vietnh52/agent_giai_trinh/PRD.md)
- 📄 Bản tóm tắt dự án & mục tiêu kinh doanh: xem [Project_Brief.md](file:///c:/Users/vietnh52/agent_giai_trinh/Project_Brief.md)
