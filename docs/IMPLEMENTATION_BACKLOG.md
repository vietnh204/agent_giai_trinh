# Backlog triển khai tiếp
## Nhánh CV/OCR
1. Đọc manifest và ảnh có chữ DEMO.
2. Xây adapter nhận evidence_id, trả status + fields + bbox + source_ref.
3. Đánh giá theo trường; ảnh không đọc được trả UNREADABLE, lỗi hệ thống trả ERROR.
4. Thử ảnh thực tế sau khi được cấp; không coi OCR là xác thực tài liệu.

## Nhánh agents/RAG
1. Giữ lọc tenant/market/use_case/effective time.
2. Đo baseline retrieval trên rag_eval.jsonl; thêm embedding/hybrid khi có lý do.
3. Thay luật baseline bằng workflow có tool đọc dữ liệu được giới hạn quyền.
4. Kiểm tra output/source_ref; thiếu căn cứ phải abstain; chống đưa claim thành fact.
5. Đánh giá trên validation; khóa prompt/config trước test cuối.

## Web/API/bridge
1. Xây backend theo docs/openapi.json; phân quyền theo phiên server.
2. Upload tệp riêng và nộp giải trình JSON; có idempotency và optimistic version.
3. Xây web tài xế/reviewer; giữ trạng thái job và hồ sơ riêng.
4. Làm app host mẫu, theo mobile-host/bridge_contract.json.
5. Kiểm thử mất mạng, hủy picker, gửi lặp và analysis STALE.
6. Phối hợp đội app trước tích hợp Driver App thật.

Xem tiêu chí nghiệm thu chi tiết trong file Word.
