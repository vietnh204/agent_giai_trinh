# Mentee AI Giải trình — Starter Kit
## Phạm vi
Một hồ sơ bị gắn cờ nghi vấn → tài xế giải trình → kiểm chứng dữ liệu chuyến/GPS và chính sách → dự thảo có nguồn → chuyên viên duyệt.
Mapping: I.3.1.1, I.3.1.2, liên quan I.1.7.4. Bài thuộc nhóm Trust, An toàn & Phòng chống gian lận.
Mã pilot là DEMO_TRIP_ROUTE_REVIEW; **chưa xác nhận đây là định nghĩa của vie_f1**.

## Đã có trong folder
- Hướng dẫn Word 14 trang và checklist thực hiện.
- 15 hồ sơ giả lập, dữ liệu chuyến/GPS/sự kiện/giải trình, ảnh minh họa có chữ DEMO, nhãn thẩm định và manifest split.
- Policy DEMO có phiên bản và policy khác phạm vi để kiểm tra lọc; bộ câu hỏi RAG.
- JSON Schema, OpenAPI đề xuất và hợp đồng bridge.
- Baseline Python dùng thư viện chuẩn, script kiểm tra dữ liệu, script đánh giá, test tích hợp và trang xem fixture.

## Chưa phải sản phẩm hoàn thiện
Baseline dùng **luật giả lập** và retrieval từ khóa; không gọi LLM, không OCR ảnh thật, không phải agent production.
Trang web chỉ xem fixture và kết quả đã sinh; chưa gửi giải trình/API backend.
Thư mục mobile-host có contract/checklist; chưa có app native/WebView chạy được.
Mentee cần xây backend, OCR adapter, retrieval/agent thật, web submit/reviewer và app host mẫu theo kế hoạch.

## Chạy
Từ thư mục chứa README, dùng Python 3.10+:
```
python scripts/verify_package.py
python scripts/run_demo.py --case DEMO_C001
python scripts/run_demo.py --case DEMO_C002
python scripts/run_demo.py --case DEMO_C003
python scripts/evaluate_baseline.py
python -m unittest discover -s tests -v
python -m http.server 8000 --bind 127.0.0.1
```
Mở http://127.0.0.1:8000/web/ để xem giao diện fixture. Ctrl+C dừng server.
Không có dependency ngoài thư viện chuẩn cho các lệnh trên.
Nếu máy dùng Python Launcher, thay python bằng py -3.

## Dữ liệu và nhãn
Xem data/synthetic/README.md. Mẫu 001 chưa đủ bằng chứng; 002 có sự kiện xác nhận giả lập; 003 có sự kiện phủ nhận giả lập.
SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE là nhãn thẩm định **giải trình**, chưa phải quyết định cuối cùng về vi phạm.
Development/validation/test trong gói chỉ phục vụ kiểm thử kỹ thuật. Các ca là biến thể tổng hợp, không độc lập về ngữ nghĩa và không chứng minh chất lượng AI thực tế.
Mục tiêu ≥100 hồ sơ test thực tế có nhãn trong hướng dẫn là dữ liệu cần mentor chuẩn bị sau; chưa được coi là đã đáp ứng bởi gói này.

## Thư mục
```
docs/                 Hướng dẫn Word, use case, rubric, checklist, API
data/synthetic/       Dữ liệu giả lập tách theo đối tượng
schemas/              Hợp đồng JSON Schema
backend/              Baseline/mock và adapter cần thay thế
scripts/              Kiểm tra gói, chạy demo, đánh giá
tests/                Kiểm tra liên kết, thiếu dữ liệu và lọc chính sách
web/                  Trang xem fixture + kết quả baseline
mobile-host/          Bridge contract và checklist tích hợp
PACKAGE_MANIFEST.json Danh sách tệp và hash khi đóng gói
```

## Dữ liệu thực tế và credential
Dữ liệu thật đã ẩn danh và được cấp quyền nằm ngoài Git. GPS vẫn có thể tái nhận diện; chỉ dùng phần cần thiết theo môi trường được phép.
Credential ở .env Git-ignored hoặc secret manager; không đọc/in/copy vào log, prompt hay fixture. Không cần credential thật cho starter này.
Trước khi chạy adapter có credential thật phải kiểm tra logging/error handling; không log Authorization, environment, connection string hay URL có token.
Chỉ dùng thư viện chuẩn trong baseline để tránh cài đặt không cần thiết. Khi chọn stack thật, nhóm tạo file khóa dependency và README lệnh chạy đã kiểm tra.
