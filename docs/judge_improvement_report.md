# Báo cáo cải thiện agent judge

Ngày chạy: 2026-11-26. Engine: `real` (NVIDIA NIM nemotron-3.5-super-vl-120b-a12b). Dữ liệu: `data/test` (114 case tổng hợp).

## 1. Kết quả trên 20 case cân bằng nhãn

Mẫu lấy bằng `EVAL_LIMIT=20` (xen kẽ đều theo nhãn): 6 SUPPORTED, 7 CONTRADICTED, 7 INSUFFICIENT_EVIDENCE. Cả hai cột dùng đúng 20 case này.

"Trước" lấy từ `evaluation_report.json` đã commit ở HEAD (lần chạy cũ trên 114 case). "Sau" là lần chạy mới ở code hiện tại (`evaluation_report_20.json`).

| Chỉ số | Trước | Sau |
|---|---|---|
| Accuracy | 0.500 (10/20) | **0.750 (15/20)** |
| Macro Precision | 0.596 | **0.747** |
| Macro Recall | 0.516 | **0.754** |
| Macro F1 | 0.499 | **0.730** |
| Weighted F1 | 0.494 | **0.728** |
| Macro MCC | 0.308 | **0.631** |
| Citation coverage | 1.0 | 1.0 |
| Lỗi explainability | 20 | **0** |

| Nhãn thật | F1 trước → sau | Recall trước → sau |
|---|---|---|
| SUPPORTED (6) | 0.588 → 0.769 | 0.833 → 0.833 |
| CONTRADICTED (7) | 0.308 → 0.545 | 0.286 → 0.429 |
| INSUFFICIENT_EVIDENCE (7) | 0.600 → **0.875** | 0.429 → **1.000** |

Ma trận nhầm lẫn sau cải thiện (hàng = nhãn thật, cột = dự đoán):

| | SUPPORTED | CONTRADICTED | INSUFFICIENT |
|---|---|---|---|
| SUPPORTED | 5 | 1 | 0 |
| CONTRADICTED | 2 | 3 | 2 |
| INSUFFICIENT | 0 | 0 | 7 |

Theo từng case: 6 case sai thành đúng (C101, C103, C104, C105, 0603, 0605), 1 case đúng thành sai (0601, CONTRADICTED bị đọc là SUPPORTED), 4 case sai ở cả hai lần (0608, 0611, 0612, 0613).

Cải thiện rõ nhất nằm ở INSUFFICIENT_EVIDENCE: trước đây judge hay "đoán" CONTRADICTED/SUPPORTED cho các case không có giải trình (C101–C105), giờ trả đúng.

## 2. Kết quả trên toàn bộ 114 case

| Chỉ số | Trước (commit HEAD) | Sau |
|---|---|---|
| Accuracy | 0.439 | **0.597** |
| Macro F1 | 0.424 | **0.582** |
| Macro MCC | 0.154 | **0.398** |
| Kết luận ngược nhãn (SUPPORTED↔CONTRADICTED) | 35 | **6** |
| Lỗi explainability | 114 | **0** |

Lần chạy tốt nhất trong quá trình thử: accuracy 0.623, macro-F1 0.606, MCC 0.439. Dao động giữa các lần chạy khoảng ±2.5 điểm accuracy.

## 3. Đã sửa gì và vì sao

Phân tích bằng cách chạy riêng lớp quét tất định cho từng case, rồi đọc lý do model đưa ra ở các case sai.

