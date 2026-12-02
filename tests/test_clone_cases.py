"""scripts/clone_cases.py: dời mốc thời gian khi nhân bản case sang ngày mới."""
from datetime import timedelta

from scripts.clone_cases import shift_text

D = timedelta(days=100)


def test_shift_text_moves_every_timestamp_and_keeps_format():
    assert shift_text("2026-11-05 08:10:00.000000", D) == "2027-02-13 08:10:00.000000"
    assert shift_text("2026-11-05 08:10:00", D) == "2027-02-13 08:10:00"  # không có phần giây lẻ thì giữ nguyên dạng
    assert shift_text('{"at": "2026-11-05 08:14:00.000000", "n": 3} lúc 08:20', D) == '{"at": "2027-02-13 08:14:00.000000", "n": 3} lúc 08:20'
    assert shift_text("không có mốc nào 08:20", D) == "không có mốc nào 08:20"
