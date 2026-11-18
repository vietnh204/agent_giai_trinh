# 20 Case Vi Phạm Của Tài Xế Công Nghệ: Lý Do Giải Trình & Bảng Cần Quét

> **Nguyên tắc vận hành & Giới hạn của Agent:**
> * **Ánh xạ dữ liệu:** Tên bảng, trường dữ liệu và ngưỡng kiểm tra dưới đây là giả định, cần ánh xạ sang schema, chính sách và khả năng thu thập dữ liệu thực tế của hệ thống.
> * **Vai trò của Agent:** Agent chỉ đối chiếu lời giải trình với dữ liệu, chỉ ra bằng chứng hỗ trợ hoặc mâu thuẫn và trả kết quả cho chuyên viên. Agent **không** tự kết luận tài xế vi phạm, **không** tự khóa tài khoản và **không** tự quyết định xử phạt.
> * **Xử lý dữ liệu khuyết thiếu:** Việc không tìm thấy bản ghi không mặc nhiên có nghĩa lời giải trình sai. Cần phân biệt rõ giữa: *không có sự kiện*, *không thu thập dữ liệu*, *dữ liệu hết thời hạn lưu* và *nguồn dữ liệu đang lỗi*.

---

## 1. Tạo cuốc ảo

* **Mô tả hành vi:** Dùng tài khoản khách “mồi”, tài khoản liên quan hoặc cụm tài khoản phối hợp đặt và hoàn thành chuyến không có nhu cầu di chuyển thực nhằm nhận thưởng, khuyến mãi, tiền giới thiệu hoặc lợi ích tài chính khác.
* **Dấu hiệu nhận biết:** Cặp tài xế - khách lặp lại bất thường; nhiều chuyến ngắn theo cùng một mẫu; chuyến phát sinh sát mốc thưởng; trùng thiết bị, IP hoặc phương thức thanh toán; không có di chuyển thực tế; dòng tiền quay vòng giữa các tài khoản liên quan.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Người quen đặt chuyến thật để ủng hộ | `account_link`, `trip_event`, `trip_route`, `payment_transaction` |
| Khách quen thường xuyên đặt cùng tài xế vì tin tưởng | `account_link`, `trip_event`, `support_case` |
| Các chuyến ngắn phát sinh do đặc thù khu vực như khu công nghiệp, khu dân cư, bến xe hoặc ngõ hẹp | `trip_route`, `map_context` |
| Tài xế và khách dùng chung mạng tại gia đình, ký túc xá, quán hoặc điểm công cộng | `account_security_log`, `device_info`, `account_link` |
| Số chuyến tăng do nhu cầu thật trong thời gian có khuyến mãi | `policy_config`, `payment_transaction`, `trip_event` |
| Chuyến bị ghi nhận bất thường do lỗi trạng thái hoặc lỗi đồng bộ ứng dụng | `app_event_log`, `trip_event` |

> **Lưu ý đối chiếu:** Trùng IP, quen biết hoặc nhiều chuyến ngắn chỉ là tín hiệu rủi ro. Bằng chứng mâu thuẫn mạnh hơn là không có di chuyển thực, tài khoản dùng chung thiết bị, dòng tiền quay lại tài xế, hoặc các chuyến chỉ vừa đủ đạt mốc thưởng.

---

## 2. Hủy chuyến có chọn lọc hoặc hủy chuyến bất thường

* **Mô tả hành vi:** Nhận chuyến rồi hủy có chủ đích để chỉ giữ lại chuyến có giá trị cao, điểm đến thuận lợi hoặc điều kiện tốt hơn.
* **Dấu hiệu nhận biết:** Tỷ lệ hủy cao so với baseline phù hợp; thường hủy sau khi thông tin giá hoặc điểm đến được hiển thị; hủy tập trung ở cuốc ngắn, giá thấp hoặc khu vực khó đón; nhận chuyến nhưng không di chuyển về điểm đón.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Khách yêu cầu hủy hoặc thay đổi điểm đón, điểm đến | `trip_event`, `communication_log` |
| Điểm đón sai, không vào được hoặc thuộc khu vực hạn chế | `trip_event`, `driver_gps_ping`, `map_context` |
| Khách không xuất hiện sau thời gian chờ quy định | `driver_gps_ping`, `trip_event`, `communication_log`, `policy_config` |
| Xe gặp sự cố sau khi nhận chuyến | `depot_repair_order`, `support_case` |
| Ứng dụng hiển thị sai giá, sai điểm đến hoặc sai loại dịch vụ | `trip_offer`, `trip_fare`, `app_event_log` |
| Chuyến được nhận nhầm do ứng dụng lag hoặc thao tác bị ghi nhận hai lần | `app_event_log`, `trip_offer` |
| Tài xế gặp sự cố sức khỏe hoặc tình huống an toàn đột xuất | `support_case`, `driver_status_log` |

> **Lưu ý đối chiếu:** Phải phân biệt tài xế hủy, khách hủy và hệ thống tự hủy; đồng thời xác định tài xế đã nhìn thấy thông tin nào trước khi hủy.

---

## 3. Ép khách hủy chuyến

* **Mô tả hành vi:** Tài xế không thực hiện nỗ lực hợp lý để đến đón, đứng yên, di chuyển sai hướng hoặc yêu cầu khách tự hủy nhằm tránh bị ghi nhận lỗi hủy chuyến.
* **Dấu hiệu nhận biết:** Khách là bên bấm hủy nhưng tài xế không tiến về điểm đón; ETA không giảm trong thời gian dài; nội dung chat hoặc cuộc gọi cho thấy tài xế đề nghị khách hủy; hành vi lặp lại với nhiều khách.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Chính khách chủ động muốn hủy | `trip_event`, `communication_log`, `support_case` |
| Không thể liên lạc với khách | `communication_log`, `trip_offer` |
| Khách thay đổi điểm đón hoặc điểm đến ngoài ứng dụng | `trip_event`, `communication_log`, `trip_fare`, `support_case` |
| Điểm đón bị chặn, cấm dừng hoặc không thể tiếp cận | `driver_gps_ping`, `map_context` |
| Tắc đường, tai nạn hoặc phân luồng khiến thời gian đến tăng mạnh | `map_context`, `trip_route`, `driver_gps_ping` |
| Tài xế đã đến gần điểm đón nhưng GPS hoặc geofence ghi nhận lệch | `driver_gps_ping`, `map_context` |
| Khách hủy ngay trước hoặc ngay khi tài xế đến | `trip_event`, `driver_gps_ping`, `trip_route` |

> **Lưu ý đối chiếu:** Việc GPS đứng yên trong thời gian ngắn hoặc không có bản ghi cuộc gọi chưa đủ chứng minh tài xế ép khách hủy. Cần xem toàn bộ chuỗi di chuyển, liên lạc và sự kiện hủy.

---

## 4. Tắt GPS hoặc ngắt kết nối ứng dụng khi đang thực hiện chuyến

