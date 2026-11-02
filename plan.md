# KẾ HOẠCH TRIỂN KHAI DỰ ÁN (PROJECT MASTER PLAN)
## Dự án: Trợ lý AI kiểm chứng và thẩm định giải trình tài xế (Mã: III.B.1)

---

### 1. TỔNG QUAN DỰ ÁN & MỤC TIÊU CHIẾN LƯỢC

* **Tên dự án:** Trợ lý AI kiểm chứng và thẩm định giải trình tài xế (AI Driver Explanation Adjudication Assistant).
* **Mã dự án:** III.B.1.
* **Thời gian thực hiện:** 5 tuần liên tục (tổng cộng 50 ngày công).
* **Quy mô nhân sự:** 2 kỹ sư full-stack & AI phối hợp toàn diện.
* **Phạm vi MVP:** 01 use case vi phạm lỗi thông thường của tài xế (đầy đủ log GPS, dữ liệu chuyến và chứng từ hình ảnh).
* **Người dùng thụ hưởng:**
  - *Tài xế:* Nhận yêu cầu giải trình, gửi lời khai và chứng từ qua WebView trên Driver App.
  - *Chuyên viên vận hành (Operations/Agent):* Tiếp nhận hồ sơ hợp nhất, đánh giá bằng chứng, đối chiếu chính sách và duyệt kết luận.
* **Mục tiêu cốt lõi:**
  - Xây dựng luồng tự động hóa kiểm chứng dữ liệu giải trình kết hợp nguyên tắc Human-in-the-loop.
  - Hỗ trợ chuyên viên vận hành giảm thiểu thời gian tra cứu, đối chiếu thủ công và soạn thảo văn bản kết luận.
  - Chuẩn hóa việc áp dụng quy chế, chế tài xử lý thông qua RAG có đối chiếu chính xác phiên bản hiệu lực.
* **Nguyên tắc bất biến:**
  1. *Human-in-the-loop:* AI chỉ đóng vai trò trợ lý đề xuất dự thảo; chuyên viên vận hành luôn nắm quyền quyết định cuối cùng.
  2. *Không tự ý trừng phạt:* Bản MVP tuyệt đối không tự động khóa tài khoản hoặc trừ tiền/truy thu của tài xế.
  3. *Fact-based & Citation:* Mọi nhận định vi phạm đều phải có trích dẫn điều khoản chính sách hoặc dữ liệu chứng thực rõ ràng.
  4. *Audit Trail:* Toàn bộ thay đổi dữ liệu, thao tác chuyên viên, prompt và model version đều được lưu vết đầy đủ.

---

### 2. BỘ CHỈ SỐ KPI & TIÊU CHÍ NGHIỆM THU ĐỊNH LƯỢNG

Dự án được đo lường và nghiệm thu dựa trên bộ 6 chỉ số định lượng bắt buộc:

| STT | Chỉ số đo lường (KPI) | Mục tiêu | Phương pháp đo lường & Đánh giá |
|:---:|---|:---:|---|
| 1 | **Tập hồ sơ kiểm thử có nhãn** | $\ge 100$ hồ sơ | Bộ dữ liệu gán nhãn thực tế từ nghiệp vụ làm ground-truth chuẩn hóa. |
| 2 | **Độ đồng thuận (AI vs Chuyên viên)** | $\ge 85\%$ | Tỷ lệ hồ sơ AI đề xuất cùng kết luận phân loại với chuyên viên vận hành. |
| 3 | **Tỷ lệ chấp thuận dự thảo** | $\ge 70\%$ | Tỷ lệ dự thảo được duyệt giữ nguyên hoặc chỉ chỉnh sửa câu chữ nhỏ. |
| 4 | **Độ bao phủ trích dẫn (Citation)** | $100\%$ | Toàn bộ nhận định phải có citation hợp lệ hoặc cờ cảnh báo thiếu chứng cứ. |
| 5 | **Giảm thời gian xử lý trung vị** | $\ge 30\%$ | So sánh thời gian xử lý hồ sơ trung vị trước và sau khi có trợ lý AI. |
| 6 | **Tỷ lệ trùng lặp hồ sơ gửi lại** | $0\%$ | Đảm bảo cơ chế Idempotency chống tạo duplicate khi tài xế submit lại. |

