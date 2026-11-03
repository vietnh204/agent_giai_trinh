# Bắt đầu tại đây
Bài: **Trợ lý AI kiểm chứng và thẩm định giải trình tài xế**.
Mentor: Trần Ngọc Duyệt. Ngày đóng gói: 02/11/2026.

1. Đọc README.md và docs/Huong_dan_mentee_AI_tham_dinh_giai_trinh_tai_xe.docx.
2. Chạy tại thư mục gốc: `python scripts/verify_package.py`.
3. Chạy ca chưa đủ bằng chứng: `python scripts/run_demo.py --case DEMO_C001`.
4. Xem một ca phù hợp và một ca mâu thuẫn: DEMO_C002 và DEMO_C003.
5. Chạy `python scripts/evaluate_baseline.py`, sau đó `python -m unittest discover -s tests -v`.
6. Muốn xem giao diện fixture: `python -m http.server 8000 --bind 127.0.0.1`, mở http://127.0.0.1:8000/web/.
7. Làm checklist ngày 1–2 trong docs/DAY_1_2.md; ghi câu hỏi nghiệp vụ vào docs/MENTOR_CHECKLIST.md.

**Không cần API key, Internet hay .env để chạy baseline.** Chạy bằng Python 3.10+; chưa kiểm tra máy khác ngoài môi trường đóng gói.
Tất cả dữ liệu, tên chính sách, nhãn, ảnh và kết quả trong gói đều **giả lập**. Đây là bộ khởi động, chưa phải ứng dụng AI/app đã tích hợp.
