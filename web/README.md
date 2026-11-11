# GSM Driver App — Cổng Hỗ Trợ & Giải Trình Tài Xế Xanh SM

Ứng dụng web dành cho tài xế **GSM (Xanh SM Taxi & Xanh Car)** phục vụ việc theo dõi trạng thái vi phạm, tra cứu quy chế và nộp hồ sơ giải trình minh bạch. Giao diện được thiết kế theo đúng **Driver Appeals Design System** từ Stitch, hỗ trợ responsive hoàn hảo trên máy tính và thiết bị di động.

---

## 🌟 Tính Năng Chính

### 1. Thanh điều hướng bên trái (Sidebar Navigation)
Bao gồm 4 mục chính theo đúng yêu cầu:
- **📊 Tổng quan**: Dashboard thông tin đối tác, hạng Kim Cương GSM, cảnh báo sự cố cần giải trình, 4 thẻ chỉ số KPI hiệu suất (kèm bộ lọc Hôm nay, 7 ngày, Tháng này, Tất cả), biểu đồ xu hướng hiệu suất tương tác (SVG line & area chart), thông tin phương tiện EV VinFast VF5 Plus và tình trạng pháp lý, quyền lợi đối tác.
- **⚖️ Danh sách vi phạm**: Danh sách sự cố telematics, bộ lọc trạng thái, cảnh báo thời hạn giải trình (37 giờ 45 phút), gợi ý chứng cứ cần nộp (vé xe hầm, camera hành trình) và nút mở form giải trình.
- **📜 Lịch sử giải trình**: Theo dõi tiến trình các hồ sơ đã giải trình với quy trình 4 bước (Gửi hồ sơ → AI đối soát → Chuyên viên duyệt → Bảo toàn thưởng), tỷ lệ chấp thuận 100% (14/14 hồ sơ).
- **🤖 Trợ lý AI Manucian**: Trợ lý AI chuyên biệt cho quy chế GSM (icon `logo_chat.png` có background gradient thương hiệu), giao diện chat tương tác phong cách ChatGPT, gợi ý câu hỏi nhanh, tự động soạn thảo mẫu giải trình chuẩn pháp lý, kết nối API backend `/chatbot/query`.

### 2. Thiết kế Responsive Mobile
- **Header**: Nút Hamburger mở menu trượt (Drawer) trên di động.
- **Bottom Navigation Bar**: Thanh điều hướng dưới đáy màn hình trên mobile với 4 nút chuyển nhanh: Tổng quan, Vi phạm (có badge cảnh báo), Lịch sử, AI Manucian.
- **Kích thước chạm chuẩn Touch-First**: Các nút bấm có chiều cao ≥ 44px - 48px, bố cục co giãn linh hoạt, không bị vỡ giao diện trên mọi độ phân giải.

### 3. Icon Chatbot `logo_chat.png` có Background
- **Nút nổi Chatbot (FAB)**: Đặt ở góc phải bên dưới, icon `logo_chat.png` nằm trong background hình tròn viền mềm gradient teal (`#00696e` đến `#59c1c7`) với chấm xanh trực tuyến và hiệu ứng shadow glow.
- **Mục Trợ lý AI Manucian trên Sidebar & Bottom Bar**: Icon `logo_chat.png` với khung viền background đồng bộ.
- **Avatar Chat Header & Tin Nhắn AI**: Hiển thị nổi bật xuyên suốt luồng hội thoại.

### 4. Quy trình Giải Trình & Modal
- **Form nộp giải trình**: Chọn lý do vi phạm (Mất sóng tầng hầm Mục 4.2, GPS drift,...), nút AI tự động điền mẫu, khu vực kéo thả đính kèm vé xe/dashcam với trạng thái AI khớp giờ.
- **Popup xác nhận thành công**: Thông báo tiếp nhận hồ sơ, cam kết phản hồi 24h và tự động cập nhật trạng thái trên màn hình chính.

---

## 🚀 Hướng Dẫn Khởi Chạy

### Cách 1: Chạy máy chủ nội bộ
Từ thư mục gốc dự án:
```powershell
python -m http.server 8000 --directory web
```
Sau đó truy cập trình duyệt tại địa chỉ:
```
http://localhost:8000/
```

### Cách 2: Mở trực tiếp file HTML
Bạn có thể mở trực tiếp file `web/index.html` bằng bất kỳ trình duyệt nào (Chrome, Edge, Firefox, Safari).

### Dữ liệu mẫu cũ (Fixture)
Trang xem fixture cũ được lưu trữ dự phòng tại `web/index_fixture.html`.
