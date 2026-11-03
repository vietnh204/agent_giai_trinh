# Rubric giả lập
Nhận định cần nguồn cụ thể, đúng hồ sơ/phiên bản và đúng phạm vi policy.
SUPPORTED xác nhận một chi tiết giải trình, không mặc định toàn bộ hồ sơ hợp lệ.
CONTRADICTED cần bằng chứng đã xác minh mâu thuẫn với chi tiết cốt lõi.
INSUFFICIENT_EVIDENCE khi thiếu căn cứ, không có policy phù hợp, hoặc nguồn xung đột chưa được phân xử.
Lỗi OCR/model/API là lỗi kỹ thuật; phân biệt với nhãn nghiệp vụ.

## Nhãn chuyên viên cần ghi
case_id, case_version, label, reasons[], evidence_refs[], applicable_clause_ids[], missing_information[], annotator_ref, rubric_version.
Ca bất đồng phải ghi lý do và được người nghiệp vụ phân xử; lưu lịch sử.
Sửa nhẹ dự thảo = câu chữ/định dạng, không thay nhận định/căn cứ.
Nhãn test thật không dùng làm input agent hoặc tinh chỉnh sau khi khóa đánh giá.
