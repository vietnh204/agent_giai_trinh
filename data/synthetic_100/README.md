# Dữ liệu tổng hợp synthetic_100 — chỉ dùng phát triển/kiểm thử kỹ thuật

100 hồ sơ; mọi ID, tọa độ, thời gian, chính sách, ảnh và nhãn là giả lập. Bộ dữ liệu này mở rộng đáng kể so với `data/synthetic/` (15 hồ sơ) để minh họa hệ thống Driver Fraud Detection, Investigation và Explainable AI cấp doanh nghiệp.

Các tệp dữ liệu (tuân thủ schemas/):
- `cases.jsonl` — header hồ sơ (khớp schemas/case.schema.json)
- `trips.jsonl` — chuyến xe (khớp schemas/trip.schema.json)
- `depot.jsonl` — 22 bản ghi GPS kho hàng (nguồn tham chiếu để kiểm tra yêu cầu ghép kho)
- `events.jsonl` — sự kiện vận hành (khớp schemas/event.schema.json)
- `explanations.jsonl` — giải trình tài xế (khớp schemas/explanation.schema.json)
- `gold_labels.jsonl` — nhãn tham chiếu dùng cho đánh giá; backend không đọc file này
- `case_splits.json` — development 70 / validation 15 / test 15
- `gps.csv` — định vị GPS theo chuyến
- `rag_eval.jsonl` — bộ câu hỏi đánh giá RAG
- `evidence/` — manifest.jsonl, expected_ocr.jsonl và ảnh chứng từ giả lập
- `policies/` — metadata.jsonl (75 điều khoản) và documents/*.md

Mối liên kết:
- cases.jsonl → trips.jsonl qua `trip_id` (và `driver_ref` phải khớp)
- events.jsonl → cases qua `case_id`, trips qua `trip_id`
- sự kiện ghép kho có `source_ref` dạng `depot:<depot_id>` trỏ vào `depot.jsonl`; backend so sánh tọa độ yêu cầu ghép kho với giá trị đã ghi trong depot.jsonl
- explanations.jsonl → cases qua `case_id`; `evidence_ids` trỏ vào `evidence/manifest.jsonl` và phải thuộc cùng `case_id`
- gps.csv → trips qua `trip_id`

Phân phối nhãn (gold_labels): SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE, cân bằng khoảng đều.
Mô tả chi tiết 16 loại giải trình (hư hỏng xe, bảo trì, ghép kho, chỉ thị điều phối, giao thông, đóng đường, tai nạn, thời tiết, nhiên liệu/sạc, yêu cầu khách hàng, kho hàng, ngoại lệ giao hàng, nghỉ ngơi sức lao động, thiết bị/GPS/mạng, khẩn cấp, an toàn ninh) và nhiều mô hình gian lận (giả hư hỏng, ghép kho giả, sai số tuyến, đi đường ngoài tuyến, dừng trái phép, sử dụng tài sản/xe trái phép, thao tác giao hàng, trộm giờ, chia sẻ danh tính, can thiệp thiết bị, giả mạo GPS, chặn tín hiệu GPS, giả mạo vị trí, làm giả bằng chứng, mẫu nghi ngờ lặp lại).

Bao gồm nhiều trường hợp "ngượcstreo" (vẻ bên ngoài nghi ngờ nhưng thực là hợp pháp): hư hỏng đã xác minh, ghép kho đã phê duyệt, reroute do đóng đường, lũ lụt, sự cố giao thông nghiêm trọng, điều phối khẩn cấp, khách hàng đồng ý thay đổi điểm giao, mất tín hiệu GPS quy mô lớn, ngoại lệ vận hành hợp pháp.

Nhãn gán áp dụng cho chi tiết giải trình của use case pilot `DEMO_TRIP_ROUTE_REVIEW`, không thay thế quyết định vi phạm cuối cùng hoặc hành động phạt. Tất cả dữ liệu, tên chính sách, nhãn, ảnh và kết quả đều giả lập.