*Công thức tính toán đo lường:*
* $\text{Đồng thuận phân loại} = \frac{\text{Số hồ sơ AI và chuyên viên cùng nhãn}}{\text{Tổng số hồ sơ kiểm thử}} \ge 85\%$
* $\text{Tỷ lệ chấp nhận dự thảo} = \frac{\text{Dự thảo giữ nguyên hoặc chỉ sửa câu chữ}}{\text{Tổng số dự thảo do AI tạo}} \ge 70\%$
* $\text{Tỷ lệ giảm thời gian} = \frac{\text{Thời gian trung vị cũ} - \text{Thời gian trung vị có AI}}{\text{Thời gian trung vị cũ}} \ge 30\%$

---

### 3. PHÂN CÔNG TRÁCH NHIỆM (TEAM ALLOCATION & RACI)

Dự án gồm 2 thành viên phụ trách song song các mảng sản phẩm và AI:

#### Thành viên 1: Phụ trách Phân hệ Tài xế & AI Kiểm chứng
* **Phần Sản phẩm (Product / Driver Web):**
  - Xây dựng WebView trên Mobile dành cho tài xế với thiết kế tối giản (tối đa 3 bước thao tác).
  - Tích hợp JSBridge: xin quyền camera, chụp ảnh trực tiếp (`takePhoto`), chọn ảnh từ thư viện (`pickImage`), đóng WebView (`closeWebView`).
  - Xây dựng module Upload: hỗ trợ tối đa 5 ảnh/lượt, 10MB/ảnh, kiểm tra định dạng MIME (JPEG, PNG).
  - Xử lý upload tuần tự, hiển thị tiến trình từng ảnh, cho phép retry độc lập từng ảnh khi mạng yếu.
  - Hiện thực cơ chế `Idempotency-Key` ngăn chặn gửi trùng lặp giải trình khi tài xế nhấn submit nhiều lần.
* **Phần AI (Verification Engine):**
  - Xây dựng module OCR baseline bóc tách thông tin chứng từ (hóa đơn, biên lai, vé trạm thu phí).
  - Xây dựng Verification AI: đối chiếu lời giải trình với dữ liệu hành trình chuyến đi và tọa độ GPS thực tế.
  - Phân loại rõ ràng dữ liệu đầu ra: lời khai tự báo vs dữ liệu đã xác thực (`verified_facts`) vs mâu thuẫn (`contradictions`).
  - Gắn cờ cảnh báo lỗi nguồn (`source_errors`) khi ảnh mờ, GPS mất kết nối hoặc lệch múi giờ.

#### Thành viên 2: Phụ trách Phân hệ Chuyên viên & AI Đề xuất Kết luận
* **Phần Sản phẩm (Portal / Case Workflow):**
  - Xây dựng Specialist Web Portal: màn hình hợp nhất hồ sơ (dữ liệu cuốc xe, ảnh chứng từ, OCR, kết quả AI, điều khoản quy chế).
  - Quản lý vòng đời trạng thái hồ sơ (State Machine) và cơ chế Optimistic Locking chống xung đột khi duyệt đồng thời.
  - Xây dựng luồng phê duyệt, chỉnh sửa dự thảo kết luận và luồng gửi yêu cầu bổ sung thông tin (`NEED_MORE_INFO`).
  - Lưu trữ Audit Log toàn diện: lịch sử thao tác, mốc thời gian, tài khoản xử lý và sai khác dữ liệu (diff trước/sau).
* **Phần AI (Decisioning & RAG Engine):**
  - Xây dựng hệ thống RAG tìm kiếm chính sách theo mã vi phạm, phiên bản văn bản và ngày hiệu lực sự kiện.
  - Xây dựng Decisioning AI sinh kết luận kèm Citation và Rule Engine tính mức truy thu (tách biệt hoàn toàn khỏi prompt).
  - Thiết kế bộ test đánh giá chất lượng (Evaluation benchmark) chạy tự động trên tập dữ liệu có nhãn.

#### Trách nhiệm chung:
* Thiết kế API contract, JSON schema, tích hợp End-to-End, kiểm thử an toàn bảo mật và lập tài liệu bàn giao.

---

### 4. PHẠM VI DỰ ÁN & QUẢN LÝ PHỤ THUỘC