* **Mô tả hành vi:** Chủ động tắt định vị, thu hồi quyền vị trí, đóng ứng dụng hoặc ngắt mạng trong lúc đang có chuyến nhằm tránh bị ghi nhận lộ trình, che giấu việc đi sai tuyến, dừng ngoài kế hoạch hoặc đón/trả khách ngoài ứng dụng.
* **Dấu hiệu nhận biết:** Chuỗi GPS ping bị ngắt đúng đoạn giữa chuyến rồi có lại; quyền vị trí hoặc quyền chạy nền bị thu hồi trong chuyến; ứng dụng chuyển background hoặc bị đóng nhiều lần quanh các điểm dừng; hành vi lặp lại ở nhiều chuyến; khoảng trống dữ liệu trùng với đoạn khách phản ánh.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Điện thoại hết pin hoặc sập nguồn giữa chuyến | `device_info`, `driver_status_log`, `driver_gps_ping` |
| Chế độ tiết kiệm pin hoặc hệ điều hành tự đóng ứng dụng chạy nền | `device_info`, `driver_gps_ping` |
| Đi qua hầm, khu vực sóng yếu hoặc mất kết nối mạng | `map_context`, `driver_gps_ping`, `app_event_log` |
| Ứng dụng bị crash, văng hoặc mất phiên đăng nhập | `app_event_log`, `driver_status_log`, `account_security_log` |
| Vô tình vuốt đóng ứng dụng hoặc tắt quyền vị trí | `device_info`, `app_event_log` |
| Sự cố nền tảng hoặc lỗi đồng bộ khiến ping không được ghi nhận | `app_event_log`, `driver_gps_ping` |
| Đổi hoặc khởi động lại thiết bị giữa chuyến | `device_info`, `account_security_log`, `trip_event` |

> **Lưu ý đối chiếu:** Ping thưa hoặc mất không chứng minh tài xế cố ý tắt. Cần xem thời điểm quyền vị trí thay đổi, dữ liệu gửi bù sau khi có mạng, sự cố nền tảng cùng thời điểm, vùng GPS kém trên tuyến và mức lặp lại giữa nhiều chuyến. Khoảng trống dữ liệu trùng đoạn khách khiếu nại chỉ là tín hiệu để chuyên viên xem xét, không phải kết luận.

---

## 5. Giả lập hoặc can thiệp dữ liệu vị trí

* **Mô tả hành vi:** Sử dụng công cụ mock location, can thiệp thiết bị hoặc thao túng dữ liệu vị trí để nhận chuyến tại khu vực khác, tạo hành trình giả hoặc làm sai khoảng cách tính cước.
* **Dấu hiệu nhận biết:** Tọa độ nhảy với vận tốc phi thực tế; đường đi không liên tục; thời gian tạo ping và thời gian server nhận ping bất thường; dữ liệu GPS mâu thuẫn với cảm biến; thiết bị có tín hiệu mock location hoặc integrity không đạt.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| GPS trôi khi đi qua hầm, tầng hầm hoặc khu nhà cao tầng | `driver_gps_ping`, `map_context` |
| Thiết bị cũ hoặc model thiết bị có chất lượng GPS kém | `device_info`, `driver_gps_ping` |
| Thiết bị vừa khởi động lại nên GPS chưa ổn định | `device_info`, `driver_gps_ping` |
| Chế độ tiết kiệm pin hoặc quyền chạy nền làm giảm tần suất lấy vị trí | `device_info`, `driver_status_log` |
| Phiên bản hệ điều hành hoặc ứng dụng có sự cố vị trí đã được ghi nhận | `app_event_log` |
| Mạng yếu khiến ping được gửi muộn hoặc gửi theo lô | `app_event_log`, `driver_gps_ping` (`created_at`, `received_at`) |
| Dịch vụ định vị của thiết bị tự chuyển giữa GPS, Wi-Fi và trạm phát sóng | `driver_gps_ping`, `device_info` |

* **Bảng bổ sung cần quét khi xác minh tín hiệu can thiệp:** `device_info`.

> **Lưu ý đối chiếu:** Thiết bị root, integrity thất bại hoặc có ứng dụng VPN chỉ là tín hiệu rủi ro, không phải bằng chứng kết luận độc lập. “Mạng yếu” có thể giải thích ping gửi chậm hoặc bị thiếu, nhưng thường không trực tiếp giải thích tọa độ GPS vật lý bị thay đổi.

---

## 6. Cho người khác mượn, thuê hoặc sử dụng tài khoản

* **Mô tả hành vi:** Người thực hiện chuyến không phải người đã đăng ký và được nền tảng xác minh, trừ trường hợp mô hình tài khoản đội xe hoặc người lái thay thế đã được phê duyệt.
* **Dấu hiệu nhận biết:** Khuôn mặt không khớp; liveness thất bại; thiết bị thay đổi bất thường; đăng nhập từ vị trí không hợp lý; hành vi vận hành thay đổi đột ngột; khách phản ánh tài xế thực tế không giống hồ sơ.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Tài xế đổi hoặc mất điện thoại | `device_info`, `account_security_log` |
| Xác thực khuôn mặt lỗi do ánh sáng, góc chụp, khẩu trang hoặc chất lượng camera | `account_security_log` |
| Tài khoản thuộc mô hình đội xe hoặc chia ca đã được nền tảng phê duyệt | `vehicle_registry`, `driver_status_log`, `policy_config` |
| Tài khoản bị chiếm quyền hoặc đăng nhập trái phép | `account_security_log` |
| Ảnh hồ sơ cũ khiến nhận dạng sai sau khi ngoại hình thay đổi | `account_security_log`, `vehicle_registry` |
| Khách nhận nhầm tài xế do nhiều xe hoặc tài xế đứng cùng điểm đón | `driver_gps_ping`, `trip_event`, `support_case` |

> **Lưu ý đối chiếu:** Lý do “người thân chạy hộ lúc tài xế ốm” giải thích hoàn cảnh nhưng không phủ nhận việc người khác sử dụng tài khoản. Nếu nền tảng không có cơ chế tài xế thay thế được phê duyệt, trường hợp này phải chuyển chuyên viên.

---

## 7. Chạy sai lộ trình hoặc cố tình đi vòng

* **Mô tả hành vi:** Lựa chọn lộ trình dài hơn không cần thiết nhằm tăng cước, kéo dài chuyến hoặc gây bất lợi cho khách.
* **Dấu hiệu nhận biết:** Lộ trình thực tế lệch đáng kể so với các tuyến hợp lý tại cùng thời điểm; quãng đường hoặc thời gian tăng mà không có sự kiện khách quan; phát sinh cước cao hơn; hành vi lặp lại.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Đường cấm, ngập, tắc hoặc xảy ra tai nạn | `map_context` |
| Khách yêu cầu đi tuyến đường khác | `communication_log`, `trip_event`, `support_case` |
| Khách yêu cầu ghé điểm phụ nhưng không cập nhật chuyến trên ứng dụng | `communication_log`, `trip_event`, `driver_gps_ping`, `trip_route` |
| Bản đồ sai, thiếu đường hoặc chưa cập nhật quy định giao thông | `map_context`, `trip_route`, `app_event_log` |
| Phân luồng, thi công hoặc có chốt chặn tạm thời | `map_context` |
| Tránh trạm thu phí theo yêu cầu của khách | `trip_fare`, `trip_route`, `communication_log` |
| Loại phương tiện không được phép đi theo tuyến gợi ý | `vehicle_registry`, `map_context` |

> **Lưu ý đối chiếu:** Không nên so sánh với duy nhất một tuyến gợi ý. Cần xét các tuyến hợp lý theo thời điểm, loại xe, giao thông, đường cấm và yêu cầu của khách, đồng thời tính tác động thực tế tới cước và thời gian.

