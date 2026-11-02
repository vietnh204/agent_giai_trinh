# Project Brief: Trợ lý AI kiểm chứng và thẩm định giải trình tài xế

## Mục tiêu dự án

Trong 5 tuần, xây dựng MVP cho 01 use case theo luồng:

> Tài xế gửi giải trình trong WebView → AI kiểm chứng bằng chứng và dữ liệu chuyến/GPS → RAG tra cứu chính sách → AI đề xuất kết luận → chuyên viên duyệt hoặc yêu cầu bổ sung.

Mục tiêu đo lường:

- Đánh giá trên tối thiểu 100 hồ sơ có nhãn.
- Đồng thuận AI và chuyên viên mục tiêu ≥85%.
- Dự thảo được giữ nguyên hoặc chỉ sửa câu chữ mục tiêu ≥70%.
- 100% nhận định có nguồn hoặc cờ thiếu bằng chứng.
- Giảm thời gian rà soát trung vị mục tiêu ≥30%.
- Không tạo hồ sơ trùng khi gửi lại.

AI chỉ hỗ trợ, chuyên viên quyết định cuối cùng.

## Đối tượng mục tiêu

### Tài xế

- Nhận yêu cầu và gửi giải trình.
- Chụp/chọn ảnh bằng chứng.
- Nhận và phản hồi yêu cầu bổ sung.

### Chuyên viên

- Xem hồ sơ, bằng chứng, dữ liệu chuyến/GPS và kết quả AI.
- Kiểm tra mâu thuẫn, thông tin thiếu và chính sách áp dụng.
- Duyệt, sửa hoặc yêu cầu bổ sung.

### Bên liên quan

Product Owner, bộ phận vận hành, quản lý tài xế, đội Driver App/Admin Portal, đội dữ liệu chuyến, an toàn thông tin và pháp chế nội bộ.

## Thông điệp chính

> AI giúp kiểm chứng nhanh hơn và áp dụng chính sách nhất quán hơn, nhưng không thay thế quyền phê duyệt của chuyên viên.

- Mọi kết luận phải có bằng chứng và citation.
- AI phân biệt nội dung tự khai với dữ kiện đã xác nhận.
- Mọi thao tác và thay đổi đều có lịch sử truy vết.
- MVP không tự động truy thu hoặc xử phạt.

## Thời gian thực hiện

**Tổng thời gian:** 5 tuần.  
**Nhân sự:** 2 người, mỗi người đều có phần sản phẩm và AI.

| Tuần | Trọng tâm | Đầu ra |
|---|---|---|
| 1 | Chốt use case, policy, nhãn, schema và mock | Giao diện khung và contract |
| 2 | Phát triển chức năng và hai AI service v1 | WebView, OCR, Verification AI, RAG, Decisioning AI |
| 3 | Tích hợp | Demo end-to-end |
| 4 | Kiểm thử và đánh giá | Báo cáo baseline |
| 5 | Tối ưu và bàn giao | MVP, tài liệu và báo cáo |

### Phân công

| Người | Phần sản phẩm | Phần AI |
|---|---|---|
| Người 1 | Web tài xế, WebView, upload, idempotency | OCR và kiểm chứng dữ liệu chuyến/GPS |
| Người 2 | Web chuyên viên, workflow, trạng thái hồ sơ | RAG, đề xuất kết luận và đánh giá |

## Ngân sách

Chưa có con số phê duyệt. Dự toán theo công thức:

```text
Ngân sách MVP
= 50 ngày công
+ chi phí AI/OCR
+ hạ tầng dev/test khoảng 2 tháng
+ 10% đến 15% dự phòng
```

Các nhóm chi phí gồm nhân sự, LLM, OCR, backend/database/object storage/vector index, chuẩn hóa dữ liệu và kiểm thử bảo mật.

Không bao gồm tích hợp production quy mô lớn, huấn luyện mô hình nền tảng mới hoặc mua dữ liệu bên ngoài.

## Yêu cầu cụ thể về sản phẩm

### Bắt buộc

1. Hoàn thành 01 use case.
2. Web tài xế chạy trong WebView.
3. Bridge hỗ trợ chụp ảnh, chọn ảnh và đóng màn hình.
4. Upload có retry; gửi lại không tạo trùng.
5. OCR baseline cho 1 đến 2 loại chứng từ.
6. AI đối chiếu giải trình với dữ liệu chuyến/GPS.
7. RAG trả đúng phiên bản chính sách và citation.
8. AI đề xuất kết luận, mức truy thu theo rule hoặc yêu cầu bổ sung.
9. Chuyên viên có thể duyệt, sửa và yêu cầu bổ sung.
10. Lưu phiên bản model, prompt và policy.
11. Có app mẫu, báo cáo đánh giá và tài liệu bàn giao.

### Ngoài MVP

- Tích hợp production với Driver App/Admin Portal.
- Nhiều use case hoặc phê duyệt nhiều tầng.
- Phát hiện ảnh giả.
- Tự động truy thu.
- Fine-tuning mô hình.

### Tiêu chí thành công

- Luồng end-to-end hoạt động ổn định.
- Không mất hoặc tạo trùng dữ liệu.
- Không truy cập chéo hồ sơ.
- Citation tồn tại trong nguồn đã truy xuất.
- AI không tự kết luận khi thiếu căn cứ.
- Có dữ liệu đo chất lượng và thời gian xử lý.

## Thông tin tham khảo

### Đầu vào cần có

- Chính sách, phiên bản và ngày hiệu lực.
- Bảng mã vi phạm và rule mức truy thu.
- API schema dữ liệu chuyến/GPS.
- Tối thiểu 100 hồ sơ đã có kết luận chuyên viên.
- Mẫu ảnh/chứng từ được phép sử dụng.
- Quy định bảo mật và lưu trữ dữ liệu.

### Tài liệu cần bàn giao

- Sơ đồ kiến trúc và OpenAPI.
- JSON schema cho hai AI service.
- State machine hồ sơ.
- Hướng dẫn ingest policy, cài đặt và vận hành.
- Bộ test, báo cáo đánh giá và giới hạn của AI.

### Nội dung phải chốt trong tuần 1

1. Use case và bộ nhãn chính thức.
2. Rule mức truy thu.
3. Trường dữ liệu chuyến/GPS có sẵn.
4. Bộ policy áp dụng theo thời gian.
5. Người phân xử hồ sơ bất đồng.
6. Chính sách lưu ảnh và sử dụng AI endpoint.
7. KPI nào là mục tiêu, KPI nào là điều kiện nghiệm thu.
8. Khả năng cung cấp sandbox trước tuần 4.