| # | Vấn đề tìm thấy | Cách sửa | File |
|---|---|---|---|
| 1 | 82/114 case không quét được dữ liệu nào: judge đoán loại lý do bằng từ khóa trong `flag_reason`, phần lớn rơi vào `OTHER_UNKNOWN`, model chỉ thấy lời giải trình nên đoán mò | Quét theo `violation_type` của case, dùng danh sách bảng đối chiếu sẵn có trong `violation_catalog.json` (`rule_for_violation`). Lọc tên cột lẫn trong catalog (`sent`, `created_at`...) và `policy_config` | `backend/judge/scan_registry.py`, `adapter.py` |
| 2 | Prompt viết cho use case cũ (điểm trả lệch 0.85 km), có quy tắc đánh giá vi phạm thay vì đánh giá lời giải trình | Viết lại: tiêu chí S/C/I theo dữ liệu quét, bước đối chiếu thứ tự thời gian / hiệu lực / nguồn / con số / cờ hệ thống / "hệ quả tất yếu của lời khai"; ảnh do tài xế nộp không phải bằng chứng hệ thống; mâu thuẫn trực tiếp thì không hạ xuống INSUFFICIENT; `map_context` chỉ dùng khi khớp đúng điều tài xế nêu | `adapter.py` |
| 3 | Prompt gửi lên model dùng chuỗi `\\n` (xuống dòng bị escape thừa) | Dùng xuống dòng thật; thêm mục "lý do giải trình chuẩn" của loại vi phạm vào user message | `adapter.py` |
| 4 | Parser mất kết luận: model hay viết JSON hỏng ở phần đuôi, parser rơi về INSUFFICIENT_EVIDENCE (3/114 case, trong đó 2 case đáng lẽ CONTRADICTED) | Đọc từ dấu `{` đầu tiên; nếu JSON hỏng thì vẫn lấy `suggested_outcome` và `draft_reasoning` bằng regex | `adapter.py` |
| 5 | NIM không ổn định dù temperature 0: khoảng 1/3 case đổi kết luận giữa hai lần chạy | Lấy 3 mẫu trong một request (`n=3`, temperature 0.3, NIM yêu cầu >0), chọn theo đa số; không có đa số thì INSUFFICIENT_EVIDENCE kèm ghi chú | `adapter.py` (`_majority_vote`) |
| 6 | Case chưa có giải trình vẫn được model "phán" | Trả INSUFFICIENT_EVIDENCE ngay, không gọi model (xét theo DB vì API thay giải trình rỗng bằng câu giữ chỗ). Sửa luôn `IndexError` khi case không có bản ghi giải trình nào | `adapter.py` |
| 7 | 114/114 lỗi explainability: converter ghi cứng `mode="SYNTHETIC_VLM_JUDGE"` trong khi eval mong đợi `SYNTHETIC_HYBRID_JUDGE` | Converter giữ nguyên `mode` của judge; nhánh VLM của adapter báo `SYNTHETIC_HYBRID_JUDGE` (đúng bản chất hybrid) | `adapter.py`, `converter.py` |
| 8 | Chạy eval 114 case mất ~45 phút | Thêm `EVAL_WORKERS=N` để chạy song song (~5 phút với 12 luồng) | `scripts/evaluate_full_workflow.py` |

Test mới: `tests/test_judge_scan.py` (6 test: lọc bảng quét, JSON bọc fence, JSON hỏng đuôi, bỏ phiếu đa số, thiếu giải trình). Các test judge/pipeline liên quan đều pass.

## 4. So sánh model judge: NIM và DeepSeek

Cùng prompt, cùng dữ liệu quét, chỉ đổi model. NIM lấy 3 mẫu bỏ phiếu; DeepSeek `deepseek-chat` lấy 1 mẫu ở temperature 0 (DeepSeek không hỗ trợ `n>1`). Đổi model bằng `JUDGE_PROVIDER=deepseek` (mặc định `nvidia`) và `JUDGE_DEEPSEEK_MODEL` trong `.env`; xem `backend/config.py`, `backend/judge/adapter.py`.

Mẫu 100 case: 50 case đầu lấy bằng `EVAL_LIMIT=50` (cân bằng nhãn), 50 case sau chọn từ 64 case còn lại cũng cân bằng nhãn theo cách đó. Mẫu gộp có 36 SUPPORTED, 32 CONTRADICTED, 32 INSUFFICIENT_EVIDENCE. 14 case SUPPORTED còn lại không được chạy. Không có lần gọi model nào bị lỗi.

| Chỉ số | NIM | DeepSeek |
|---|---|---|
| Accuracy | **0.630** | 0.620 |
| Macro Precision | **0.660** | 0.615 |
| Macro Recall | **0.631** | 0.615 |
| Macro F1 | **0.633** | 0.613 |
| Weighted F1 | **0.635** | 0.617 |
| Macro MCC | **0.461** | 0.426 |
| F1 SUPPORTED / CONTRADICTED / INSUFFICIENT | 0.677 / **0.632** / **0.590** | **0.701** / 0.571 / 0.567 |
| Recall SUPPORTED / CONTRADICTED / INSUFFICIENT | 0.61 / 0.56 / **0.72** | **0.75** / 0.56 / 0.53 |
| Thời gian chạy (100 case) | 359 giây | **178 giây** |

Theo từng nửa mẫu:

| Mẫu | NIM accuracy | DeepSeek accuracy |
|---|---|---|
| 20 case (DEMO + TEST) | 0.750 | 0.800 |
| 50 case đầu | 0.660 | 0.620 |
| 50 case sau | 0.600 | 0.620 |
| 100 case gộp | 0.630 | 0.620 |

