"""Sửa các lỗi nhất quán trong dữ liệu quét của case test (xem scripts/audit_scan_data.py). Chạy lại là no-op.

1. Ping GPS của chuyến gốc nằm sai ngày (chưa dời theo case) -> xóa: chúng nằm ngoài cửa sổ quét và trùng với bản đã dời.
2. Case có ping GPS riêng của kịch bản -> xóa ping chuyến gốc còn sót trong ngày (chúng mâu thuẫn với câu chuyện của kịch bản,
   vd ping giữa khoảng "mất GPS 21 phút").
3. OFFLINE do hệ thống mà app FOREGROUND + màn hình bật (máy sập nguồn thì không thể) -> BACKGROUND, screen_on=0.
4. Dòng nền GAP_ không được nêu khẳng định "chưa có trao đổi/khiếu nại" (làm judge hiểu là bằng chứng bác bỏ).
5. Đơn giao nền GAP_ORD_ chỉ nên là "lấy hàng" (không nói gì về OTP/ảnh/người nhận) -> PICKED_UP; dòng ON_TRIP nền không được khẳng định app FOREGROUND/màn hình bật (có thể đối chọi với lý do tắt app/offline).
6. Xóa kết quả thẩm định đã lưu của case test (không còn khớp dữ liệu); lần mở sau sẽ quét lại.
Dùng: python scripts/fix_scan_data.py   (DB lấy từ DATABASE_URL trong .env)
"""
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402

TEST = "(select trip_id from cases where case_id like 'TEST_C%' and violation_type is not null)"
DAY = "(select substr(violation_from,1,10) from cases where trip_id=p.trip_id)"
BASE = "p.accuracy_m=12.0 and p.speed is null"  # ping do chuyến gốc sinh ra (kịch bản luôn ghi speed)


def main() -> None:
    con = sqlite3.connect(make_url(get_settings().database_url).database)
    with con:
        n1 = con.execute(f"delete from driver_gps_ping as p where p.trip_id in {TEST} and substr(p.created_at,1,10) != {DAY}").rowcount
        n2 = con.execute(
            f"delete from driver_gps_ping as p where p.trip_id in {TEST} and {BASE} "
            f"and exists (select 1 from driver_gps_ping s where s.trip_id=p.trip_id and not (s.accuracy_m=12.0 and s.speed is null))").rowcount
        n3 = con.execute("update driver_status_log set app_state='BACKGROUND', screen_on=0 where status='OFFLINE' and status_source='SYSTEM' "
                         "and app_state='FOREGROUND' and screen_on=1 and driver_ref like 'DEMO_D10%'").rowcount
        n4 = con.execute("update communication_log set message_text='Hệ thống: chuyến đã được ghép cho tài xế.' "
                         "where message_text like 'Hệ thống: chuyến đã được ghép cho tài xế. Chưa%'").rowcount
        n4 += con.execute("update support_case set summary='Hệ thống mở hồ sơ rà soát chuyến do bị gắn cờ.' "
                          "where support_case_id like 'GAP_SC_%' and summary like '%chưa ghi nhận khiếu nại%'").rowcount
        n4 += con.execute("update delivery_order set event_type='PICKED_UP', otp_result=NULL, proof_type=NULL, receiver_confirmation=NULL "
                          "where order_id like 'GAP_ORD_%' and event_type='DELIVERED'").rowcount
        n4 += con.execute("update driver_status_log set app_state=NULL, screen_on=NULL where status='ON_TRIP' and status_source='SYSTEM' "
                          "and exists (select 1 from cases c where c.driver_ref=driver_status_log.driver_ref and c.occurred_at=driver_status_log.from_time) "
                          "and app_state='FOREGROUND' and screen_on=1 and last_heartbeat_at is null and heartbeat_gap_sec is null and shift_id is null").rowcount
        n5 = con.execute("delete from analysis_results where case_id like 'TEST_C%' or case_id like 'DEMO_C%'").rowcount
    print(f"ping sai ngày: -{n1}; ping gốc lẫn kịch bản: -{n2}; OFFLINE vô lý: {n3}; dòng nền sửa: {n4}; kết quả cũ xóa: {n5}")


if __name__ == "__main__":
    main()