#### 4.1. Trong phạm vi (In-Scope MVP)
* Triển khai hoàn chỉnh 01 use case vi phạm lỗi thông thường có đầy đủ dữ liệu viễn thông/GPS và quy định rõ ràng.
* Web mobile tài xế nhúng WebView và Web portal chuyên viên thẩm định hồ sơ.
* Tích hợp bridge thiết bị, upload ảnh có cơ chế retry và chống gửi trùng dữ liệu.
* OCR baseline hỗ trợ 1 - 2 loại chứng từ phổ biến nhất trong các chuyến đi của tài xế.
* AI kiểm chứng phát hiện mâu thuẫn, RAG truy xuất chính sách theo phiên bản thời gian sự kiện.
* Đề xuất 4 nhóm kết luận chuẩn hóa: `NO_VIOLATION`, `VIOLATION_CONFIRMED`, `NEED_MORE_INFO`, `UNABLE_TO_ASSESS`.
* Xây dựng mock service và test harness để phục vụ phát triển khi chưa có môi trường sandbox thật từ đối tác.

#### 4.2. Ngoài phạm vi (Out-of-Scope MVP)
* Chưa tích hợp trực tiếp vào hệ thống Core Driver App và Admin Portal Production.
* Không triển khai đa use case hoặc quy trình phê duyệt phân cấp nhiều tầng lãnh đạo.
* Chưa áp dụng công nghệ nhận diện khuôn mặt tài xế hoặc phát hiện can thiệp ảnh giả mạo sâu (deepfake).
* Không tự động trừ tiền trong ví tài xế hoặc thực hiện khóa tài khoản tự động.
* Không fine-tune mô hình nền tảng riêng; sử dụng mô hình LLM sẵn có kết hợp kỹ thuật prompt engineering và RAG.

#### 4.3. Các yếu tố phụ thuộc cốt lõi
1. Use case vi phạm, bộ nhãn phân loại và bảng rule truy thu được chốt trong Tuần 1.
2. Bộ văn bản chính sách có đánh số phiên bản và ngày hiệu lực pháp lý rõ ràng.
3. Tối thiểu 100 hồ sơ lịch sử đã có kết luận chuyên viên được ẩn danh hóa dữ liệu trước Tuần 2.
4. Đội ngũ nghiệp vụ bố trí nhân sự làm trọng tài phân xử đối với các hồ sơ phát sinh tranh chấp nhãn.

---

### 5. KẾ HOẠCH TRIỂN KHAI CHI TIẾT 5 TUẦN (ROADMAP & MILESTONES)

```
[Tuần 1: Chuẩn bị & Contract] ──► [Tuần 2: Core Functions v1] ──► [Tuần 3: Tích hợp E2E]
                                                                          │
[Nghiệm thu & Bàn giao: Tuần 5] ◄── [Tuần 4: Kiểm thử & Benchmark] ◄──────┘
```

#### Tuần 1: Thiết kế Kiến trúc, Thống nhất Contract & Xây dựng Mock
* **Mục tiêu:** Chốt toàn bộ đặc tả kỹ thuật, schema dữ liệu và khung giao diện chạy mock.
* **Nhiệm vụ cụ thể:**
  - Ngày 1 - 2: Họp nghiệp vụ chốt use case mục tiêu, bộ nhãn kết luận, bảng mã vi phạm và công thức truy thu.
  - Ngày 3: Thống nhất cấu trúc JSON Contract giữa Backend, AI Verification và Decisioning AI.
  - Ngày 4: Dựng khung giao diện WebView tài xế và Web Portal chuyên viên kết nối API Mock.
  - Ngày 5: Ingest thử nghiệm dữ liệu chính sách vào Vector DB; kiểm thử truy vấn RAG sơ bộ.
* **Đầu ra mốc Tuần 1 (Milestone 1):**
  - Tài liệu API Contract (OpenAPI specification) và JSON schema hoàn chỉnh giữa các phân hệ.
  - Bản Mock UI tương tác được cho cả luồng tài xế và chuyên viên vận hành.