---

## 8. Thái độ hoặc hành vi không phù hợp với khách

* **Mô tả hành vi:** Có hành vi thô lỗ, lăng mạ, đe dọa, quấy rối, phân biệt đối xử, từ chối phục vụ vì lý do cá nhân hoặc ứng xử không phù hợp trong chuyến đi.
* **Dấu hiệu nhận biết:** Khiếu nại của khách; nội dung chat có từ ngữ không phù hợp; nhiều phản ánh tương tự; báo cáo an toàn; đánh giá thấp kèm nội dung cụ thể.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Hai bên hiểu nhầm trong giao tiếp | `communication_log`, `support_case` |
| Sự việc là xung đột hai chiều, khách cũng có hành vi đe dọa hoặc xúc phạm | `support_case` |
| Tài xế phản ứng để bảo đảm an toàn trước hành vi nguy hiểm | `support_case`, `driver_gps_ping`, `trip_media` |
| Khiếu nại không đúng chuyến hoặc nhầm tài xế | `trip_event`, `vehicle_registry`, `support_case` |
| Có ghi âm, video hoặc dashcam cung cấp ngữ cảnh khác | `trip_media`, `support_case` |
| Nội dung tin nhắn bị hiểu sai do lỗi dịch, viết tắt hoặc thiếu ngữ cảnh | `communication_log`, `support_case` |

> **Lưu ý đối chiếu:** Áp lực, mệt mỏi hoặc làm việc nhiều giờ có thể là tình tiết để chuyên viên xem xét, nhưng không phủ nhận hành vi. Không được tự động bác khiếu nại dựa trên lịch sử khiếu nại của khách. Các vụ quấy rối, đe dọa hoặc phân biệt đối xử phải chuyển chuyên viên.

---

## 9. Vi phạm an toàn giao thông hoặc an toàn chuyến đi

* **Mô tả hành vi:** Thực hiện hành vi có nguy cơ gây mất an toàn như quá tốc độ, phanh hoặc tăng tốc nguy hiểm, sử dụng điện thoại khi lái xe, chở quá số người hoặc sử dụng phương tiện không bảo đảm tiêu chuẩn.
* **Dấu hiệu nhận biết:** Tốc độ vượt giới hạn trong một khoảng đủ dài; nhiều sự kiện tăng tốc, phanh gấp hoặc chuyển hướng bất thường; báo cáo của khách; dữ liệu kiểm định xe hết hạn.
* **Phân loại phụ (Subtypes) khi triển khai:** `SPEEDING`, `DANGEROUS_MANEUVER`, `DISTRACTED_DRIVING`, `PASSENGER_OVERLOAD`, `UNSAFE_VEHICLE`.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Tốc độ được tính sai do GPS nhảy hoặc ping thưa | `driver_gps_ping`, `device_info` |
| Giới hạn tốc độ đã thay đổi nhưng bản đồ chưa cập nhật | `map_context` |
| Tình huống khẩn cấp như đưa khách đi cấp cứu hoặc tránh nguy hiểm trực tiếp | `support_case`, `driver_gps_ping` |
| Khách khai báo sai số người hoặc phát sinh thêm hành khách tại điểm đón | `trip_event`, `communication_log`, `support_case` |
| Sự kiện phanh gấp hoặc đánh lái là để tránh va chạm | `map_context`, `trip_media` |
| Hồ sơ kiểm định hoặc bảo hiểm đã gia hạn nhưng hệ thống chưa đồng bộ | `vehicle_registry`, `app_event_log` |

> **Lưu ý đối chiếu:** Tình huống khẩn cấp không phủ nhận việc quá tốc độ đã xảy ra mà là tình tiết phải chuyển chuyên viên. Không kết luận quá tốc độ từ một GPS ping đơn lẻ.

---

## 10. Xác nhận giao hàng không đúng thực tế hoặc chiếm dụng hàng hóa

* **Mô tả hành vi:** Xác nhận đã giao khi chưa giao; giao sai người; không giao đủ hàng; chiếm dụng hàng; hoặc lợi dụng quy trình hủy, hoàn tiền và bồi thường.
* **Dấu hiệu nhận biết:** Vị trí khi bấm “đã giao” xa địa chỉ; không có bằng chứng giao theo quy định; OTP không khớp; ảnh giao hàng không liên quan; tỷ lệ hoàn tiền hoặc mất hàng cao bất thường.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Khách không nghe máy và yêu cầu để hàng tại cửa | `communication_log`, `delivery_order`, `driver_gps_ping` |
| Khách nhập sai địa chỉ hoặc đổi địa chỉ sau khi tài xế nhận hàng | `delivery_order`, `map_context`, `communication_log` |
| Khách nhờ người khác nhận hộ | `delivery_order`, `communication_log` |
| Quán giao thiếu, sai món hoặc đóng gói không đúng | `delivery_order` |
| Khách hủy sau khi tài xế đã lấy hàng | `delivery_order`, `payment_transaction`, `support_case` |
| Ứng dụng không cập nhật hoặc đồng bộ sai trạng thái giao hàng | `app_event_log`, `delivery_order` |
| Tòa nhà hoặc khu vực không cho tài xế vào, khách đồng ý nhận tại vị trí khác | `driver_gps_ping`, `communication_log`, `map_context`, `delivery_order` |

> **Lưu ý đối chiếu:** Không có ảnh chỉ là bằng chứng mâu thuẫn nếu loại đơn và chính sách tại thời điểm đó bắt buộc phải có ảnh. Cần kiểm tra thêm OTP, chữ ký, metadata ảnh và chính sách “để tại cửa”.

---

## 11. Di chuyển khi tài khoản ở trạng thái offline

* **Mô tả hành vi:** Tài khoản được ghi nhận offline nhưng thiết bị hoặc dữ liệu đồng bộ sau đó cho thấy phương tiện vẫn di chuyển. Đây có thể là tín hiệu chuyến ngoài nền tảng, nhưng không phải bằng chứng vi phạm độc lập.
* **Dấu hiệu nhận biết:** Trạng thái offline nhưng có telemetry nền hoặc dữ liệu gửi bù cho thấy di chuyển liên tục; lộ trình có hình dạng giống chuyến vận chuyển; hành vi lặp lại ngay sau khi từ chối hoặc hủy chuyến.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Hết ca và đang về nhà, đi ăn hoặc nghỉ | `driver_status_log`, `driver_gps_ping`, `map_context` |
| Di chuyển phục vụ công việc hoặc nhu cầu cá nhân | `driver_gps_ping`, `trip_event`, `driver_status_log` |
| Ứng dụng crash hoặc mất phiên khiến tài khoản bị chuyển offline | `app_event_log`, `account_security_log`, `driver_status_log` |
| Ứng dụng chỉ chạy nền hoặc telemetry được gửi bù sau khi có mạng | `driver_status_log`, `driver_gps_ping`, `app_event_log` |
| Xe đi sửa, bảo dưỡng hoặc kiểm định | `depot_repair_order`, `vehicle_registry`, `driver_gps_ping` |
| Người khác di chuyển phương tiện khi tài xế không làm việc | `vehicle_registry`, `driver_status_log`, `support_case` |
| Tài xế sử dụng nền tảng khác trong trường hợp hợp đồng cho phép | `policy_config`, `driver_status_log` |

