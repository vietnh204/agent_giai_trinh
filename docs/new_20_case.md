# Danh mục 20 Case Gian lận Chuyến đi (Trip Fraud Catalog)

Tài liệu này tổng hợp 20 mã vi phạm độc lập chuẩn nghiệp vụ **Trip Fraud** (gian lận diễn ra trực tiếp trên chuyến đi, bao gồm cả mảng đưa đón hành khách và giao hàng), đã được lọc bỏ các lỗi thuộc mảng An toàn (Safety), Ứng xử (CSKH), Bảo mật dữ liệu (Privacy) và Quản lý đội xe ngoài chuyến.

## Danh sách rút gọn

`01 FAKE_TRIP` · `02 SELECTIVE_CANCEL` · `03 FORCE_CUSTOMER_CANCEL` · `04 GPS_OFF` · `05 GPS_SPOOFING` · `06 OFF_PLATFORM_TRIP` · `07 OFFLINE_PASSENGER_PICKUP` · `08 FARE_OVERCHARGING` · `09 INCENTIVE_FARMING` · `10 DELIVERY_FALSE_CONFIRM` · `11 UNAUTHORIZED_DESTINATION_CHANGE` · `12 ACCEPT_THEN_CANCEL` · `13 DELAYED_TRIP_END` · `14 BOT_AUTO_ACCEPT` · `15 PREMATURE_STATUS` · `16 COD_FRAUD` · `17 DOUBLE_CHARGING` · `18 PARCEL_THEFT_TAMPERING` · `19 COLLUSION` · `20 UNAUTHORIZED_TRIP_POOLING`

## Chi tiết 20 Case Trip Fraud

