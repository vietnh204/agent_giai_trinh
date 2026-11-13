# Số liệu chuyên môn của Chatbot RAG

Tài liệu liệt kê các số liệu (ngưỡng, số lượng, trọng số, tham số LLM) đang nằm trong luồng chatbot (`backend/chatbot_rag/`, `backend/db/vector_store.py`, `backend/config.py`), kèm ý nghĩa đơn giản và vị trí trong code. Giá trị mặc định lấy từ `backend/config.py`; khi biến môi trường cùng tên được đặt trong `.env` thì giá trị đó ghi đè.

Luồng xử lý một câu hỏi để dễ đọc các số liệu bên dưới:

1. Guardrail kiểm tra câu hỏi có thuộc nghiệp vụ không.
2. `QueryDecomposer` tách câu hỏi ghép thành tối đa 2 câu hỏi con.
3. `ChatbotRetriever` lấy ứng viên bằng tìm kiếm lai (theo nghĩa + theo từ khóa).
4. `ChatbotReranker` chấm điểm lại từng ứng viên và lọc theo ngưỡng.
5. `deduplicate_chunks` gộp các điều khoản trùng nội dung.
6. `ChatbotGenerator` sinh câu trả lời có trích dẫn điều khoản.

---

## 1. Ngưỡng chấm điểm và lọc kết quả

| Tham số | Giá trị | Vị trí | Diễn giải đơn giản |
|---|---|---|---|
| `chatbot_reranker_threshold` | **0.45** | `config.py:158` | Điểm tối thiểu để một điều khoản được coi là liên quan. Dưới 0.45 thì bỏ. Nếu không còn điều khoản nào, chatbot trả lời "không có căn cứ" và không bịa nội dung. Tương đương logit ≈ -3.36 (xem mục 4). |
| `chatbot_score_cutoff` | **0.85** | `config.py:155`, `pipeline.py:237-240`, `pipeline.py:336-337` | Ngưỡng cắt "điều khoản lạc đề". Nếu điều khoản điểm cao nhất đạt ≥ 0.85 thì bỏ mọi điều khoản dưới 0.85. Nếu điểm cao nhất dưới 0.85 thì không cắt ở bước này (chỉ áp ngưỡng 0.45). Giá trị do người phát triển chọn tay, không tính từ dữ liệu (thêm vào code ở commit `3b58d08`). Tương đương logit ≈ -2.80. Có thể ghi đè bằng biến môi trường `CHATBOT_SCORE_CUTOFF`. |
| Ngưỡng cắt tương đối theo từng câu hỏi con | `max(0.45, điểm_cao_nhất - 0.15)` | `pipeline.py:339` | Khi câu ghép được tách thành 2 câu con, mỗi câu con chỉ giữ điều khoản có điểm không thấp hơn điểm cao nhất của câu đó quá 0.15 (và không dưới 0.45). **Số 0.15 viết cứng trong code**, không nằm trong `config.py`. |
| `chatbot_dedup_similarity_threshold` | **0.85** | `config.py:154`, `deduplicator.py:99`, `pipeline.py:251` | Hai điều khoản giống nhau gần như nguyên văn (độ giống ≥ 0.85) được gộp thành một. Giữ một bản (ưu tiên số thứ tự chính sách, sau đó đến điểm), các mã điều khoản còn lại được ghi vào phần trích dẫn. Độ giống đo bằng Jaccard trên các cụm 3 ký tự liên tiếp (`deduplicator.py:48`). |
| Ngưỡng guardrail ngữ nghĩa | **0.65** | `guardrail.py:126` | Câu hỏi giống các câu mẫu nghiệp vụ tới mức nào (cosine). Dưới 0.65 thì chuyển sang kiểm tra theo từ khóa. Dùng để chặn câu hỏi ngoài phạm vi, ví dụ hỏi về thời tiết. |
| `chatbot_subquery_duplicate_threshold` | **0.82** | `config.py:146-149`, `embedding.py:327` | Hai câu hỏi con giống nhau từ 0.82 trở lên thì chỉ giữ một. |
| `chatbot_subquery_spam_threshold` | **0.15** | `config.py:150-153`, `embedding.py:332`, `embedding.py:359` | Câu hỏi con có độ liên quan với ngữ cảnh nghiệp vụ dưới 0.15 bị coi là vô nghĩa hoặc lạc đề và bị bỏ. |

## 2. Số lượng ứng viên, kết quả và lịch sử