> **Lưu ý đối chiếu:** Tài xế di chuyển khi offline không mặc nhiên là vi phạm. Case chỉ nên được dùng như tín hiệu điều tra và phải kết hợp với chính sách, hợp đồng và bằng chứng khác.

---

## 12. Nhận rồi hủy chuyến để ưu tiên nền tảng khác, trái quy định áp dụng

* **Mô tả hành vi:** Nhận chuyến trên hệ thống rồi trì hoãn hoặc hủy nhằm chuyển sang cơ hội khác, trong trường hợp hành vi đó bị hạn chế rõ ràng bởi hợp đồng hoặc chính sách có hiệu lực.
* **Dấu hiệu nhận biết:** Thường xuyên nhận rồi hủy trong thời gian ngắn; không di chuyển về điểm đón; app liên tục chuyển foreground/background quanh thời điểm hủy; hành vi tập trung ở các chuyến có giá trị thấp.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Hợp đồng hoặc chính sách tại thời điểm đó không cấm sử dụng nhiều nền tảng | `policy_config` |
| Chuyến được nhận nhầm do độ trễ mạng hoặc ứng dụng | `app_event_log`, `trip_offer` |
| Tài xế đang hoàn thành một hoạt động đã được chính sách cho phép | `driver_status_log`, `trip_event`, `policy_config`, `support_case` |
| Thiết bị hết pin, khởi động lại hoặc mất kết nối sau khi nhận chuyến | `device_info`, `account_security_log` |
| Khách yêu cầu hủy hoặc thực hiện giao dịch qua kênh hỗ trợ khác | `communication_log`, `trip_event`, `support_case` |
| Tài xế gặp tình huống an toàn hoặc sự cố phương tiện đột xuất | `support_case`, `depot_repair_order` |

> **Lưu ý đối chiếu:** Chỉ mở case này nếu chính sách hoặc hợp đồng thực sự hạn chế hành vi cụ thể tại thời điểm xảy ra sự kiện. Không nên mặc định việc cài đặt hoặc sử dụng nhiều ứng dụng là vi phạm. Tránh dùng danh sách ứng dụng cài trên thiết bị nếu không có cơ sở pháp lý, chính sách và sự đồng ý phù hợp.

---

## 13. Treo ứng dụng để giữ giờ online, thứ hạng hoặc điều kiện thưởng

* **Mô tả hành vi:** Duy trì trạng thái online nhưng không thực sự sẵn sàng nhận chuyến nhằm tích lũy giờ hoạt động, giữ vị trí trong hàng đợi hoặc đạt điều kiện thưởng.
* **Dấu hiệu nhận biết:** Online kéo dài nhưng gần như không di chuyển; không phản hồi nhiều offer; hành vi lặp lại gần mốc thưởng; heartbeat vẫn hoạt động nhưng ứng dụng không có tương tác; vị trí đứng yên ngoài các khu vực chờ hợp lệ.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Nghỉ ngắn để ăn, vệ sinh hoặc xử lý việc cá nhân | `driver_status_log`, `driver_gps_ping` |
| Khu vực ít nhu cầu nên không nhận được offer | `trip_offer` |
| Đang ở hàng đợi hợp lệ tại sân bay, bến xe hoặc điểm đón tập trung | `driver_status_log`, `map_context`, `trip_offer` |
| Đang chờ khách hoặc chờ đơn đã nhận | `trip_event`, `delivery_order`, `driver_gps_ping` |
| Quên tắt trạng thái online | `app_event_log`, `driver_status_log`, `trip_offer` |
| Ứng dụng không tự chuyển offline sau khi mất tương tác | `app_event_log`, `policy_config` |

> **Lưu ý đối chiếu:** Không kết luận chỉ vì GPS đứng yên. Cần kiểm tra tài xế có nhận offer hay không, offer có được hiển thị không, có đang ở khu vực chờ hợp lệ không và thời gian online có tạo ra lợi ích cụ thể hay không.

---

## 14. Dùng bot hoặc công cụ tự động nhận chuyến

* **Mô tả hành vi:** Sử dụng phần mềm, script, dịch vụ trợ năng hoặc thiết bị can thiệp để tự động nhận chuyến, ưu tiên chuyến giá cao hoặc tạo lợi thế không công bằng.
* **Dấu hiệu nhận biết:** Thời gian phản hồi cực ngắn và quá đồng đều trong nhiều offer; nhận chuyến khi màn hình hoặc ứng dụng không ở trạng thái phù hợp; chuỗi thao tác lặp lại máy móc; phát hiện tín hiệu automation.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Tài xế thao tác nhanh theo thói quen | `trip_offer` |
| Tài xế sử dụng tính năng trợ năng hợp lệ nhưng không tự động bấm nhận | `device_info`, `app_event_log`, `policy_config` |
| Tính năng auto-accept do chính nền tảng cung cấp và được bật hợp lệ | `policy_config`, `app_event_log` |
| Offer hiển thị sớm trên thiết bị nhưng thời gian server được ghi nhận muộn hoặc sai | `trip_offer`, `app_event_log` |
| Có người hỗ trợ thao tác trên thiết bị trong mô hình đội xe được cho phép | `vehicle_registry`, `driver_status_log`, `device_info`, `policy_config` |
| Sự kiện nhận chuyến bị ghi trùng hoặc sai timestamp | `trip_offer`, `app_event_log` |

* **Bảng bổ sung cần quét:** `device_info`.

> **Lưu ý đối chiếu:** Không kết luận từ một lần nhận nhanh. Cần đánh giá phân phối của nhiều sự kiện, độ biến thiên thời gian phản hồi và trạng thái thiết bị. Tính năng trợ năng tự động bấm nhận vẫn có thể vi phạm nếu chính sách cấm automation.

---

## 15. Bấm “đã đón”, “đã giao” hoặc “hoàn thành” sai thời điểm

* **Mô tả hành vi:** Xác nhận một trạng thái chuyến trước khi sự kiện thực tế xảy ra, hoặc hoàn thành chuyến sớm nhằm nhận chuyến kế tiếp, giảm thời gian chờ hoặc làm thay đổi cước.
* **Dấu hiệu nhận biết:** Vị trí lúc tạo sự kiện cách xa điểm đón hoặc trả; thời gian sự kiện không khớp chuỗi GPS; khách xác nhận chưa được đón hoặc chưa nhận hàng; hành vi lặp lại.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| GPS lệch tại điểm đón hoặc trả | `driver_gps_ping`, `map_context` |
| Khách lên hoặc xuống tại vị trí khác theo yêu cầu | `trip_event`, `communication_log`, `driver_gps_ping` |
| Tài xế chờ ở cổng, đầu ngõ hoặc vị trí gần nhất có thể tiếp cận | `map_context`, `driver_gps_ping`, `communication_log` |
| Tài xế bấm nhầm do thao tác vội | `app_event_log` |
| Mất mạng nên sự kiện được tạo trên thiết bị nhưng đồng bộ lên server muộn | `app_event_log` |
| Ứng dụng lag hoặc gửi lặp sự kiện | `app_event_log` |
| Khách xuống sớm hơn điểm đích đã ghim | `driver_gps_ping`, `trip_route`, `trip_event`, `communication_log` |

