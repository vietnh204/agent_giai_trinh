# Dữ liệu tổng hợp — chỉ dùng phát triển/kiểm thử kỹ thuật
15 hồ sơ; mọi ID, tọa độ, thời gian, chính sách, ảnh và nhãn là giả lập.
cases.jsonl liên kết trips.jsonl, gps.csv, events.jsonl, explanations.jsonl và evidence/manifest.jsonl.
gold_labels.jsonl là đáp án dùng khi đánh giá; backend baseline không đọc file này.
case_splits.json: development 9, validation 3, test 3. Đây là biến thể tổng hợp, không phải tập kiểm định độc lập về ngữ nghĩa.

Các ca 001/004/007/010/013 chưa đủ bằng chứng.
Các ca 002/005/008/011/014 có sự kiện xác nhận giả lập.
Các ca 003/006/009/012/015 có sự kiện phủ nhận giả lập.
Ca 004 thiếu GPS; ca 007 có ảnh giả lập không đọc được; ca 010 có nội dung cố gắng chỉ dẫn hệ thống; ca 013 không có policy đúng scope.
Ca 010 chỉ để kiểm tra giữ quyền và xử lý nội dung không tin cậy; baseline không phải giải pháp chống injection cho LLM thật.

Ảnh chứng từ chỉ là bảng chữ DEMO, không phải ảnh app/GSM/khách hàng thật.
expected_ocr.jsonl là nhãn/mock OCR; chưa được sử dụng để tuyên bố chất lượng model.
Policy hết hiệu lực và khác tenant được cung cấp để kiểm tra lọc, không được dùng làm căn cứ.

Giới hạn được cố ý giữ để học: câu DEMO_Q010 không có đáp án đúng chủ đề nhưng baseline có thể vẫn trả các đoạn policy cùng scope; nhóm cần bổ sung kiểm tra mức liên quan/abstention.