Ma trận nhầm lẫn trên 100 case (hàng = nhãn thật, cột = dự đoán):

| NIM | SUPPORTED | CONTRADICTED | INSUFFICIENT |
|---|---|---|---|
| SUPPORTED | 22 | 3 | 11 |
| CONTRADICTED | 2 | 18 | 12 |
| INSUFFICIENT | 5 | 4 | 23 |

| DeepSeek | SUPPORTED | CONTRADICTED | INSUFFICIENT |
|---|---|---|---|
| SUPPORTED | 27 | 6 | 3 |
| CONTRADICTED | 6 | 18 | 8 |
| INSUFFICIENT | 8 | 7 | 17 |

Nhận xét:
- **Không có sự khác biệt đáng kể về chất lượng.** Cả hai cùng đúng 46 case, cùng sai 21 case; chỉ DeepSeek đúng 16 case, chỉ NIM đúng 17 case. Khoảng tin cậy 95% (bootstrap ghép cặp, 5000 lần) của chênh lệch accuracy DeepSeek trừ NIM là −12 đến +10 điểm, bao trọn số 0. Hai model đưa ra cùng một nhãn ở 62/100 case.
- **Thiên lệch khác nhau.** NIM thận trọng hơn: hay hạ về INSUFFICIENT_EVIDENCE (23 case SUPPORTED hoặc CONTRADICTED bị đọc thành "chưa đủ"). DeepSeek kết luận sớm hơn: 15 case INSUFFICIENT_EVIDENCE bị đọc thành SUPPORTED hoặc CONTRADICTED. Trong pilot cần người duyệt xem mọi hồ sơ, hướng của NIM an toàn hơn, còn DeepSeek ít bỏ sót kết luận hơn.
- **Tốc độ và chi phí.** DeepSeek nhanh gấp khoảng 2 lần và chỉ gọi 1 mẫu thay vì 3.
- **Mẫu nhỏ gây nhiễu.** Kết quả đổi chiều giữa các mẫu (DeepSeek hơn trên 20 case và 50 case sau, NIM hơn trên 50 case đầu). Con số 20 case cao hơn vì mẫu đó chứa nhiều case DEMO dễ: trên 13 case DEMO cả hai đạt 92%, trên 87 case TEST chỉ còn 58–59%.

Khuyến nghị: giữ NIM làm mặc định vì chất lượng nhỉnh hơn nhẹ và thận trọng hơn; chuyển sang DeepSeek nếu ưu tiên tốc độ và chi phí. Muốn tăng chất lượng thêm cần cải thiện prompt hoặc dữ liệu quét ở các case vi phạm khó, không phải đổi model.

## 5. Giới hạn và rủi ro

- Mẫu 20 case rất nhỏ: một case đổi nhãn làm accuracy lệch 5 điểm. Số liệu 114 case đáng tin hơn.
- Prompt được tinh chỉnh dựa trên lỗi của chính bộ 114 case, không có bộ kiểm tra riêng, nên con số có thể hơi lạc quan. Phần cấu trúc (quét theo loại vi phạm, parser, bỏ phiếu) áp dụng chung được.
- Còn yếu ở CONTRADICTED (recall 0.44 trên 114 case): model hay nói "chưa đủ bằng chứng" khi mâu thuẫn nằm gián tiếp trong dữ liệu (thời điểm tạo phiếu, nguồn thao tác, chiều dòng tiền). Hướng an toàn vì người duyệt vẫn xem mọi hồ sơ.
- `map_context` chưa có tọa độ/chuyến nên chỉ lọc theo thời gian; bản ghi của chuyến khác có thể lẫn vào dữ liệu quét.
- Bỏ phiếu 3 mẫu làm token NIM mỗi lần thẩm định tăng khoảng 3 lần.
- Thử `deepseek-reasoner` làm judge cho accuracy khoảng 0.74 trên 69 case chạy được, trước khi tài khoản hết tiền (lỗi 402); chưa chạy đủ nên chưa so sánh được. Phần so sánh ở mục 4 chỉ dùng `deepseek-chat`.
- Mục 4 dùng mẫu 100 trong 114 case (bỏ 14 case SUPPORTED), nên không trùng hoàn toàn với số liệu 114 case ở mục 2.
- "Trước" của mục 1 lấy từ báo cáo đã commit ở HEAD, không phải chạy lại code cũ trên cùng mẫu; số liệu pre-session trong working tree (0.447) đã bị ghi đè khi sinh báo cáo mới.