#### Tuần 2: Phát triển Chức năng Cốt lõi & Hai AI Service v1
* **Mục tiêu:** Hoàn thiện độc lập từng phân hệ chức năng và service AI phiên bản đầu tiên.
* **Nhiệm vụ cụ thể:**
  - Thành viên 1: Hoàn thiện JSBridge (camera, gallery), luồng upload ảnh tuần tự, module OCR baseline và prompt Verification v1.
  - Thành viên 2: Xây dựng cơ sở dữ liệu, workflow state machine, module RAG lọc theo phiên bản chính sách, prompt Decisioning v1.
  - Chuẩn hóa data pipeline tiếp nhận tập 100 hồ sơ có nhãn từ nghiệp vụ để đưa vào kiểm thử.
  - Viết unit test cho các hàm xử lý dữ liệu và logic trích xuất thông tin.
* **Đầu ra mốc Tuần 2 (Milestone 2):**
  - WebView chạy thực tế trên thiết bị test, gọi được native bridge chụp/chọn ảnh.
  - Service OCR + Verification AI và RAG + Decisioning AI chạy độc lập đạt chuẩn schema JSON.

#### Tuần 3: Tích hợp Hệ thống End-to-End & Xử lý Ngoại lệ
* **Mục tiêu:** Nối thông toàn bộ luồng từ gửi giải trình đến phê duyệt kết quả.
* **Nhiệm vụ cụ thể:**
  - Tích hợp `Idempotency-Key` xử lý upload trùng lặp và cơ chế phục hồi kết nối gián đoạn.
  - Hiện thực luồng yêu cầu bổ sung thông tin (`NEED_MORE_INFO`) và tài xế gửi bổ sung không mất dữ liệu cũ.
  - Tích hợp Business Rule Engine tính toán mức truy thu chuẩn xác dựa trên mã vi phạm.
  - Hoàn thiện Optimistic Locking và Audit Logging trên Portal chuyên viên.
  - Chạy thử nghiệm luồng khép kín (End-to-End integration test) trên môi trường mock.
* **Đầu ra mốc Tuần 3 (Milestone 3):**
  - Bản demo End-to-End hoạt động ổn định trên môi trường staging/mock.

#### Tuần 4: Kiểm thử Kỹ thuật & Đánh giá Chất lượng Mô hình
* **Mục tiêu:** Chạy benchmark trên tập dữ liệu chuẩn và kiểm thử các kịch bản biên.
* **Nhiệm vụ cụ thể:**
  - Chạy kiểm thử tự động toàn bộ 100+ hồ sơ có nhãn qua pipeline AI.
  - Đo lường và thống kê các chỉ số: độ đồng thuận, tỷ lệ chấp thuận dự thảo, độ phủ citation.
  - Kiểm thử tải và kiểm thử biên: ảnh mờ/nghiêng, OCR sai số, GPS mất tín hiệu, lỗi sai lệch múi giờ.
  - Kiểm thử an toàn: Prompt Injection, chống truy cập chéo hồ sơ (Broken Object Level Authorization).
  - Rà soát các ca bất đồng ý kiến giữa AI và ground-truth cùng chuyên gia nghiệp vụ để hiệu chỉnh prompt.
* **Đầu ra mốc Tuần 4 (Milestone 4):**
  - Báo cáo kết quả đánh giá chất lượng Baseline (Evaluation Benchmark Report).

#### Tuần 5: Tối ưu Hóa, Đóng gói & Bàn giao Hệ thống
* **Mục tiêu:** Ổn định hệ thống, hoàn thiện tài liệu kỹ thuật và nghiệm thu dự án.
* **Nhiệm vụ cụ thể:**
  - Tối ưu hóa prompt và câu truy vấn RAG để nâng cao độ chính xác và giảm độ trễ pipeline.
  - Khắc phục các lỗi phát sinh (bug fixing) và chạy regression test toàn diện.
  - Đóng gói mã nguồn, Dockerfile và script triển khai môi trường tự động.
  - Soạn thảo tài liệu hướng dẫn vận hành, hướng dẫn nạp văn bản chính sách (policy ingest guide) và tài liệu OpenAPI.
  - Tổ chức buổi demo nghiệm thu với các bên liên quan (Product Owner, Vận hành, Pháp chế).
* **Đầu ra mốc Tuần 5 (Milestone 5):**
  - Bộ mã nguồn hoàn chỉnh có đầy đủ unit test và integration test.
  - Bộ tài liệu kỹ thuật, tài liệu vận hành và biên bản nghiệm thu MVP.

---