> **Lưu ý đối chiếu:** Phải phân biệt rõ `event_created_at`, `event_received_at` và `event_synced_at`. Server nhận sự kiện muộn không đồng nghĩa tài xế bấm sai thời điểm.

---

## 16. Sử dụng xe khác với xe đã đăng ký hoặc được phê duyệt

* **Mô tả hành vi:** Dùng phương tiện, biển số hoặc loại xe khác với hồ sơ hiển thị cho khách và hồ sơ đã được nền tảng phê duyệt.
* **Dấu hiệu nhận biết:** Khách phản ánh biển số hoặc màu xe không khớp; ảnh xác minh phương tiện khác hồ sơ; dữ liệu kiểm định hoặc thiết bị gắn xe không khớp; thay đổi xe nhưng không có phê duyệt.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Xe chính đang sửa hoặc bảo dưỡng | `depot_repair_order`, `vehicle_registry` |
| Tài xế đã gửi yêu cầu đổi xe nhưng hệ thống chưa hoàn tất cập nhật | `vehicle_registry` |
| Xe thay thế đã được phê duyệt tạm thời | `vehicle_registry` |
| Tài xế thuê xe thay thế theo chương trình được nền tảng chấp thuận | `vehicle_registry` |
| Khách nhìn nhầm xe trong khu vực có nhiều phương tiện giống nhau | `support_case`, `driver_gps_ping`, `trip_event`, `trip_media` |
| Hồ sơ xe đã được duyệt nhưng dữ liệu hiển thị cho khách chưa đồng bộ | `vehicle_registry`, `app_event_log` |

> **Lưu ý đối chiếu:** Lý do “xe chính đang sửa”, “xe của người thân” hoặc “đang chờ duyệt” không tự động làm phương tiện thay thế hợp lệ. Cần có phê duyệt tạm thời hoặc quy định cho phép tại thời điểm thực hiện chuyến.

---

## 17. Yêu cầu phí hoặc bồi thường có dấu hiệu không chính xác hoặc trùng lặp

* **Mô tả hành vi:** Gửi yêu cầu thu phí vệ sinh, bồi thường hư hỏng, thanh toán thiếu hoặc sự cố an toàn nhưng bằng chứng có dấu hiệu không thuộc chuyến, bị chỉnh sửa hoặc đã sử dụng cho yêu cầu khác.
* **Dấu hiệu nhận biết:** Số lượng yêu cầu cao bất thường so với nhóm tương đồng; ảnh giống hoặc trùng ảnh cũ; metadata không khớp thời gian chuyến; cùng một hóa đơn được sử dụng nhiều lần; nội dung yêu cầu theo mẫu lặp lại.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Xe thực sự bị bẩn hoặc hư hỏng trong chuyến | `trip_media`, `support_case` |
| Tài xế đã vệ sinh hoặc sửa chữa tại cơ sở ngoài hệ thống | `vehicle_registry`, `support_case`, `trip_media` |
| Khách chưa trả hoặc trả thiếu tiền mặt | `payment_transaction`, `trip_fare`, `support_case` |
| Ảnh giống nhau do chụp cùng một vị trí hoặc hệ thống tải lại ảnh cũ | `trip_media`, `app_event_log` |
| Tài xế chọn nhầm khách hoặc nhầm chuyến khi gửi yêu cầu | `trip_event`, `support_case` |
| Cổng thanh toán hoặc ứng dụng ghi nhận sai trạng thái | `payment_transaction`, `app_event_log` |
| Có sự cố an toàn thực tế | `support_case`, `trip_media` |

> **Lưu ý đối chiếu:** Tỷ lệ khiếu nại cao không tự động chứng minh gian dối. Nên dùng `hash` và `perceptual hash` để phát hiện ảnh tái sử dụng, đồng thời kiểm tra thời điểm tải, metadata và liên kết với đúng chuyến. Nếu cơ sở ngoài hệ thống không xác minh được, trả kết quả *“cần xác minh thủ công”*.

---

## 18. Để offer hết thời gian thay vì chủ động từ chối

* **Mô tả hành vi:** Không bấm nhận hoặc từ chối offer nhằm tránh ảnh hưởng chỉ số từ chối, trong khi thực tế đang lọc chuyến theo giá, quãng đường hoặc điểm đến.
* **Dấu hiệu nhận biết:** Tỷ lệ timeout cao so với baseline phù hợp; timeout tập trung ở cuốc ngắn, giá thấp hoặc khu vực không mong muốn; ứng dụng đã hiển thị offer nhưng không có thao tác; hành vi lặp lại gần các mốc thưởng.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Đang điều khiển phương tiện nên không thể thao tác an toàn | `driver_gps_ping`, `trip_offer`, `driver_status_log` |
| Thiết bị không nhận được thông báo | `trip_offer` (`sent`, `delivered`, `displayed`), `device_info`, `app_event_log` |
| Offer được gửi nhưng ứng dụng không hiển thị | `trip_offer`, `app_event_log` |
| Mạng yếu hoặc mất kết nối | `app_event_log`, `driver_status_log`, `trip_offer` |
| Ứng dụng ở background, hệ điều hành chặn thông báo hoặc tiết kiệm pin | `driver_status_log`, `device_info` |
| Tài xế đang xử lý chuyến hoặc nhiệm vụ khác | `trip_event`, `delivery_order`, `driver_status_log`, `trip_offer` |
| Offer bị thu hồi hoặc hết hạn sớm hơn thời gian hiển thị | `trip_offer`, `app_event_log` |

> **Lưu ý đối chiếu:** Cờ `notification_sent = true` chưa chứng minh tài xế đã nhìn thấy offer. Cần kiểm tra trạng thái gửi, nhận, hiển thị, heartbeat và thời lượng offer thực tế.

---

## 19. Thông đồng với khách, quán hoặc tài xế khác

* **Mô tả hành vi:** Một nhóm tài khoản phối hợp tạo chuyến, đơn hàng, hoàn tiền, khuyến mãi hoặc yêu cầu bồi thường nhằm chia lợi ích tài chính.
* **Dấu hiệu nhận biết:** Cụm tài khoản tương tác khép kín; cùng thiết bị, IP hoặc phương thức thanh toán; đơn hàng có mẫu thời gian và tuyến đường lặp lại; tỷ lệ hoàn tiền cao; dòng tiền hoặc thưởng tập trung vào nhóm liên quan.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Các bên có quan hệ thật nhưng giao dịch vẫn có hoạt động và thanh toán hợp lệ | `account_link`, `trip_event`, `payment_transaction` |
| Tài xế hoạt động cố định trong khu vực nên thường gặp cùng khách hoặc quán | `delivery_order` |
| Hệ thống phân phối thường xuyên tài xế cho cùng quán do vị trí và thời gian hoạt động | `trip_offer`, `account_link`, `driver_gps_ping` |
| Khuyến mãi tạo ra hành vi giống nhau giữa nhiều người dùng hợp lệ | `policy_config`, `payment_transaction` |
| Hoàn tiền hợp lệ do quán giao thiếu, sai hoặc hủy đơn | `payment_transaction`, `delivery_order` |
| Các tài khoản dùng chung mạng tại gia đình, quán hoặc khu công cộng | `account_security_log`, `device_info` |
| Dòng tiền trùng do sử dụng phương thức thanh toán của hộ gia đình hoặc doanh nghiệp | `payment_transaction`, `account_link` |

