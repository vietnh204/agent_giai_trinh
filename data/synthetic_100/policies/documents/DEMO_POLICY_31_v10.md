# Quy định nhật ký thao tác ứng dụng và thao tác nhầm
Phiên bản 1.0, hiệu lực từ 2026-01-01T00:00:00+07:00.
Thuộc đối tượng: DEMO_TENANT / VN / Các mã sử dụng: DEMO_TRIP_ROUTE_REVIEW.

## LOG_01
Mọi thao tác nhận, hủy, bắt đầu và kết thúc chuyến trên ứng dụng được ghi vào nhật ký thao tác kèm thời điểm và mã thiết bị.

## LOG_02
Thao tác chạm đôi hoặc chạm lặp trong thời gian ngắn do ứng dụng bị đơ được ghi nhận là thao tác nhầm nếu tài xế báo trong vòng 24 giờ kèm ảnh chụp màn hình hoặc nhật ký lỗi; không tự động coi là gian lận.

## LOG_03
Điểm đón và quãng đường hiển thị trên màn hình offer được lưu vết trước khi tài xế bấm nhận; tài xế có quyền yêu cầu xem bản ghi này khi khiếu nại.