### 6. LUỒNG XỬ LÝ KỸ THUẬT & KIẾN TRÚC TRẠNG THÁI (STATE MACHINE)

#### 6.1. Vòng đời trạng thái hồ sơ (Case Lifecycle)
* `DRAFT`: Tài xế đang tạo hồ sơ trên WebView, chưa gửi chính thức.
* `SUBMITTED`: Hồ sơ được gửi thành công, Backend lưu trữ chứng từ và khởi tạo phiên xử lý.
* `AI_VERIFYING`: Service OCR bóc tách chứng từ và Verification AI kiểm chứng dữ liệu hành trình/GPS.
* `AI_DECISIONING`: RAG tra cứu văn bản chính sách, sinh dự thảo kết luận và tính mức truy thu theo rule.
* `READY_FOR_REVIEW`: Hồ sơ đã sẵn sàng trên Portal chuyên viên kèm toàn bộ bằng chứng và phân tích AI.
* `APPROVED`: Chuyên viên vận hành duyệt kết luận (giữ nguyên hoặc đã sửa dự thảo) để ban hành.
* `NEED_MORE_INFO`: Chuyên viên yêu cầu bổ sung thông tin $\rightarrow$ Hồ sơ quay về trạng thái mở cho tài xế.
* `RESUBMITTED`: Tài xế nộp thêm bằng chứng $\rightarrow$ Chuyển tiếp lại vào `AI_VERIFYING` để thẩm định bổ sung.
* `UNABLE_TO_ASSESS`: Trạng thái dự phòng khi AI lỗi hoặc thiếu dữ kiện nghiêm trọng, chuyển chuyên viên xử lý tay.

#### 6.2. Danh mục API cốt lõi
1. `POST /api/cases/{caseId}/explanations`: Ghi nhận nội dung giải trình ban đầu.
2. `POST /api/cases/{caseId}/evidence`: Đính kèm hình ảnh/chứng từ hợp lệ.
3. `POST /api/cases/{caseId}/verify-evidence`: Thực thi tiến trình kiểm chứng đa nguồn.
4. `POST /api/cases/{caseId}/propose-decision`: Sinh quyết định và trích dẫn quy chế.
5. `POST /api/cases/{caseId}/request-more-info`: Yêu cầu tài xế bổ sung chứng từ còn thiếu.
6. `POST /api/cases/{caseId}/approve`: Chuyên viên xác nhận phê duyệt kết quả xử lý.
7. `GET  /api/cases`: Truy vấn danh sách hồ sơ với bộ lọc trạng thái và thời gian.
8. `GET  /api/cases/{caseId}`: Truy xuất thông tin hợp nhất chi tiết của một hồ sơ.
9. `GET  /api/cases/{caseId}/history`: Truy xuất nhật ký kiểm toán (audit log) và các phiên bản sửa đổi.

#### 6.3. Cấu trúc JSON Hợp đồng AI Pipeline
```json
{
  "case_id": "CASE-20261102-001",
  "verified_facts": [{"fact": "Tài xế dừng chờ 10 phút", "source": "GPS_LOG", "confidence": 0.98}],
  "contradictions": [{"claim": "Kẹt phà 45 phút", "actual": "Vận tốc xe 32 km/h", "severity": "HIGH"}],
  "missing_information": ["Ảnh đồng hồ đo quãng đường"],
  "proposed_decision": "NEED_MORE_INFO",
  "violation_code": "VIO_UNREASONABLE_DELAY",
  "recovery_amount": null,
  "confidence": 0.85,
  "draft": "Đề nghị tài xế cung cấp thêm bằng chứng xác thực sự việc.",
  "citations": [{"policy_id": "POL_2026", "version": "2026.1", "clause": "Điều 4.2"}],
  "model_version": "v1.0",
  "prompt_version": "v1.2",
  "policy_version": "2026.1"
}
```

---

### 7. QUẢN TRỊ RỦI RO & PHƯƠNG ÁN DỰ PHÒNG (RISK MANAGEMENT)