> **Lưu ý đối chiếu:** Quen biết không loại trừ khả năng thông đồng, nhưng cũng không phải bằng chứng vi phạm. Cần kết hợp đồ thị liên kết với dòng tiền, hành trình thực tế, chuỗi hoàn tiền, khuyến mãi và bằng chứng hoàn thành dịch vụ.

---

## 20. Lạm dụng dữ liệu hoặc thông tin liên hệ của khách hàng

* **Mô tả hành vi:** Sử dụng số điện thoại, địa chỉ, nội dung chuyến đi hoặc thông tin khác của khách cho mục đích ngoài việc thực hiện và hỗ trợ chuyến, như chào mời chạy ngoài ứng dụng, liên hệ dai dẳng hoặc quấy rối.
* **Dấu hiệu nhận biết:** Khách phản ánh bị tài xế liên hệ sau chuyến; cuộc gọi được thực hiện ngoài masked call; tài xế liên hệ nhiều lần không liên quan đến chuyến; nhiều khách có phản ánh tương tự.

| Lý do tài xế đưa ra | Bảng cần quét |
| :--- | :--- |
| Liên hệ để trả lại tài sản khách bỏ quên | `support_case`, `communication_log`, `trip_event` |
| Khách chủ động liên hệ lại trước | `communication_log`, `support_case` |
| Chuyến hoặc giao dịch chưa hoàn tất, cần xác nhận điểm đón, điểm trả hoặc thanh toán | `trip_event`, `delivery_order`, `communication_log` |
| Cuộc gọi được thực hiện trong thời hạn masked call và đúng mục đích chuyến đi | `communication_log`, `policy_config`, `trip_event` |
| Hai bên đã quen biết trước chuyến đi | `account_link`, `support_case` |
| Hệ thống chuyển tiếp hoặc hiển thị lại cuộc gọi cũ khiến khách hiểu nhầm thời điểm liên hệ | `communication_log`, `app_event_log` |

> **Lưu ý đối chiếu:** Việc khách chủ động liên hệ không cho phép tài xế tiếp tục liên hệ nhiều lần hoặc dùng thông tin cho mục đích khác. Nền tảng thường chỉ có thể xác minh đầy đủ các kênh liên lạc do mình quản lý. Các vụ quấy rối, đe dọa hoặc sử dụng dữ liệu sai mục đích phải chuyển chuyên viên.

---

## Thông tin mỗi bảng cần trả về cho Agent

> Danh sách trường dưới đây là gợi ý tối thiểu để Agent đối chiếu được lời giải trình. Tên trường là giả định, cần ánh xạ sang schema thực tế. Các trường định danh khách hàng nên được ẩn danh hoặc băm, chỉ chuyên viên mới có quyền xem bản đầy đủ.

### A. Trường chung cho mọi bảng

| Trường | Ý nghĩa |
| :--- | :--- |
| `driver_id` | Tài xế đang được đối chiếu |
| `trip_id` / `order_id` | Chuyến hoặc đơn liên quan (nếu có) |
| `record_id` và `source_table` | Mã bản ghi và bảng nguồn thật, để chuyên viên truy ngược khi cần |
| `event_time` (kèm múi giờ) | Thời điểm sự kiện, thống nhất một múi giờ để so khớp với bằng chứng |
| `data_status` | `FOUND`, `NO_EVENT` (có thu thập nhưng không có sự kiện), `NOT_COLLECTED` (hệ thống không thu thập), `EXPIRED` (quá thời hạn lưu), `SOURCE_ERROR` (nguồn dữ liệu lỗi) |
| `query_window` | Khoảng thời gian đã quét (`from_time`, `to_time`) để chuyên viên biết phạm vi kiểm tra |

### B. Trường riêng theo từng bảng

#### `trip_event`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `event_type`, `actor` (tài xế, khách, hệ thống) | Xác định ai làm gì: hủy, đón, dừng, hoàn thành, đổi hành trình |
| `event_created_at`, `event_received_at`, `event_synced_at` | Phân biệt thời điểm bấm, thời điểm server nhận và thời điểm đồng bộ |
| `lat`, `lng` tại thời điểm sự kiện | So với điểm đón, điểm trả |
| `cancel_by`, `cancel_reason_code` | Phân biệt tài xế hủy, khách hủy, hệ thống hủy |
| `pickup`, `dropoff` (tọa độ, địa chỉ), `service_type` | Đối chiếu thay đổi điểm đón, điểm đến và loại dịch vụ |
| `wait_started_at`, `wait_duration` | Đối chiếu thời gian chờ quy định |
| `rating`, `customer_id` (đã ẩn danh) | Xác định cặp tài xế-khách lặp lại |

#### `driver_gps_ping`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `created_at`, `received_at` | Phát hiện ping gửi muộn hoặc gửi theo lô |
| `lat`, `lng`, `accuracy_m`, `speed`, `heading` | Dựng chuỗi di chuyển, tính tốc độ, phát hiện nhảy tọa độ |
| `provider` (GPS, Wi-Fi, cell), `satellite_count` | Đánh giá chất lượng định vị |
| `is_background`, `is_mock_flag` | Ping nền hoặc có cờ giả lập vị trí |
| `gap_seconds` so với ping trước (tính sẵn) | Phát hiện khoảng trống dữ liệu |
| `distance_to_point` (tính sẵn theo điểm cần so, ví dụ điểm đón, depot) | Giảm việc tính lặp ở phía agent |

#### `driver_status_log`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `status`, `from_time`, `to_time` | Online, offline, bận, trong ca |
| `status_source` (tài xế chủ động, hết phiên, crash, timeout, hệ thống) | Phân biệt tài xế tự tắt hay bị chuyển offline |
| `app_state` (foreground, background), `screen_on` | Trạng thái app và màn hình |
| `last_heartbeat_at`, `heartbeat_gap` | Phát hiện mất kết nối |
| `shift_id`, `queue_id`, `queue_zone` | Ca làm và hàng đợi hợp lệ |

#### `communication_log`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `channel` (chat, cuộc gọi), `direction`, `via_masked` | Kênh liên lạc và có qua masked call hay không |
| `started_at`, `duration_sec`, `answered`, `attempt_no` | Số lần thử gọi, kết nối hay nhỡ |
| `sender_role`, `message_text` hoặc bản tóm tắt | Nội dung thể hiện yêu cầu hủy, đổi điểm, phụ thu, mời chạy ngoài app |
| `moderation_flag` | Cờ nội dung không phù hợp đã có sẵn |

#### `app_event_log`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `event_type` (crash, lỗi API, lag, đồng bộ, push, thao tác, sự cố nền tảng) | Phân loại lỗi tài xế viện dẫn |
| `client_time`, `server_time`, `api_latency_ms` | Độ trễ giữa thiết bị và server |
| `error_code`, `app_version`, `os_version`, `network_type` | Khớp phiên bản và lỗi đã ghi nhận |
| `incident_id`, `incident_scope` (khu vực, số tài xế bị ảnh hưởng), `incident_start`, `incident_end` | Sự cố có thật và phạm vi ảnh hưởng |

