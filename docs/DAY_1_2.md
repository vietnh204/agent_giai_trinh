# Checklist hai ngày đầu
## Ngày 1
- [ ] Đọc mục 01–06 trong Word; mô tả lại input/output của bài.
- [ ] Chạy verify_package, 3 ca DEMO_C001–003 và tests.
- [ ] Vẽ luồng nguồn dữ liệu → facts/claims → policy → đề xuất → duyệt.
- [ ] Chốt schema chung; ghi rõ trường bắt buộc và cách biểu diễn dữ liệu thiếu.
- [ ] Mỗi bạn kiểm tra thủ công 3 hồ sơ và so nhãn bằng gold_labels.jsonl.
- [ ] Chia nhánh CV/OCR, agents/RAG và phần tích hợp; có thể kiêm nhiệm.

## Ngày 2
- [ ] Tạo repo của nhóm, chỉ đưa dữ liệu giả lập vào Git.
- [ ] Dựng endpoint nhận giải trình và trang gửi/xem hồ sơ theo OpenAPI đề xuất.
- [ ] Thay một adapter mock bằng bước thật nhỏ: OCR ảnh DEMO hoặc retrieval theo clause.
- [ ] Giữ output schema và source_ref khi đổi implementation.
- [ ] Demo 3 nhãn, 1 ca thiếu GPS, 1 ca policy không áp dụng và 1 ca ảnh không đọc được.
- [ ] Gửi mentor: link repo, cách chạy, video/demo ngắn, danh sách câu hỏi và việc tiếp theo.

Điều kiện qua mốc: chạy được một luồng có nguồn dẫn; không tự suy ra vi phạm từ dữ liệu thiếu.
Không cần tích hợp Driver App thật hoặc model trả phí để hoàn thành hai ngày đầu.