| Nhóm rủi ro | Mô tả chi tiết nguy cơ | Phương án phòng ngừa & Xử lý dự phòng |
|---|---|---|
| **Dữ liệu & Nhãn** | Bàn giao tập 100 hồ sơ có nhãn bị chậm tiến độ hoặc chất lượng gán nhãn không đồng nhất. | Chuẩn bị sẵn bộ sinh dữ liệu mock chuẩn schema trong Tuần 1; thiết lập phiên làm việc với Product Owner để chốt ground-truth. |
| **Chất lượng AI** | Mô hình LLM sinh ảo giác (hallucination), trích dẫn sai điều khoản chính sách. | Ép chặt JSON Schema đầu ra; bắt buộc đối soát citation ID với danh mục văn bản trong Vector DB; tự động chuyển `UNABLE_TO_ASSESS` nếu citation không tồn tại. |
| **Quy tắc truy thu** | AI tự ý tính toán sai lệch số tiền phạt hoặc số tiền truy thu của tài xế. | Tách hoàn toàn logic tính tiền ra khỏi prompt LLM; sử dụng Rule Engine độc lập trên backend dựa trên mã vi phạm chuẩn. |
| **Kết nối mạng** | Mạng tài xế chập chờn dẫn đến upload ảnh thất bại hoặc gửi lặp nhiều lần. | Bắt buộc client gửi header `Idempotency-Key`; thực hiện retry tự động từng ảnh độc lập với lũy thừa thời gian chờ (exponential backoff). |
| **Bảo mật & PII** | Lộ lọt thông tin nhận dạng cá nhân của tài xế hoặc khách hàng sang dịch vụ bên ngoài. | Thực hiện ẩn danh hóa (masking PII: số điện thoại, CCCD, biển số) trước khi gửi qua API mô hình ngôn ngữ lớn. |
| **Thao tác đồng thời** | Hai chuyên viên cùng vào mở một hồ sơ và ghi đè kết quả lên nhau. | Sử dụng cơ chế Optimistic Locking thông qua trường version trên bảng dữ liệu; báo lỗi ngay cho người thao tác sau. |

---

### 8. YÊU CẦU PHI CHỨC NĂNG & TIÊU CHUẨN KỸ THUẬT (NFR)

* **Hiệu năng & Thời gian đáp ứng (Latency):**
  - Các API truy vấn thông thường và tải trang Web chuyên viên: $P95 \le 3\text{ giây}$.
  - Toàn bộ pipeline AI xử lý tuần tự (OCR $\rightarrow$ Verification $\rightarrow$ RAG $\rightarrow$ Decisioning): mục tiêu $\le 120\text{ giây}$.
* **Khả năng chịu lỗi & Tính sẵn sàng:**
  - AI gặp sự cố không được làm nghẽn hệ thống vận hành; chuyên viên luôn có quyền duyệt hoặc xử lý thủ công bất kỳ lúc nào.
  - Các tiến trình gọi mô hình LLM có cơ chế timeout tối đa 45 giây và retry có giới hạn (tối đa 2 lần).
* **An toàn & Phân quyền bảo mật:**
  - Giao thức mã hóa toàn trình qua HTTPS/TLS 1.3.
  - Áp dụng kiểm soát truy cập dựa trên vai trò (RBAC) nghiêm ngặt; ngăn chặn hoàn toàn truy cập chéo hồ sơ giữa các tài xế.

---

### 9. TIÊU CHUẨN HOÀN THÀNH (DEFINITION OF DONE - DoD) & NGHIỆM THU

Một hạng mục trong kế hoạch chỉ được xem là hoàn thành khi đáp ứng trọn vẹn các điều kiện:
1. **Chất lượng Code:** Mã nguồn được kiểm tra kỹ qua pull request, tuân thủ coding convention và được merge vào nhánh chính.
2. **Kiểm thử đầy đủ:** Đạt độ bao phủ unit test cho các module nghiệp vụ quan trọng; kiểm thử tích hợp (integration test) luồng chính thông suốt.
3. **Xử lý ngoại lệ:** Mọi trường hợp lỗi mạng, lỗi mô hình AI hoặc dữ liệu sai định dạng đều có fallback và ghi log chi tiết.
4. **Tài liệu hóa:** Cập nhật đầy đủ tài liệu API (OpenAPI/Swagger), tài liệu hướng dẫn vận hành và nhật ký thay đổi.
5. **Nghiệm thu thực tế:** Luồng End-to-End được demo thành công và bộ chỉ số KPI baseline được kiểm chứng trên tập 100 hồ sơ gán nhãn.