#### `trip_offer`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `offer_id`, `sent_at`, `delivered_at`, `displayed_at` | Offer đã gửi, đến thiết bị và hiển thị chưa |
| `responded_at`, `response` (nhận, từ chối, timeout), `response_time_ms` | Hành vi phản hồi |
| `offer_ttl`, `revoked_at`, `expired_at` | Offer bị thu hồi hoặc hết hạn sớm |
| `price`, `pickup`, `dropoff`, `distance_to_pickup`, `service_type` | Nội dung tài xế đã nhìn thấy trước khi hủy hoặc bỏ qua |

#### `device_info`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `device_id`, `model`, `os_version`, `app_version` | Nhận diện thiết bị và phiên bản |
| `battery_level` theo thời gian, `power_saving_mode` | Hết pin, tiết kiệm pin |
| `location_permission`, `background_permission`, `notification_permission` | Quyền ảnh hưởng đến GPS và thông báo |
| `network_type`, `last_boot_at` | Mạng yếu, khởi động lại |
| `integrity_flags` (`mock_location`, `rooted`, `attestation_result`, `automation_flag`) nếu có | Tín hiệu rủi ro, chỉ để tham khảo, không kết luận độc lập |
| `first_seen_at`, `linked_account_count` | Thiết bị mới, thiết bị dùng chung nhiều tài khoản |

#### `depot_repair_order`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `ticket_id`, `plate`, `depot_id`, `depot_name`, `is_partner` | Mã phiếu tồn tại, xưởng có trong hệ thống không |
| `depot_lat`, `depot_lng` | So với GPS cuối trước khi offline |
| `check_in`, `check_out`, `ticket_created_at` | Khung giờ xe ở xưởng và thời điểm tạo phiếu (phát hiện ghi bù) |
| `repair_items`, `can_drive_after` (nếu có), `cost` | Hạng mục có đủ nghiêm trọng để xe không chạy được |
| `submitted_by`, `evidence_ref` | Nguồn nhập phiếu, ảnh hoặc biên lai đi kèm |

#### `support_case`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `case_id`, `case_type` (khiếu nại, SOS, an toàn, sự cố, tài sản bỏ quên, yêu cầu phí, bồi thường, xác minh thủ công) | Phân loại hồ sơ |
| `trip_id`, `created_at`, `created_by`, `status` | Liên kết với chuyến và thời điểm tạo |
| `summary`, `transcript_ref`, `evidence_refs` | Nội dung và bằng chứng đính kèm |
| `outcome`, `handler_note` | Kết quả xử lý trước đó |
| `repeat_count_30d`, `repeat_count_90d` (tính sẵn) | Tài xế dùng lại cùng loại lý do hoặc bị khiếu nại cùng loại bao nhiêu lần |

#### `trip_fare`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `quoted_fare`, `final_fare`, `currency` | Giá tạm tính và giá cuối |
| `fare_items` (cước cơ bản, quãng đường, thời gian, cầu đường, bến bãi, tip) | Phân tách từng khoản |
| `adjustments` (lý do, thời điểm, người điều chỉnh) | Điều chỉnh cước do đổi điểm, thêm điểm dừng |
| `payment_method`, `receipt_id` | Hình thức thanh toán và biên lai |

#### `payment_transaction`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `txn_id`, `txn_type` (thanh toán, ví, tiền mặt, hoàn tiền, thưởng, khuyến mãi), `amount`, `status` | Dòng tiền và trạng thái |
| `method`, `instrument_id` (đã băm) | Phát hiện dùng chung phương thức thanh toán |
| `created_at`, `ref_trip_id`, `counterpart_account` (đã ẩn danh) | Liên kết chuyến và đối tượng |
| `refund_reason`, `promo_id`, `gateway_error_code` | Hoàn tiền, khuyến mãi, lỗi cổng thanh toán |

#### `trip_route`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `actual_polyline`, `actual_distance`, `actual_duration` | Lộ trình thực tế |
| `alternative_routes` (quãng đường, thời gian, đặc điểm) | Các tuyến hợp lý để so sánh, không chỉ một tuyến gợi ý |
| `eta_series` | ETA có giảm khi tài xế tiến về điểm đón không |
| `deviation_metrics` (tính sẵn: chênh lệch quãng đường, thời gian, đoạn đi vòng) | Đo mức lệch tuyến |

#### `map_context`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `type` (giao thông, sự cố, cấm đường, thời tiết, giới hạn tốc độ, POI, geofence) | Loại bối cảnh |
| `area` hoặc `polygon`, `valid_from`, `valid_to`, `severity`, `source` | Khu vực, hiệu lực và nguồn dữ liệu |
| `map_version`, `speed_limit`, `restriction_type`, `accessibility_note` | Bản đồ cũ, giới hạn tốc độ, hạn chế vào điểm đón |
| `gps_quality_zone` | Khu vực có GPS kém (hầm, nhà cao tầng) |

#### `vehicle_registry`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `plate`, `vehicle_type`, `vehicle_color`, `owner` | Nhận diện xe |
| `assigned_driver_id`, `assignment_from`, `assignment_to` | Xe được gán cho ai và trong khoảng nào |
| `approval_status`, `temporary_approval_from`, `temporary_approval_to` | Phê duyệt xe, kể cả tạm thời |
| `inspection_valid_until`, `insurance_valid_until`, `document_submitted_at` | Hiệu lực giấy tờ và ngày nộp gia hạn |
| `change_request_status`, `change_request_at`, `rental_contract_ref` | Yêu cầu đổi xe và thuê xe |

#### `policy_config`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `policy_id`, `version`, `effective_from`, `effective_to` | Quy định có hiệu lực tại thời điểm sự kiện không |
| `rule_summary` | Nội dung quy định áp dụng |
| `acknowledged_at`, `notification_sent_at`, `notification_read_at` | Tài xế đã nhận, đã đọc, đã xác nhận quy định chưa |
| `contract_type`, `allow_multi_app`, `wait_time_threshold`, `fee_rules`, `promo_rules` | Các ngưỡng và cho phép theo hợp đồng |

#### `account_security_log`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `event_type` (đăng nhập, đổi mật khẩu, khôi phục, đổi thiết bị, xác minh khuôn mặt, liveness) | Loại sự kiện |
| `event_time`, `device_id`, `ip`, `ip_geo` | Nơi và thiết bị đăng nhập |
| `result`, `failure_reason` | Thành công, thất bại và lý do |
| `face_match_score`, `liveness_score`, `attempt_count` | Chất lượng xác minh |
| `profile_change_history` | Thay đổi ảnh, số điện thoại, hồ sơ |

#### `trip_media`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `media_id`, `media_type`, `trip_id`, `uploaded_by`, `uploaded_at` | Ảnh hoặc video thuộc chuyến nào, ai tải, lúc nào |
| `exif_time`, `exif_gps`, `device_model` | So với thời gian và vị trí của chuyến |
| `file_hash`, `perceptual_hash`, `similar_media_ids` | Phát hiện ảnh tái sử dụng hoặc ảnh giống nhau giữa nhiều yêu cầu |
| `edit_flag` | Dấu hiệu bị chỉnh sửa (nếu có công cụ phát hiện) |

