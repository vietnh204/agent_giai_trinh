"""Loại vi phạm có câu chuyện về lộ trình / điểm đón-trả / giao hàng: chỉ các loại này mới dùng quỹ đạo GPS của chuyến.

Các loại khác (đứng yên, tắt GPS, tài khoản, thanh toán...) không có quỹ đạo chuyến: GPS của họ do kịch bản riêng sinh ra.
"""
ROUTE_VIOLATIONS = frozenset({"ROUTE_DEVIATION", "FAKE_TRIP", "DELIVERY_FALSE_CONFIRM", "PREMATURE_STATUS"})