| Tham số | Giá trị | Vị trí | Diễn giải đơn giản |
|---|---|---|---|
| `chatbot_retriever_candidates` | **25** | `config.py:156`, `pipeline.py:209` | Số điều khoản ứng viên lấy ra ban đầu, trước khi chấm lại. Chia đều cho số câu hỏi con: 1 câu thì lấy 25, 2 câu thì mỗi câu lấy `max(15, 25 // 2)` = 15. |
| `chatbot_reranker_top_k` | **4** | `config.py:157`, `pipeline.py:234` | Sau khi chấm lại, giữ tối đa 4 điều khoản cho câu hỏi đơn. |
| Top-k mỗi câu hỏi con | `max(3, chatbot_reranker_top_k)` = **4** | `pipeline.py:323` | Với câu hỏi ghép, mỗi câu con giữ tối đa 4 điều khoản. |
| Tổng số điều khoản sau khi ghép | `max(chatbot_reranker_top_k + 2, số_câu_con × 3)` = **6** với 2 câu con | `pipeline.py:355` | Với câu hỏi ghép, tổng số điều khoản đưa vào ngữ cảnh tối đa là 6. |
| `chatbot_max_history_turns` | **6** | `config.py:159`, `pipeline.py:120`, `generator.py:317` | Giữ 6 lượt hỏi-đáp gần nhất làm ngữ cảnh, tức 12 tin nhắn (mỗi lượt có 2 tin: người hỏi và chatbot). Nhờ đó chatbot hiểu các câu hỏi nối tiếp như "còn trường hợp kia thì sao?". |
| `max_sub_queries` | **2** | `config.py:145`, `decomposer.py:285` | Một câu hỏi ghép được tách tối đa thành 2 câu hỏi con. |
| Số gợi ý hành động trả về | **4** | `generator.py:127`, `generator.py:536` | Đính kèm tối đa 4 gợi ý hành động (`suggested_actions`) vào câu trả lời. |
| Số câu hỏi thường gặp được gợi ý | **4** (`pipeline.py:161`, `generator.py:284`), **5** (`generator.py:154`) | Lấy từ `CaseFAQEngine` | Số câu hỏi thường gặp hiện ra làm gợi ý. `generator.py:284` là nhánh không tìm được điều khoản nào vượt ngưỡng. |

## 3. Trọng số tìm kiếm lai

Tìm kiếm lai chấm mỗi điều khoản theo hai cách rồi cộng lại: theo **nghĩa** (vector) và theo **từ khóa** (trùng từ).

| Tham số | Giá trị | Vị trí | Diễn giải đơn giản |
|---|---|---|---|
| `dense_weight` | **0.6** | `retriever.py:59`, `db/vector_store.py:152,193` | Phần điểm theo nghĩa chiếm 60%. Công thức: `điểm = 0.6 × điểm_nghĩa + 0.4 × điểm_từ_khóa`. **Viết cứng trong code**, không đưa vào `config.py`. |
| Điểm theo nghĩa | `(cosine + 1) / 2` | `db/vector_store.py:188` | Đổi độ giống cosine từ khoảng [-1, 1] về [0, 1] để cộng với điểm từ khóa. |
| Điểm theo từ khóa | (số từ khóa chung) / (số từ khóa của câu hỏi) | `db/vector_store.py:181` | Câu hỏi có bao nhiêu từ khóa thì điều khoản chứa được bao nhiêu phần trăm. Dùng cho cả nhánh lai và nhánh dự phòng khi không có vector. |

## 4. Quy đổi điểm của model rerank

Model rerank (`nvidia/nemotron-3.5-rerank-8b`) trả về một con số thô gọi là logit, có thể âm hoặc dương. `_normalize_rerank_logit` (`reranker.py:31-42`) đổi nó sang thang 0 đến 1 bằng hàm sigmoid:

```
điểm = 1 / (1 + exp(-3.5 × (logit + 3.30)))
```

Cách hiểu: logit -3.30 ứng với điểm 0.50, là điểm giữa. Logit càng cao thì điểm càng gần 1, càng thấp thì càng gần 0. Hệ số 3.5 quyết định điểm tăng nhanh hay chậm quanh điểm giữa. Cả hai số 3.30 và 3.5 đều do người phát triển chọn tay theo quan sát tiếng Việt, ghi trong chú thích code, chưa được kiểm chứng bằng bộ dữ liệu.

Bảng đối chiếu các ngưỡng đang dùng (tính lại từ công thức):

| Điểm | Logit tương ứng | Ý nghĩa |
|---|---|---|
| 0.20 | ≈ -3.70 | Hoàn toàn không liên quan (theo chú thích code) |
| 0.38 | ≈ -3.44 | Nhiễu yếu (theo chú thích code) |
| 0.40 | ≈ -3.42 | `rag_no_answer_threshold`, không được dùng (xem mục 6) |
| **0.45** | **≈ -3.36** | **Ngưỡng liên quan của chatbot** |
| 0.50 | -3.30 | Điểm giữa của công thức; ngưỡng assessment (`assessment_reranker_threshold`) |
| 0.58 | ≈ -3.21 | Chính sách liên quan rõ ràng (theo chú thích code) |
| **0.85** | **≈ -2.80** | **Ngưỡng cắt điều khoản lạc đề** |

## 5. Dự phòng khi không gọi được model rerank

Khi không gọi được NIM rerank (lỗi mạng, thiếu key, `reranker.py:127-160`), chatbot chấm điểm bằng cách đếm từ khóa trùng (`_fallback_score`, `reranker.py:162-193`):