#### `delivery_order`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `order_id`, `event_type`, `event_time`, `driver_lat`, `driver_lng` tại sự kiện | Vị trí tài xế khi bấm "đã lấy", "đã giao" |
| `address_original`, `address_changed`, `address_changed_at` | Khách đổi hoặc nhập sai địa chỉ |
| `otp_result`, `proof_type`, `proof_ref`, `receiver_confirmation` | Bằng chứng giao hàng |
| `merchant_id`, `handover_time`, `package_scan_result` | Bàn giao tại quán, quét kiện |
| `refund_status`, `merchant_complaint_ref` | Hoàn tiền và khiếu nại từ quán |

#### `account_link`

| Trường | Dùng để đối chiếu |
| :--- | :--- |
| `account_id`, `related_account_id`, `link_type` (thiết bị, IP, thanh toán, quan hệ đã khai, doanh nghiệp) | Loại liên kết giữa các tài khoản |
| `link_strength`, `first_seen`, `last_seen` | Mức độ chặt và thời gian tồn tại liên kết |
| `shared_device_ids`, `shared_ip_count`, `shared_instrument_count` | Mức trùng thiết bị, IP, phương thức thanh toán |
| `trips_together_count`, `trips_together_30d`, `merchant_orders_count` | Tần suất tương tác giữa tài xế với khách hoặc quán |

---

## Mã lý do (Reason codes) cho rule-based

> **Cách gom nhóm:** 20 case ở trên có tổng cộng **131 lý do** (mỗi case 6-7 lý do). Các lý do giống nhau giữa nhiều case được gom thành 10 nhóm, mỗi nhóm một mã. Rule viết theo **mã lý do**, không viết theo case; case chỉ truyền tham số (`driver_id`, `trip_id`/`order_id`, cửa sổ thời gian). Cách gom là phân loại thủ công, cần rà lại khi ánh xạ sang schema và chính sách thực tế.

| # | Mã lý do | Nhóm | Số lý do | Số case | Bảng quét | Rule kiểm tra |
| :-: | :--- | :--- | :-: | :-: | :--- | :--- |
| 1 | `APP_SYSTEM_ERROR` | Lỗi app, hệ thống, đồng bộ, sai timestamp | 21 | 15 | `app_event_log`, `trip_offer`, `trip_event` | **Hỗ trợ:** có incident hoặc lỗi API trùng cửa sổ thời gian và phạm vi ảnh hưởng gồm tài xế này; hoặc `created_at` khác xa `received_at`/`synced_at`. **Mâu thuẫn:** không có sự cố; offer đã `displayed`. |
| 2 | `CUSTOMER_REQUEST` | Khách yêu cầu, đổi điểm, hủy, không liên lạc được | 21 | 10 | `communication_log`, `trip_event`, `support_case` | **Hỗ trợ:** có chat hoặc cuộc gọi trước sự kiện; `trip_event` ghi đổi điểm hoặc `cancel_by` là khách. **Mâu thuẫn:** không có liên lạc; chính tài xế đề nghị hủy. |
| 3 | `DEVICE_ISSUE` | Thiết bị: hết pin, tiết kiệm pin, khởi động lại, đổi máy | 11 | 5 | `device_info`, `driver_status_log`, `driver_gps_ping` | **Hỗ trợ:** pin tụt sát 0 trước khoảng trống GPS; `last_boot_at` sau khoảng trống; có đổi thiết bị. **Mâu thuẫn:** pin còn cao; quyền vị trí bị tắt thủ công. |
| 4 | `VEHICLE_FLEET` | Xe sửa, xe thay thế, mô hình đội xe | 11 | 7 | `vehicle_registry`, `depot_repair_order` | **Hỗ trợ:** phiếu sửa hoặc phê duyệt tạm thời có trước sự kiện; GPS gần xưởng. **Mâu thuẫn:** phiếu tạo sau sự kiện (ghi bù); không có phê duyệt; xưởng không tồn tại. |
| 5 | `ROAD_MAP_CONTEXT` | Đường cấm, tắc, bản đồ sai, điểm đón khó vào | 10 | 7 | `map_context`, `driver_gps_ping`, `trip_route` | **Hỗ trợ:** `map_context` có cấm đường, sự cố hoặc giao thông nặng, hiệu lực và vị trí khớp lộ trình. **Mâu thuẫn:** có tuyến thay thế hợp lý; không có hạn chế nào. |
| 6 | `RELATION_SHARED_NETWORK` | Quen biết thật, dùng chung mạng hoặc thanh toán | 9 | 3 | `account_link`, `account_security_log`, `device_info`, `payment_transaction` | Chỉ là bối cảnh, không chứng minh gì. Trả về mức liên kết, số chuyến chung, dòng tiền quay lại; **luôn chuyển chuyên viên**. |
| 7 | `POLICY_ALLOWED` | Chính sách, hợp đồng, khuyến mãi cho phép | 8 | 6 | `policy_config` | **Hỗ trợ:** chính sách có hiệu lực tại thời điểm sự kiện (`effective_from/to`) và cho phép hành vi (`allow_multi_app`, `contract_type`). **Mâu thuẫn:** chính sách cấm hoặc chưa hiệu lực. |
| 8 | `EMERGENCY_SAFETY` | Khẩn cấp, sức khỏe, an toàn | 6 | 5 | `support_case`, `driver_gps_ping`, `trip_media` | Chỉ ghi nhận có hay không hồ sơ SOS, sự cố hoặc bằng chứng gần thời điểm đó. Không phủ nhận hành vi; **luôn chuyển chuyên viên**. |
| 9 | `MISIDENTIFICATION` | Nhầm lẫn, hiểu nhầm (nhầm xe, nhầm chuyến, dịch sai) | 6 | 4 | `trip_event`, `vehicle_registry`, `support_case`, `trip_media`, `communication_log` | **Hỗ trợ:** khiếu nại gắn sai `trip_id`; biển số, màu xe không khớp hồ sơ. **Mâu thuẫn:** dữ liệu chuyến khớp với khiếu nại. |
| 10 | `DRIVER_BUSY_OFF_DUTY` | Đang bận, nghỉ ngắn, hết ca | 6 | 3 | `driver_status_log`, `driver_gps_ping`, `trip_event`, `delivery_order` | **Hỗ trợ:** `status` và `status_source` khớp lời khai (hết ca, đang chờ khách hoặc đơn); GPS phù hợp. **Mâu thuẫn:** đang online, có offer hiển thị mà không phản hồi. |

Ngoài 10 mã trên, thêm `OTHER_UNKNOWN` cho lý do chưa phân loại được. Các nhóm nhỏ (GPS sai, mạng yếu, thao tác nhầm hoặc quên, xác thực khuôn mặt; tổng 15 lý do) để làm sau và tạm chuyển chuyên viên.


* Một lời giải trình có thể gồm nhiều mã; chạy rule từng mã và trả kết quả riêng cho từng mã.
* Bước phân loại lời giải trình thành mã do LLM thực hiện, với danh sách mã cố định kèm ví dụ cho từng mã. Bước kiểm tra bằng dữ liệu do rule thuần thực hiện.
* Rule không kết luận tài xế đúng hay sai. Mỗi kết quả trả về kèm `record_id`, `source_table`, `query_window` và `data_status` để chuyên viên truy ngược và quyết định.
* Thứ tự triển khai MVP đề xuất: `APP_SYSTEM_ERROR`, `CUSTOMER_REQUEST`, `DEVICE_ISSUE`, `ROAD_MAP_CONTEXT`. Các mã còn lại có thể trả `HUMAN_REVIEW` trong giai đoạn đầu.