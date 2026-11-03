# App host mẫu — cần mentee triển khai
Folder này cung cấp hợp đồng bridge, chưa có app native chạy được.
Chọn Android/iOS/framework sau khi thống nhất với mentor/đội app.
Web gọi backend qua HTTPS; bridge dành cho khả năng host/native.
GET_CONTEXT, PICK_EVIDENCE, SUBMISSION_COMPLETED, CLOSE_SCREEN dùng envelope v1.0.
Host có thể upload file rồi trả evidence_id; không chuyển base64 lớn qua bridge.
Phiên/actor/quyền hồ sơ do backend kiểm tra; không tin driver_id do JavaScript tự khai.
Chỉ bật origin/khả năng được phép, kiểm tra schema/message size/timeout.
Không đưa credential dài hạn vào URL hoặc log.

Android: https://developer.android.com/develop/ui/views/layout/webapps/native-api-access-jsbridge
iOS: https://developer.apple.com/documentation/webkit/wkscriptmessagehandler
