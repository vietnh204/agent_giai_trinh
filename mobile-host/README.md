# App Host WebView (React Native / Expo)

Thư mục này chứa phiên bản app di động dùng WebView (`mobile-host/expo-app`) và hợp đồng bridge (`bridge_contract.json`) cho **GSM Driver App**.

## Cấu trúc

- `expo-app/` — Ứng dụng React Native / Expo WebView chạy trực tiếp trên điện thoại qua **Expo Go** (Android & iOS) hoặc emulator.
- `bridge_contract.json` — Hợp đồng bridge v1.0 (`GET_CONTEXT`, `PICK_EVIDENCE`, `SUBMISSION_COMPLETED`, `CLOSE_SCREEN`).

## Tính năng WebView & Bridge đã cài đặt

- **Origin allowlist & schema check**: chỉ nhận message từ đúng `origin` của web app đang cấu hình, giới hạn kích thước message, xử lý mỗi `request_id` tối đa 1 lần (`src/bridge.ts`).
- **Tự động nhận diện IP LAN**: khi mở bằng Expo Go trên điện thoại cùng Wi-Fi, app tự lấy IP LAN từ Expo host (`http://<LAN_IP>:3000`) hoặc cho phép đổi URL nhanh trong biểu tượng bánh răng.
- **Native Evidence Picker (`PICK_EVIDENCE`)**:
  - **Chụp ảnh**: mở camera native (`expo-image-picker`), kiểm tra quyền và giới hạn 10 MB.
  - **Chọn ảnh / PDF**: mở lựa chọn giữa thư viện ảnh (`expo-image-picker`) hoặc tệp PDF/tài liệu (`expo-document-picker`).
- **Context & Lifecycle**:
  - `GET_CONTEXT`: cấp `bridge_version`, `platform`, `capabilities` và `case_id` tuỳ chọn.
  - `SUBMISSION_COMPLETED`: hiển thị thông báo native khi tài xế gửi giải trình thành công.
  - `CLOSE_SCREEN` & nút Back Android: quay lại lịch sử WebView hoặc xử lý đóng màn hình.
  - Tự động mở trình gọi điện với link `tel:19006868` và duy trì cookie phiên đăng nhập (`sharedCookiesEnabled`, `thirdPartyCookiesEnabled`).

## Cách chạy thử trên điện thoại (Expo Go)

1. **Chạy Backend** (từ thư mục gốc repo):
   ```powershell
   .\.venv\Scripts\python.exe -m backend.api
   ```
2. **Chạy Frontend Next.js cho phép truy cập qua Wi-Fi LAN**:
   ```powershell
   cd web\driver-app
   npm run dev:lan
   ```
3. **Chạy Expo WebView App**:
   ```powershell
   cd mobile-host\expo-app
   npm start
   ```
   Mở ứng dụng **Expo Go** trên Android/iOS (cùng Wi-Fi với máy tính) và quét mã QR.
   - Nếu máy tính bật Windows Firewall, hãy cho phép Node.js / cổng `3000` trên mạng Private.
   - Hoặc bấm nút **Cấu hình (bánh răng)** trong app để nhập URL tunnel / IP khác (ví dụ `http://10.0.2.2:3000` cho Android Emulator).