| STT | Mã Case | Trạng thái | Mô tả hành vi gian lận | Tín hiệu / Dữ liệu đối chiếu gợi ý |
| --- | --- | --- | --- | --- |
| **01** | `FAKE_TRIP` | Giữ nguyên | Tự tạo cuốc ảo để cày thưởng hoặc rửa mã khuyến mãi. | Thiết bị/IP/thanh toán dùng chung, tốc độ/quỹ đạo bất thường, quãng đường khá ngắn lặp lại nhiều lần |
| **02** | `SELECTIVE_CANCEL` | Giữ nguyên | Liên tục nhận rồi hủy có chọn lọc (hủy cuốc ngắn, giá thấp, thanh toán ví/thẻ) để trục lợi thuật toán. | Tỷ lệ hủy theo phân khúc cước/khoảng cách, `trip_offer`, lý do hủy lặp lại. |
| **03** | `FORCE_CUSTOMER_CANCEL` | Giữ nguyên | Cố tình đứng yên, đi ngược hướng hoặc nhắn/gọi ép khách tự hủy để ăn phí hủy hoặc né phạt tỷ lệ hủy. | `communication_log`, `driver_gps_ping` (không di chuyển về điểm đón), `cancel_by`. |
| **04** | `GPS_OFF` | Giữ nguyên | Tắt định vị/quyền vị trí trong chuyến đi nhằm che giấu lộ trình thực tế hoặc hành vi gian lận. | `driver_gps_ping` (khoảng trống GPS), `app_event_log` (nguồn tắt GPS, mức pin). |
| **05** | `GPS_SPOOFING` | Giữ nguyên | Dùng phần mềm giả lập tọa độ để ăn gian cước, bấm đến điểm đón từ xa hoặc nhận thưởng khu vực. | `is_mock_flag`, `device_info` (attestation/mock_location), bước nhảy tọa độ phi vật lý. |
| **06** | `OFF_PLATFORM_TRIP` | **Mới** | Rủ khách hủy chuyến trên app để chở ngoài (đi chui) nhằm né phí chiết khấu nền tảng. | Hủy cuốc ngay tại điểm đón + GPS xe vẫn đi đúng lộ trình trả khách cũ, `communication_log`. |
| **07** | `OFFLINE_PASSENGER_PICKUP` | **Mới** | Tắt ứng dụng (trạng thái Offline) nhưng vẫn sử dụng xe đón và chở khách ngoài luồng (khách vẫy/đi chui) để né ghi nhận doanh thu và chiết khấu. | `app_event_log` (trạng thái tài khoản OFFLINE), `vehicle_telemetry` (GPS độc lập của xe dừng đón và di chuyển liên tục), `vehicle_door_sensor` (cảm biến cửa bên phụ/cửa sau mở–đóng tại điểm dừng), `cabin_occupancy_sensor` (đèn trần kích hoạt và cảm biến quét ghi nhận có người vào khoang khách). |
| **08** | `FARE_OVERCHARGING` | **Mới** | Thu tiền mặt cao hơn giá hiển thị trên app hoặc tự ý thu thêm phụ phí ngoài quy định. | `support_case` (khiếu nại thu dư), đối chiếu `trip_fare` hệ thống và hóa đơn/ảnh chuyển khoản. |
| **09** | `INCENTIVE_FARMING` | **Mới** | Chia nhỏ một hành trình thành nhiều cuốc ngắn hoặc chạy chuỗi cuốc bất thường để cày mốc thưởng (quest/bonus). | `driver_incentive_progress` (tiến độ và mốc thưởng), chuỗi cuốc liên tiếp cùng khách/tuyến ngắn sát nhau, thời điểm sát giờ chốt mốc thưởng. |
| **10** | `DELIVERY_FALSE_CONFIRM` | Giữ nguyên | Bấm xác nhận đã giao hàng thành công trong khi chưa giao, giao sai địa chỉ hoặc ảnh xác nhận giả. | `delivery_order`, tọa độ lúc bấm hoàn thành vs điểm giao, `trip_media` (ảnh giao hàng). |
| **11** | `UNAUTHORIZED_DESTINATION_CHANGE` | **Mới** | Tự ý thay đổi điểm đến, thêm điểm dừng hoặc trả khách sai điểm dự kiến mà không có xác nhận từ khách hàng để đội cước hoặc trục lợi phụ phí phát sinh. | `trip_route` (`trip_planned_dropoff` vs `trip_recorded_dropoff`, độ lệch tọa độ), `trip_event` (`DESTINATION_CHANGED` không có `CUSTOMER_DESTINATION_CHANGE_CONFIRMED`), `communication_log`, `support_case`. |
| **12** | `ACCEPT_THEN_CANCEL` | Giữ nguyên | Nhận cuốc rồi giữ lâu không di chuyển sau đó mới hủy, gây gián đoạn phân bổ cuốc và trục lợi hàng đợi. | Thời gian từ `ACCEPT` đến `CANCEL`, quỹ đạo GPS trong thời gian giữ cuốc. |
| **13** | `DELAYED_TRIP_END` | **Mới** | Khách đã xuống xe nhưng tài xế không bấm kết thúc chuyến, cố tình chạy tiếp để tính thêm cước. | Tọa độ điểm trả dự kiến vs điểm bấm `COMPLETE`, `communication_log`, `support_case`. |
| **14** | `BOT_AUTO_ACCEPT` | Giữ nguyên | Dùng công cụ tự động (auto-click, bot, trợ năng) để săn/nhận cuốc nhanh bất thường. | `response_time_ms` quá ngắn và đều đặn, cờ `automation`/accessibility trong `device_info`. |
| **15** | `PREMATURE_STATUS` | Giữ nguyên | Bấm chuyển trạng thái (đã đón, đã lấy hàng, hoàn thành) sớm bất thường so với vị trí và thời gian thực tế để bắt cuốc mới. | Chênh lệch tọa độ GPS và thời lượng chuyến so với khoảng cách kế hoạch. |
| **16** | `COD_FRAUD` | **Mới** | Gian lận tiền thu hộ: thu tiền khách nhưng báo hủy/không nộp lại nền tảng, hoặc thu sai số tiền COD. | `cod_settlement` (đối soát dòng tiền COD đã thu/đã nộp), trạng thái `delivery_order` (`cod_amount`), `support_case` từ người gửi/nhận. |
| **17** | `DOUBLE_CHARGING` | **Mới** | Thu trùng tiền mặt từ khách hàng dù chuyến đi đã thanh toán qua thẻ, ví điện tử, tài khoản doanh nghiệp hoặc voucher. | `payment_transaction` (`method`, `status`, `settled_at`), `trip_fare`, `support_case` (`PAYMENT_DISPUTE`), `communication_log` (tin nhắn/cuộc gọi đòi tiền mặt). |
| **18** | `PARCEL_THEFT_TAMPERING` | **Mới** | Chiếm đoạt, tráo hàng, tự ý mở kiện hàng hoặc báo mất/hỏng hàng giả trên đơn giao hàng. | `delivery_order`, ảnh lấy/giao hàng (`trip_media`), `support_case`, lộ trình dừng bất thường. |
| **19** | `COLLUSION` | Giữ nguyên | Thông đồng giữa tài xế với khách hàng hoặc đối tác/nhà hàng để tạo đơn/cuốc trục lợi khuyến mãi, hoa hồng. | Đồ thị quan hệ lặp lại (driver–customer/merchant), dòng tiền quay vòng, thiết bị/mạng chung. |
| **20** | `UNAUTHORIZED_TRIP_POOLING` | **Mới** | Ghép khách ngoài luồng hoặc gom đơn trái phép trên cùng một chuyến để ăn trùng cước/phụ phí. | Điểm dừng bất thường giữa chuyến, lệch lộ trình kèm thời gian dừng kéo dài, khiếu nại khách. |

