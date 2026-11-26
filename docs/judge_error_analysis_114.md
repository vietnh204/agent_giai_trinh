# Phân tích các case judge sai trên tập `data/test` (114 case)

Ngày chạy: 2026-11-26. Engine `real` (NIM VLM, `n=3` vote, thinking tắt). Accuracy **0.728** (83/114 đúng, **31 sai**).
Lưu ý: judge dao động giữa các lần chạy (±vài case), nên số liệu từng case chỉ đúng cho lần chạy này.

**Kết luận chính:** không có case nào sai chủ yếu vì nhãn sai hẳn. Lỗi tập trung ở (1) pipeline không đưa dữ liệu có sẵn cho judge, và (2) bản thân judge. Một số nhãn gold gây tranh cãi và dữ liệu `evidence_refs` của gold có vấn đề.

## 1. Data có trong DB nhưng judge không thấy (lỗi pipeline)

| Case | Gold | Bằng chứng có trong DB | Vì sao judge không thấy |
|---|---|---|---|
| `DEMO_C107` | SUPPORTED | `trip_event` có `ROAD_CLOSURE_CONFIRMED`, `SYSTEM_VERIFIED` | Rule quét theo flag_reason không đọc `trip_event`; `case["events"] = []` |
| `TEST_C26111909571609` | CONTRADICTED | `vehicle_registry`: xe 51H-EXP.69 hết kiểm định 2026-12-12, case ngày 2027-01-01 (hết hạn 20 ngày, đúng như gold) | Scan SAFETY_VIOLATION không trả `vehicle_registry` cho case này |
| `TEST_C26111909570607` | CONTRADICTED | `map_context(12)`: lệnh thi công hết hạn 2026-12-07, chuyến ngày 2026-12-10 | Scan lọc theo cửa sổ thời gian nên dòng đã hết hạn bị loại; judge chỉ thấy "không có sự kiện" rồi abstain |

**Nguyên nhân gốc:** `_load_case_from_db` ([backend/judge/adapter.py](../backend/judge/adapter.py)) gán cứng `"events": []`, nên mục SYSTEM EVENTS trong prompt luôn rỗng khi chạy chế độ DB (eval dùng chế độ này). Các sự kiện vẫn nằm ở bảng `trip_event` (ví dụ `DEMO_EV107`, `DEMO_EV112_1/2`) nhưng chỉ xuất hiện nếu một rule quét đúng bảng đó và cửa sổ thời gian bao trùm.

## 2. Data hỗ trợ đúng nhãn gold, judge sai (lỗi model)

| Case | Gold → Pred | Dữ liệu |
|---|---|---|
| `TEST_C26111809440601` | CONTRADICTED → SUPPORTED/IE | `TRANSFER_IN` 26.000đ cùng `instrument_hash` sau chuyến, quãng đường 850 m |
| `TEST_C26111909570601` | CONTRADICTED → IE | `account_link` có `shared_device_ids`, `TRANSFER_IN` cùng `instrument_hash` |
| `TEST_C26111809440619` | CONTRADICTED → IE | `SHARED_DEVICE` (0.91), 3 `REFUND` về tài khoản liên kết, `package_scan_result=MISSING_ITEM` |
| `TEST_C26111909565614` | SUPPORTED → IE (3/3) | `app_event_log` có `AUTO_ACCEPT_FEATURE_ENABLED` / `PLATFORM_AUTO_ACCEPT` |
| `TEST_C26111909570604` | CONTRADICTED → IE (vote IE/IE/CON) | `device_info.location_permission=DENIED`; mẫu CONTRADICTED có `evidence_refs` bị 2 mẫu IE lấn át |
| `TEST_C26111909571616` | SUPPORTED → IE (vote IE/SUP/IE) | `vehicle_registry(11)` có `temporary_approval` 2027-01-07 → 2027-01-13, bao trùm ngày case |

## 3. Nhãn gold gây tranh cãi

Đa số là case gold = INSUFFICIENT_EVIDENCE mà judge gán CONTRADICTED.

- `TEST_C26111909571605`, `TEST_C26111909571608`, `TEST_C26111909572620`, `TEST_C26111909572614`: judge CONTRADICTED (3/3 ở ba case đầu); gold IE vì "chỉ có lời khai tài xế" hoặc "không có cờ thiết bị".
- `TEST_C26111909572620` điển hình: dữ liệu xác nhận có 3 cuộc gọi đúng như lời tài xế; chúng chỉ vi phạm quy định masked call. Judge nhầm "vi phạm" với "giải trình sai", trái invariant *nhãn đánh giá lời giải trình, không đánh giá vi phạm*.
- `DEMO_C112`: chat log cho thấy khách nhắn lịch sự, chưa thấy khách chửi trước, nên CONTRADICTED cũng có lý. Gold IE vẫn hợp lý vì nội dung cuộc gọi 52 giây chưa rõ.

## 4. Vấn đề dữ liệu gold chung

Nhiều `evidence_refs` trong `gold_labels.jsonl` không phân giải được. Ví dụ `map_context:TEST_T26111909565615`: bảng `map_context` chỉ có 20 dòng chung (cột `id`, `context_type`, `area_name`, ...), không có dòng riêng cho từng case. Ở nhóm case `TEST_C2611190956xxxx` và `TEST_C2611190957xxxx`, ref có dạng `bảng:case_id` là placeholder.

## 5. Chưa xác minh

Các case sau chưa đối chiếu đủ dữ liệu để kết luận lỗi nằm ở đâu:
`DEMO_C112` (phần pipeline), `TEST_C26111809440606`, `...440611`, `...440612`, `...440613`, `...440617`, `...440620`, `...565605`, `...565613`, `...565615`, `...565619`, `...570606`, `...570611`, `...571606`, `...571607`, `...571615`, `...572609`.

- `565613`, `570611`: chưa kiểm tra tọa độ GPS có nằm trong polygon trạm sạc không.
- `440611`: nhãn có thể tranh cãi (gold dựa vào `status_source=DRIVER`, trong khi có thể có `app_event_log` mất phiên).

## 6. Đề xuất (chưa thực hiện)

1. Sửa `_load_case_from_db` để nạp `trip_event` thật thay cho `[]`. Nhỏ nhất và có tác động rõ nhất, có thể cứu `DEMO_C107` và các case tương tự.
2. Chỉnh scan rule cho `vehicle_registry` và `map_context` để thấy cả dòng đã hết hạn, không chỉ dòng còn hiệu lực trong cửa sổ.
3. Rà lại nhãn nhóm 3 và các `evidence_refs` placeholder ở mục 4.
4. Cân nhắc lại cách vote khi mẫu thiểu số là CONTRADICTED có `evidence_refs` hợp lệ (`570604`, `570601`, `440613`): đo kỹ vì có thể tăng false positive, trái invariant AI chỉ soạn nháp.