| Tình huống | Điểm | Qua ngưỡng 0.45? |
|---|---|---|
| Có từ 2 từ khóa chung trở lên | 0.52 + 0.43 × tỷ lệ (tối đa 0.95) | Luôn qua |
| Có đúng 1 từ khóa chung và tỷ lệ ≥ 0.40 | 0.48 | Qua |
| Các trường hợp còn lại | 0.10 + 0.20 × tỷ lệ | Không qua |

Ghi chú: nhánh này được thiết kế để một từ khóa đơn lẻ không đủ để một điều khoản được coi là liên quan. Thời gian chờ khi gọi NIM rerank là 15 giây (`reranker.py:143`).

## 6. Số liệu có trong cấu hình nhưng không được dùng

Các mục sau có trong `config.py` (một số có cả trong `.env.example`) nhưng tìm trong toàn bộ code không thấy nơi nào đọc giá trị này. Chúng chỉ gây hiểu nhầm, không làm thay đổi hành vi:

| Tham số | Giá trị | Vị trí | Ghi chú |
|---|---|---|---|
| `rag_no_answer_threshold` (`RAG_NO_ANSWER_THRESHOLD`) | 0.40 | `config.py:166`, `.env.example:119` | Chú thích trong `.env.example` ghi "dưới ngưỡng này → trả []", nhưng code không đọc. Ngưỡng thực tế để trả lời dự phòng là `chatbot_reranker_threshold` = 0.45. Nên xóa hoặc đổi tên để tránh hiểu nhầm. |
| `rag_chunk_size` (300), `rag_chunk_overlap` (50) | 300 / 50 | `config.py:164-165`, `.env.example:117-118` | Không đọc ở đâu trong code. Kích thước đoạn thực tế do quá trình tạo dữ liệu quyết định. |
| `assessment_retriever_candidates` (25), `assessment_reranker_threshold` (0.50), `assessment_reranker_top_k` (5) | 25 / 0.50 / 5 | `config.py:167-169` | Không đọc ở đâu trong code. Các tham số của luồng assessment hiện không được nối vào. |

Ghi chú: `rag_top_k` (5) chỉ được dùng ở `backend/rag/retrieval.py:48`, thuộc luồng assessment, không thuộc chatbot.

## 7. Tham số của LLM

| Tham số | Giá trị | Vị trí | Diễn giải đơn giản |
|---|---|---|---|
| `chatbot_temperature` | **0.3** | `config.py:160`, `generator.py:398,489` | Mức "sáng tạo" khi viết câu trả lời. Đặt thấp để câu trả lời bám sát điều khoản, ít tự bịa. |
| `max_tokens` của generator | **1024** | `generator.py:399,490` | Độ dài tối đa của câu trả lời (tính theo token, khoảng 1 token ≈ vài ký tự). |
| Timeout của generator | **45 giây** | `generator.py:401,492` | Chờ tối đa 45 giây cho một lần sinh câu trả lời. Quá thời gian thì báo lỗi. |
| Decomposer: temperature / max_tokens / timeout | **0.0 / 256 / 10 giây** | `decomposer.py:254-256` | Việc tách câu hỏi cần kết quả ổn định, nên temperature bằng 0 (cùng đầu vào thì cùng đầu ra). Câu trả lời ngắn, chờ tối đa 10 giây. |
| `nim_temperature` / `nim_max_tokens` | 0.2 / 2048 | `config.py:94,96` | Tham số chung khi gọi NVIDIA NIM. |
| Mã HTTP kích hoạt chuyển provider | 429, 408, 500, 502, 503, 504, 400, 401, 403, 404 | `config.py:108-111` | Gặp một trong các mã lỗi này thì chuyển ngay sang nhà cung cấp còn lại (DeepSeek ↔ NVIDIA NIM). |

## 8. Các điểm cần chú ý

1. **Ngưỡng 0.45 quyết định chatbot có trả lời hay không.** Đây là số quan trọng nhất. Tăng lên thì chatbot từ chối nhiều câu hỏi hơn; giảm xuống thì tăng nguy cơ trích dẫn điều khoản không liên quan.
2. **Hai số 0.15 (ngưỡng tương đối) và 0.6 (trọng số theo nghĩa) đang viết cứng trong code.** Nếu muốn chỉnh khi thử nghiệm thì nên đưa chúng vào `config.py` như các tham số khác.
3. **Các tham số ở mục 6 gây hiểu nhầm.** Đặc biệt `RAG_NO_ANSWER_THRESHOLD` trong `.env.example` không có tác dụng.
4. **Mục 4 là hiệu chỉnh tay.** Mọi thay đổi model rerank hoặc phân phối logit đều cần đánh giá lại ngưỡng 0.45 và 0.85.
5. **Chưa có căn cứ đo đạc cho 0.85.** Repo không có phép tính hay thí nghiệm nào chứng minh giá trị này. Nên chạy thử các ngưỡng (ví dụ 0.65, 0.75, 0.85) trên bộ câu hỏi có đáp án trước khi giữ nguyên. Các file `data/ragas_cutoff065.json` và `data/ragas_cutoff075.json` có thể là kết quả thử nghiệm như vậy, nhưng chưa được kiểm chứng.