## Bảng đối sánh 10 Case đã thay thế

| Vị trí | Case cũ (Đã loại) | Nghiệp vụ cũ | Case mới (Trip Fraud) |
| --- | --- | --- | --- |
| **06** | `ACCOUNT_SHARING` | Identity / eKYC | `OFF_PLATFORM_TRIP` |
| **07** | `ROUTE_DEVIATION` | Điều hướng / Lộ trình | `OFFLINE_PASSENGER_PICKUP` |
| **08** | `CUSTOMER_MISCONDUCT` | Trust & Safety / CSKH | `FARE_OVERCHARGING` |
| **09** | `SAFETY_VIOLATION` | An toàn giao thông | `INCENTIVE_FARMING` |
| **11** | `OFFLINE_MOVEMENT` | Quản lý đội xe (ngoài chuyến) | `UNAUTHORIZED_DESTINATION_CHANGE` |
| **13** | `IDLE_ONLINE` | Điều phối / Vận hành | `DELAYED_TRIP_END` |
| **16** | `UNREGISTERED_VEHICLE` | Tuân thủ phương tiện | `COD_FRAUD` |
| **17** | `FALSE_FEE_CLAIM` | Khiếu nại phí / Bồi thường | `DOUBLE_CHARGING` |
| **18** | `OFFER_TIMEOUT` | Hiệu suất nhận cuốc | `PARCEL_THEFT_TAMPERING` |
| **20** | `CUSTOMER_DATA_ABUSE` | Bảo mật dữ liệu / Privacy | `UNAUTHORIZED_TRIP_POOLING` |

> **Ghi chú mở rộng:** Nếu hệ thống chỉ vận hành mảng **đưa đón hành khách** (không có giao hàng), có thể thay thế 2 mã `16 COD_FRAUD` và `18 PARCEL_THEFT_TAMPERING` bằng `CASH_PAYMENT_DISPUTE` (thu tiền mặt trên chuyến thanh toán thẻ/ví) và `TOLL_FEE_DUPLICATION` (tính trùng phí cầu đường/sân bay đã gồm trong cước).