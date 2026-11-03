# Use case DEMO_TRIP_ROUTE_REVIEW
**Giả lập để học và kiểm thử; không phải quy định GSM/vie_f1.**

## Câu hỏi cần kiểm chứng
Tài xế giải trình rằng khách đã yêu cầu đổi điểm trả. Dữ liệu được cung cấp có xác nhận, có mâu thuẫn, hay chưa giải quyết được phát biểu này?

## Đầu vào
Hồ sơ đã bị gắn cờ; chuyến; GPS nếu có; sự kiện có nguồn và trạng thái xác minh; giải trình; tệp đính kèm; chính sách theo scope/hiệu lực.

## Nhãn
- SUPPORTED: có sự kiện xác nhận được giả lập là đã xác minh.
- CONTRADICTED: có sự kiện phủ nhận được giả lập là đã xác minh.
- INSUFFICIENT_EVIDENCE: chưa có bằng chứng phù hợp, có bằng chứng xung đột chưa phân xử, hoặc không có policy áp dụng.

Cờ nghi vấn, GPS thưa, ảnh mờ hoặc tài xế không có ảnh không tự quyết định vi phạm.
Sự kiện do tài xế tự khai là claim, không phải nguồn độc lập.
Nhãn trên chỉ áp dụng cho chi tiết giải trình của pilot, không thay thế quyết định có/không vi phạm hay áp chế tài.

## Hành động
AI tạo dự thảo cho người duyệt. Backend chỉ nhận hành động duyệt từ actor có quyền.
Starter không gửi thông báo thật, không trừ tiền, không khóa tài khoản.

## Cần mentor thay trước pilot
Mã nghiệp vụ thật; loại nghi vấn; rule/ngoại lệ; nguồn đáng tin cậy; cách chọn phiên bản policy; bằng chứng bắt buộc; người phân xử.
