"""Registry-based scan rule engine for the judge.

Replaces if/else chains on ``flag_reason`` with a declarative registry: each
driver-submitted reason code maps to an independent rule object that declares
which DB tables/fields to scan and how to interpret the findings.

Design (per registry/strategy best practices):
  * Rules are registered by reason code in a central ``SCAN_REGISTRY``.
  * The engine does ``registry.get(reason_code)`` then ``rule.scan(context)`` —
    no branching on the reason code itself.
  * Each rule is independent: add/edit/remove one rule without touching others.
  * Rules never conclude fraud/violation. They return evidence descriptors
    (table, field, record_id, data_status, query_window) for the specialist.

Connected to backend: imported and used by ``backend/judge/adapter.py`` and
``backend/api.py`` via ``get_scan_plan`` / ``execute_scan_rule``.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping


# ── Data structures ─────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ScanTarget:
    """One table/field to scan for a given reason."""

    table: str
    """DB table name (e.g. ``driver_gps_ping``)."""

    field: str
    """Column/field to filter or read (e.g. ``driver_ref``)."""

    description: str = ""
    """Human-readable purpose of scanning this field."""


@dataclass(frozen=True)
class ScanResult:
    """Outcome of executing one scan rule against a case context."""

    reason_code: str
    table: str
    field: str
    record_id: str | None
    source_table: str
    query_window: dict[str, Any] | None
    data_status: str
    evidence_value: Any | None
    note: str = ""


@dataclass(frozen=True)
class ScanRule:
    """A single independent rule for one reason code.

    Attributes:
        reason_code: Stable identifier (e.g. ``APP_SYSTEM_ERROR``).
        group: Human group name (e.g. ``Lỗi app, hệ thống, đồng bộ``).
        description: What this rule checks.
        targets: Ordered list of tables/fields to scan.
        evidence_fields: Extra fields to pull from the target row(s).
        human_review_required: If True, always route to specialist regardless of
            scan outcome (per 20_case_vi_pham_ly_do_bang_can_quet.md guidance).
    """

    reason_code: str
    group: str
    description: str
    targets: tuple[ScanTarget, ...] = ()
    evidence_fields: tuple[str, ...] = ()
    human_review_required: bool = False

    def matches_reason(self, reason_code: str) -> bool:
        return self.reason_code == reason_code


# ── Registry ──────────────────────────────────────────────────────────────


class ScanRegistry:
    """Central registry of scan rules keyed by reason code."""

    def __init__(self) -> None:
        self._rules: dict[str, ScanRule] = {}

    def register(self, rule: ScanRule) -> None:
        """Register a rule. Overwrites any existing rule with same code."""
        self._rules[rule.reason_code] = rule

    def get(self, reason_code: str) -> ScanRule | None:
        """Look up a rule by reason code. No if/else branching."""
        return self._rules.get(reason_code)

    def codes(self) -> list[str]:
        return sorted(self._rules.keys())


SCAN_REGISTRY = ScanRegistry()


def register_rule(rule: ScanRule) -> ScanRule:
    """Decorator/helper to register a rule and return it."""
    SCAN_REGISTRY.register(rule)
    return rule


# ── Rule definitions (10 reason codes + OTHER_UNKNOWN, theo 20_case_vi_pham_ly_do_bang_can_quet.md) ─────────


RULE_APP_SYSTEM_ERROR = ScanRule(
    reason_code="APP_SYSTEM_ERROR",
    group="Lỗi app: crash, lag, nhận nhầm, không đồng bộ, không nhận thông báo, cổng thanh toán",
    description=(
        "Kiểm tra incident/lỗi API trùng cửa sổ thời gian và phạm vi ảnh hưởng "
        "gồm tài xế này; hoặc created_at khác xa received_at/synced_at."
    ),
    targets=(
        ScanTarget("app_event_log", "driver_ref", "Sự kiện app (crash, lỗi API, lag, đồng bộ…) liên quan tài xế"),
        ScanTarget("platform_incident", "incident_id", "Sự cố toàn nền tảng trùng cửa sổ thời gian"),
        ScanTarget("trip_offer", "driver_ref", "Offer có displayed/sent/trạng thái bất thường quanh thời điểm sự kiện"),
        ScanTarget("trip_event", "driver_ref", "Sự kiện chuyến có timestamp sai hoặc đồng bộ muộn"),
        ScanTarget("payment_transaction", "driver_ref", "Lỗi cổng thanh toán, trạng thái giao dịch sai"),
    ),
    evidence_fields=("event_type", "client_time", "server_time", "error_code", "incident_id", "incident_scope"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_APP_SYSTEM_ERROR)

RULE_CUSTOMER_REQUEST = ScanRule(
    reason_code="CUSTOMER_REQUEST",
    group="Khách yêu cầu, đổi điểm, hủy, không liên lạc được, không xuất hiện, nhận hộ",
    description=(
        "Có chat hoặc cuộc gọi trước sự kiện; trip_event ghi đổi điểm hoặc "
        "cancel_by là khách. Không có liên lạc; chính tài xế đề nghị hủy → mâu thuẫn."
    ),
    targets=(
        ScanTarget("communication_log", "driver_ref", "Liên lạc khách/tài xế trước sự kiện"),
        ScanTarget("trip_event", "driver_ref", "Đổi điểm / hủy chuyến (cancel_by, cancel_reason_code)"),
        ScanTarget("support_case", "driver_ref", "Hồ sơ khiếu nại liên quan"),
        ScanTarget("delivery_order", "driver_ref", "Đơn giao: đổi địa chỉ, nhận hộ"),
    ),
    evidence_fields=("channel", "direction", "started_at", "message_text", "cancel_by", "cancel_reason_code"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_CUSTOMER_REQUEST)

RULE_DEVICE_ISSUE = ScanRule(
    reason_code="DEVICE_ISSUE",
    group="Thiết bị: hết pin, khởi động lại, đổi máy, máy cũ",
    description=(
        "Pin tụt sát 0 trước khoảng trống GPS; last_boot_at sau khoảng trống; "
        "có đổi thiết bị. Pin còn cao; quyền vị trí bị tắt thủ công → mâu thuẫn."
    ),
    targets=(
        ScanTarget("device_info", "driver_ref", "Thông tin thiết bị, pin, quyền vị trí"),
        ScanTarget("driver_status_log", "driver_ref", "Trạng thái tài xế ca làm"),
        ScanTarget("driver_gps_ping", "driver_ref", "Chuỗi GPS ping (khoảng trống, mock_flag)"),
    ),
    evidence_fields=("battery_level", "power_saving_mode", "location_permission", "last_boot_at", "is_mock_flag"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_DEVICE_ISSUE)

RULE_ROAD_MAP_CONTEXT = ScanRule(
    reason_code="ROAD_MAP_CONTEXT",
    group="Đường cấm, tắc, phân luồng, bản đồ sai, điểm đón khó vào",
    description=(
        "map_context có cấm đường, sự cố hoặc giao thông nặng, hiệu lực và vị trí khớp "
        "lộ trình. Có tuyến thay thế hợp lý; không có hạn chế nào → mâu thuẫn."
    ),
    targets=(
        ScanTarget("map_context", "driver_ref", "Bối cảnh bản đồ (cấm đường, sự cố, giao thông)"),
        ScanTarget("driver_gps_ping", "driver_ref", "Lộ trình GPS thực tế so với bối cảnh"),
        ScanTarget("trip_route", "driver_ref", "Lộ trình thực tế và các tuyến thay thế"),
    ),
    evidence_fields=("context_type", "area_name", "valid_from", "valid_to", "severity", "restriction_type"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_ROAD_MAP_CONTEXT)

RULE_RELATION_SHARED_NETWORK = ScanRule(
    reason_code="RELATION_SHARED_NETWORK",
    group="Quen biết thật, khách quen, hoạt động cố định một khu vực",
    description=(
        "Chỉ là bối cảnh, không chứng minh gì. Trả về mức liên kết, số chuyến chung, "
        "dòng tiền quay lại; luôn chuyển chuyên viên."
    ),
    targets=(
        ScanTarget("account_link", "driver_ref", "Liên kết tài khoản (thiết bị, IP, thanh toán, quan hệ)"),
        ScanTarget("device_info", "driver_ref", "Thiết bị dùng chung"),
        ScanTarget("payment_transaction", "driver_ref", "Giao dịch thanh toán"),
    ),
    evidence_fields=("link_type", "risk_level", "shared_device_ids_json", "shared_ip_count", "trips_together_count"),
    human_review_required=True,
)
SCAN_REGISTRY.register(RULE_RELATION_SHARED_NETWORK)

RULE_VEHICLE_FLEET = ScanRule(
    reason_code="VEHICLE_FLEET",
    group="Xe sửa, xe sự cố, xe sắp hết pin hoặc nhiên liệu, xe thay thế, kiểm định, mô hình đội xe",
    description=(
        "Phiếu sửa hoặc phê duyệt tạm thời có trước sự kiện; GPS gần xưởng; hết pin/nhiên liệu thì GPS sau "
        "sự kiện đi thẳng tới trạm sạc/cây xăng. Phiếu tạo sau sự kiện (ghi bù), không có phê duyệt, xưởng "
        "không tồn tại, hoặc sau khi hủy vẫn nhận chuyến khác → mâu thuẫn."
    ),
    targets=(
        ScanTarget("depot_repair_order", "driver_ref", "Phiếu sửa chữa/bảo dưỡng và thời điểm tạo phiếu"),
        ScanTarget("vehicle_telemetry", "driver_ref", "Dữ liệu hành trình/trạng thái đánh lửa độc lập của xe"),
        ScanTarget("driver_gps_ping", "driver_ref", "GPS gần xưởng, trạm sạc, cây xăng"),
        ScanTarget("map_context", "driver_ref", "POI trạm sạc/cây xăng"),
    ),
    evidence_fields=("ticket_id", "depot_id", "check_in", "check_out", "ticket_created_at", "approval_status", "temporary_approval_from", "temporary_approval_to"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_VEHICLE_FLEET)

RULE_DRIVER_BUSY_OFF_DUTY = ScanRule(
    reason_code="DRIVER_BUSY_OFF_DUTY",
    group="Đang lái, đang bận chuyến khác, nghỉ ngắn, hết ca, đi sạc hoặc đổ nhiên liệu, chờ hợp lệ, ít khách",
    description=(
        "status và status_source khớp lời khai (hết ca, đang chờ khách/đơn, ở hàng đợi); GPS dừng tại vị trí "
        "phù hợp; không có offer được hiển thị. Đang online và có offer hiển thị mà không phản hồi, hoặc GPS "
        "không có điểm dừng tương ứng → mâu thuẫn."
    ),
    targets=(
        ScanTarget("driver_status_log", "driver_ref", "Trạng thái, nguồn trạng thái, hàng đợi"),
        ScanTarget("driver_gps_ping", "driver_ref", "Điểm dừng GPS"),
        ScanTarget("trip_event", "driver_ref", "Chuyến đang chờ/đang thực hiện"),
        ScanTarget("delivery_order", "driver_ref", "Đơn đang thực hiện"),
        ScanTarget("trip_offer", "driver_ref", "Offer có được hiển thị hay không"),
        ScanTarget("map_context", "driver_ref", "Khu chờ hợp lệ, trạm sạc, cây xăng"),
    ),
    evidence_fields=("status", "status_source", "from_time", "to_time", "displayed_at", "response"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_DRIVER_BUSY_OFF_DUTY)

RULE_GPS_INACCURATE = ScanRule(
    reason_code="GPS_INACCURATE",
    group="GPS lệch, trôi hoặc nhảy tại điểm đón, điểm trả hoặc khi tính tốc độ",
    description=(
        "accuracy_m lớn hoặc provider không phải GPS; vị trí trong gps_quality_zone; tọa độ nhảy rồi quay lại "
        "chuỗi bình thường. accuracy_m tốt, chuỗi ping liên tục ở vị trí bị nghi, hoặc có is_mock_flag → mâu thuẫn."
    ),
    targets=(
        ScanTarget("driver_gps_ping", "driver_ref", "Chất lượng và chuỗi ping quanh sự kiện"),
        ScanTarget("map_context", "driver_ref", "Vùng GPS kém (hầm, nhà cao tầng)"),
        ScanTarget("device_info", "driver_ref", "Model thiết bị, integrity flags"),
    ),
    evidence_fields=("accuracy_m", "provider", "satellite_count", "is_mock_flag"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_GPS_INACCURATE)

RULE_DRIVER_ACTION = ScanRule(
    reason_code="DRIVER_ACTION",
    group="Thao tác của tài xế: bấm nhầm, vô tình tắt app, quên tắt online, thao tác nhanh",
    description=(
        "Thao tác đơn lẻ và được sửa ngay sau đó; không lặp lại nhiều lần trong 30 ngày. Cùng loại thao tác "
        "lặp lại thường xuyên, hoặc response_time_ms quá ngắn và quá đồng đều qua nhiều offer → mâu thuẫn."
    ),
    targets=(
        ScanTarget("app_event_log", "driver_ref", "Thao tác bấm nhầm, đóng app, đồng bộ"),
        ScanTarget("trip_offer", "driver_ref", "Thời gian phản hồi offer"),
        ScanTarget("driver_status_log", "driver_ref", "Trạng thái online bị bỏ quên"),
    ),
    evidence_fields=("event_type", "client_time", "responded_at", "response_time_ms", "status", "repeat_count_30d"),
    human_review_required=False,
)
SCAN_REGISTRY.register(RULE_DRIVER_ACTION)

RULE_EMERGENCY_SAFETY = ScanRule(
    reason_code="EMERGENCY_SAFETY",
    group="Khẩn cấp, sức khỏe, an toàn, tránh va chạm",
    description=(
        "Ghi nhận có hay không hồ sơ SOS, sự cố hoặc bằng chứng gần thời điểm đó. "
        "Không phủ nhận hành vi; luôn chuyển chuyên viên."
    ),
    targets=(
        ScanTarget("support_case", "driver_ref", "Hồ sơ khiếu nại/SOS/an toàn"),
        ScanTarget("driver_gps_ping", "driver_ref", "Vị trí GPS quanh thời điểm khẩn cấp"),
        ScanTarget("trip_media", "driver_ref", "Ảnh/video bằng chứng an toàn"),
    ),
    evidence_fields=("case_type", "status", "created_at", "outcome", "media_type", "uploaded_at"),
    human_review_required=True,
)
SCAN_REGISTRY.register(RULE_EMERGENCY_SAFETY)

RULE_FAKE_TRIP = ScanRule(
    reason_code="FAKE_TRIP",
    group="Tạo cuốc ảo: người quen/khách quen đặt chuyến, nhiều chuyến ngắn lặp lại, sát mốc thưởng",
    description=(
        "Hợp 3 lý do của loại vi phạm: quan hệ tài xế - khách (account_link), chuyến có di chuyển thực hay không "
        "(trip_route), dòng tiền quay lại tài xế (payment_transaction), đặc thù khu vực (map_context). Quen biết, "
        "trùng IP hay chuyến ngắn chỉ là tín hiệu rủi ro; luôn chuyển chuyên viên."
    ),
    targets=(
        ScanTarget("account_link", "driver_ref", "Liên kết tài xế - khách: mức liên kết, số chuyến chung, dùng chung IP/thiết bị/thanh toán"),
        ScanTarget("trip_event", "driver_ref", "Sự kiện chuyến lặp lại cùng khách"),
        ScanTarget("trip_route", "driver_ref", "Quãng đường, thời lượng thực tế: có di chuyển thật không"),
        ScanTarget("payment_transaction", "driver_ref", "Dòng tiền quay vòng giữa tài xế và khách"),
        ScanTarget("support_case", "driver_ref", "Cảnh báo thưởng, khiếu nại liên quan"),
        ScanTarget("map_context", "driver_ref", "Đặc thù khu vực (khu công nghiệp, bến xe, ngõ hẹp) giải thích chuyến ngắn"),
    ),
    evidence_fields=("link_type", "risk_level", "shared_ip_count", "trips_together_count", "actual_distance_m", "txn_type", "amount", "counterpart_ref", "context_type", "area_name"),
    human_review_required=True,
)
SCAN_REGISTRY.register(RULE_FAKE_TRIP)

RULE_OTHER_UNKNOWN = ScanRule(
    reason_code="OTHER_UNKNOWN",
    group="Không phân loại được",
    description="Lý do chưa phân loại được. Không có rule cụ thể; chuyển chuyên viên.",
    targets=(),
    human_review_required=True,
)
SCAN_REGISTRY.register(RULE_OTHER_UNKNOWN)


# ── Engine ────────────────────────────────────────────────────────────────


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


# Cột thời gian của từng bảng quét: (cột bắt đầu, cột kết thúc nếu bản ghi có khoảng hiệu lực).
# Bảng không có trong danh sách (trip_route, trip_fare) chỉ lọc theo tài xế/chuyến.
_TIME_COLS = {
    "app_event_log": ("client_time", None), "platform_incident": ("incident_start", "incident_end"),
    "trip_offer": ("sent_at", None), "trip_event": ("event_created_at", None),
    "payment_transaction": ("created_at", None), "communication_log": ("started_at", None), "support_case": ("created_at", None),
    "delivery_order": ("event_time", None), "device_info": ("observed_at", None), "driver_gps_ping": ("created_at", None),
    "trip_media": ("uploaded_at", None),
    "driver_status_log": ("from_time", "to_time"), "map_context": ("valid_from", "valid_to"),
    "account_link": ("last_seen", None), "depot_repair_order": ("check_in", "check_out"),
    "vehicle_door_sensor": ("event_time", None),
    "cabin_occupancy_sensor": ("observed_at", None),
    "vehicle_telemetry": ("recorded_at", None),
    "driver_incentive_progress": ("window_start", "window_end"),
    "cod_settlement": ("collected_at", None),
}
# Bảng gọi tài xế/tài khoản bằng cột khác `driver_ref`.
_SUBJECT_ALIAS = {"account_link": "account_id"}


# Khóa tự nhiên để chuyên viên truy ngược bản ghi (ưu tiên hơn id tự tăng).
_NATURAL_KEYS = ("event_id", "offer_id", "txn_id", "support_case_id", "media_id", "ticket_id")

# Giới hạn số dòng trả về theo bảng (tránh cắt cụt map_context / chuỗi GPS ping).
_TABLE_LIMITS = {"map_context": 30, "driver_gps_ping": 50}
_DEFAULT_TABLE_LIMIT = 25
_MAP_CONTEXT_EXPIRED_LOOKBACK_DAYS = 7
_MAP_CONTEXT_MAX_EXPIRED = 2
_PRIORITY_MAP_CONTEXT_TYPES = frozenset({"ROAD_CLOSURE", "CONSTRUCTION", "RESTRICTION", "SPEED_ZONE"})
_GPS_COMPACT_THRESHOLD = 6
_GPS_COMPACT_MAX_ROWS = 6
_MICROSECOND_ZERO_RE = re.compile(r"(\d{2}:\d{2}:\d{2})\.000000(?=$|[^\d])")


def _parse_utc_naive(v: Any) -> datetime | None:
    """Chuyển mốc thời gian (ISO hoặc datetime) về UTC naive datetime để tính toán/so sánh."""
    if not v:
        return None
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _norm_time(v: Any) -> str | None:
    """Đưa mốc thời gian (ISO, có/không múi giờ) về định dạng chuỗi của SQLite để so sánh được."""
    dt = _parse_utc_naive(v)
    return dt.strftime("%Y-%m-%d %H:%M:%S.%f") if dt else None


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Tính khoảng cách đường chim bay (km) giữa hai tọa độ WGS84."""
    r_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _clean_evidence_val(v: Any) -> Any:
    """Chuẩn hóa giá trị cột cho evidence_value (bỏ phần .000000 ở timestamp để tiết kiệm token)."""
    if isinstance(v, datetime):
        return _MICROSECOND_ZERO_RE.sub(r"\1", v.isoformat())
    if isinstance(v, str) and ".000000" in v:
        return _MICROSECOND_ZERO_RE.sub(r"\1", v)
    return v


def _row_to_evidence(row: Mapping[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Chuyển một dòng DB thành evidence_value (bỏ cột id và giá trị None)."""
    ev = {
        k: _clean_evidence_val(v)
        for k, v in dict(row).items()
        if v is not None and k != "id"
    }
    if extra:
        ev.update(extra)
    return ev


def _map_context_validity_status(row: Mapping[str, Any], lo: str | None, hi: str | None) -> str:
    """Gắn nhãn hiệu lực cho dòng map_context so với cửa sổ chuyến đi."""
    vf = _norm_time(row.get("valid_from"))
    vt = _norm_time(row.get("valid_to"))
    if lo and vt and vt < lo:
        return "EXPIRED_BEFORE_TRIP"
    if hi and vf and vf > hi:
        return "NOT_YET_VALID"
    return "ACTIVE_IN_WINDOW"


def _build_time_filter(
    table: str,
    cols: set[str],
    from_time: Any,
    to_time: Any,
) -> tuple[list[str], dict[str, Any], str]:
    """Tạo điều kiện WHERE/ORDER BY theo đặc thù từng bảng (NULL check_in, expired map_context, cod_settlement)."""
    lo_dt = _parse_utc_naive(from_time)
    hi_dt = _parse_utc_naive(to_time)
    lo = lo_dt.strftime("%Y-%m-%d %H:%M:%S.%f") if lo_dt else None
    hi = hi_dt.strftime("%Y-%m-%d %H:%M:%S.%f") if hi_dt else None
    where: list[str] = []
    params: dict[str, Any] = {}

    if table == "cod_settlement" and "collected_at" in cols:
        ts_expr = "COALESCE(collected_at, remitted_at, due_at)"
        if hi:
            where.append(f"({ts_expr} IS NULL OR {ts_expr} <= :to_time)")
            params["to_time"] = hi
        if lo:
            where.append(f"({ts_expr} IS NULL OR {ts_expr} >= :from_time)")
            params["from_time"] = lo
        return where, params, f" ORDER BY {ts_expr}"

    if table == "depot_repair_order" and "check_in" in cols and "ticket_created_at" in cols:
        if hi_dt:
            # Mở rộng +12 giờ sau sự kiện để không bỏ sót phiếu sửa chữa tạo bù trong ngày sau khi lái xe.
            hi_extended = (hi_dt + timedelta(hours=12)).strftime("%Y-%m-%d %H:%M:%S.%f")
            where.append("COALESCE(check_in, ticket_created_at) <= :to_time")
            params["to_time"] = hi_extended
        if lo:
            if "check_out" in cols:
                where.append("COALESCE(check_out, check_in, ticket_created_at) >= :from_time")
            else:
                where.append("COALESCE(check_in, ticket_created_at) >= :from_time")
            params["from_time"] = lo
        return where, params, " ORDER BY COALESCE(check_in, ticket_created_at)"

    if table == "map_context" and "valid_from" in cols and "valid_to" in cols:
        active_parts: list[str] = []
        if hi:
            active_parts.append("(valid_from IS NULL OR valid_from <= :to_time)")
            params["to_time"] = hi
        if lo:
            active_parts.append("(valid_to IS NULL OR valid_to >= :from_time)")
            params["from_time"] = lo
            expired_lo = (lo_dt - timedelta(days=_MAP_CONTEXT_EXPIRED_LOOKBACK_DAYS)).strftime("%Y-%m-%d %H:%M:%S.%f")
            params["expired_from_time"] = expired_lo

        if lo and hi:
            active_sql = " AND ".join(active_parts)
            where.append(
                f"(({active_sql}) OR (valid_to IS NOT NULL AND valid_to < :from_time AND valid_to >= :expired_from_time))"
            )
        elif lo:
            where.append("(valid_to IS NULL OR valid_to >= :expired_from_time)")
        elif hi:
            where.append("(valid_from IS NULL OR valid_from <= :to_time)")

        if active_parts:
            active_sql = " AND ".join(active_parts)
            order = (
                f" ORDER BY CASE WHEN {active_sql} THEN 0 ELSE 1 END ASC, "
                "COALESCE(valid_to, '9999-12-31 23:59:59.999999') DESC, valid_from ASC"
            )
        else:
            order = " ORDER BY COALESCE(valid_to, '9999-12-31 23:59:59.999999') DESC, valid_from ASC"
        return where, params, order

    start_col, end_col = _TIME_COLS.get(table, (None, None))
    if start_col in cols:
        if end_col:  # bản ghi có khoảng hiệu lực: lấy phần giao với cửa sổ
            if hi:
                where.append(f"{start_col} <= :to_time")
                params["to_time"] = hi
            if lo:
                where.append(f"({end_col} IS NULL OR {end_col} >= :from_time)")
                params["from_time"] = lo
        else:
            if hi:
                where.append(f"{start_col} <= :to_time")
                params["to_time"] = hi
            if lo:
                where.append(f"{start_col} >= :from_time")
                params["from_time"] = lo
    order = f" ORDER BY {start_col}" if start_col in cols else ""
    return where, params, order


def _compute_gps_segment_speeds(rows: list[Mapping[str, Any]]) -> tuple[dict[int, float], list[str], list[float]]:
    """Tính tốc độ Haversine (km/h) giữa các ping GPS liên tiếp có timestamp khác nhau (dt >= 1s, dist > 0)."""
    implied_by_idx: dict[int, float] = {}
    segments: list[str] = []
    kmhs: list[float] = []
    prev: tuple[datetime, float, float, str] | None = None

    for idx, row in enumerate(rows):
        lat, lon = row.get("lat"), row.get("lon")
        dt = _parse_utc_naive(row.get("created_at"))
        if lat is None or lon is None or dt is None:
            continue
        curr_lat, curr_lon = float(lat), float(lon)
        curr_tstr = dt.strftime("%Y-%m-%d %H:%M:%S")
        if prev is not None:
            prev_dt, prev_lat, prev_lon, prev_tstr = prev
            dt_sec = (dt - prev_dt).total_seconds()
            if dt_sec > 0:
                if dt_sec >= 1.0:
                    dist_km = _haversine_km(prev_lat, prev_lon, curr_lat, curr_lon)
                    if dist_km > 0:
                        kmh = round(dist_km / (dt_sec / 3600.0), 1)
                        implied_by_idx[idx] = kmh
                        segments.append(f"{prev_tstr}->{curr_tstr}: {round(dist_km * 1000)}m/{round(dt_sec, 1)}s={kmh}km/h")
                        kmhs.append(kmh)
                prev = (dt, curr_lat, curr_lon, curr_tstr)
        else:
            prev = (dt, curr_lat, curr_lon, curr_tstr)

    return implied_by_idx, segments, kmhs


def _filter_map_context_rows(
    rows: list[Mapping[str, Any]],
    lo_dt: datetime | None,
    lo_norm: str | None,
    hi_norm: str | None,
) -> list[tuple[Mapping[str, Any], str]]:
    """Giữ toàn bộ bản ghi còn hiệu lực và tối đa 2 bản ghi hết hạn gần nhất (trong 7 ngày trước from_time)."""
    active_rows: list[tuple[Mapping[str, Any], str]] = []
    expired_candidates: list[tuple[Mapping[str, Any], str, datetime]] = []
    cutoff = lo_dt - timedelta(days=_MAP_CONTEXT_EXPIRED_LOOKBACK_DAYS) if lo_dt else None

    for row in rows:
        status = _map_context_validity_status(row, lo_norm, hi_norm)
        if status != "EXPIRED_BEFORE_TRIP":
            active_rows.append((row, status))
            continue
        vt_dt = _parse_utc_naive(row.get("valid_to"))
        if cutoff is not None and vt_dt is not None and vt_dt >= cutoff:
            expired_candidates.append((row, status, vt_dt))

    expired_candidates.sort(
        key=lambda item: (item[0].get("context_type") in _PRIORITY_MAP_CONTEXT_TYPES, item[2]),
        reverse=True,
    )
    kept_expired = [(row, status) for row, status, _ in expired_candidates[:_MAP_CONTEXT_MAX_EXPIRED]]
    return active_rows + kept_expired


def _select_key_gps_indices(
    rows: list[Mapping[str, Any]],
    trip_id: str | None,
    max_rows: int = _GPS_COMPACT_MAX_ROWS,
) -> list[int]:
    """Chọn tối đa max_rows ping tiêu biểu (giữ ping đầu/cuối và ưu tiên ping có tín hiệu/khớp trip_id)."""
    n = len(rows)
    if n <= _GPS_COMPACT_THRESHOLD or n <= max_rows:
        return list(range(n))

    selected: set[int] = {0, n - 1}
    scored: list[tuple[int, int]] = []
    for idx in range(1, n - 1):
        row = rows[idx]
        acc = row.get("accuracy_m")
        spd = row.get("speed_kmh")
        prov = row.get("provider")
        high_signal = (
            (prov is not None and prov != "GPS")
            or (acc is not None and float(acc) >= 30.0)
            or (spd is not None and float(spd) >= 20.0)
            or bool(row.get("is_mock_flag"))
        )
        has_signal = high_signal or spd is not None or (acc is not None and acc != 12.0)
        matches_trip = bool(trip_id and row.get("trip_id") == trip_id)
        score = (4 if high_signal else (2 if has_signal else 0)) + (1 if matches_trip else 0)
        scored.append((score, idx))

    scored.sort(key=lambda item: (-item[0], item[1]))
    for _, idx in scored[: max_rows - len(selected)]:
        selected.add(idx)
    return sorted(selected)


def _fetch_similar_trip_media(
    sess,
    rows: list[Mapping[str, Any]],
    rule: ScanRule,
    target: ScanTarget,
    query_window: dict[str, Any] | None,
) -> list[ScanResult]:
    """Truy thêm các bản ghi trip_media được tham chiếu trong similar_media_ids_json (bỏ qua cửa sổ thời gian)."""
    from sqlalchemy import text

    seen_ids = {str(r["media_id"]) for r in rows if r.get("media_id")}
    extra_results: list[ScanResult] = []

    for row in rows:
        raw = row.get("similar_media_ids_json")
        if not raw:
            continue
        try:
            refs = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            continue
        if not isinstance(refs, list):
            continue
        for mid in refs:
            mid_str = str(mid).strip() if mid else ""
            if not mid_str or mid_str in seen_ids:
                continue
            seen_ids.add(mid_str)
            ref_rows = sess.execute(
                text("SELECT * FROM trip_media WHERE media_id = :mid"),
                {"mid": mid_str},
            ).mappings().all()
            for ref_row in ref_rows:
                rec_id = str(ref_row.get("media_id") or ref_row.get("id") or mid_str)
                extra_results.append(
                    ScanResult(
                        reason_code=rule.reason_code,
                        table=target.table,
                        field=target.field,
                        record_id=rec_id,
                        source_table=target.table,
                        query_window=query_window,
                        data_status="FOUND",
                        evidence_value=_row_to_evidence(ref_row),
                        note=f"Tìm thấy {target.table} qua tham chiếu chéo similar_media_ids_json (media_id={mid_str})",
                    )
                )
    return extra_results


_CATALOG_JSON = Path(__file__).resolve().parents[1] / "violation_catalog.json"
# Catalog lẫn tên cột (created_at, sent...) và policy_config (chính sách dùng chung, RAG đã lo) → chỉ quét bảng dữ liệu thật.
_SCANNABLE_TABLES = set(_TIME_COLS) | {"trip_route", "trip_fare"}


def seed_violation_catalog() -> None:
    """Nạp violation_catalog.json vào bảng violation_catalog nếu loại đó chưa có (DB là nguồn đọc; sửa DB không bị đè)."""
    from backend.db import session_scope
    from backend.db.models import ViolationCatalogORM

    catalog = json.loads(_CATALOG_JSON.read_text(encoding="utf-8"))
    with session_scope() as sess:
        for vtype, entry in catalog.items():
            row = sess.get(ViolationCatalogORM, vtype)
            if row is None:
                sess.add(ViolationCatalogORM(violation_type=vtype, entry_json=json.dumps(entry, ensure_ascii=False)))
                continue
            # Loại đã có trong DB: chỉ bổ sung `evidence` cho lý do còn thiếu khóa này, không đụng phần đã sửa trong DB.
            db_entry, src = json.loads(row.entry_json), {r["id"]: r for r in entry["reasons"]}
            changed = False
            for r in db_entry.get("reasons", []):
                if "evidence" not in r and src.get(r["id"], {}).get("evidence"):
                    r["evidence"], changed = src[r["id"]]["evidence"], True
            if changed:
                row.entry_json = json.dumps(db_entry, ensure_ascii=False)


def load_violation_catalog() -> dict[str, Any]:
    """Toàn bộ danh mục loại vi phạm đọc từ DB, cùng cấu trúc với violation_catalog.json."""
    from backend.db import session_scope
    from backend.db.models import ViolationCatalogORM

    with session_scope() as sess:
        return {r.violation_type: json.loads(r.entry_json) for r in sess.query(ViolationCatalogORM).all()}


def violation_entry(violation_type: str | None) -> dict[str, Any] | None:
    """Một loại vi phạm từ DB, hoặc None nếu không có."""
    from backend.db import session_scope
    from backend.db.models import ViolationCatalogORM

    if not violation_type:
        return None
    with session_scope() as sess:
        row = sess.get(ViolationCatalogORM, violation_type)
        return json.loads(row.entry_json) if row else None


_EMPTY_STATUSES = frozenset({"NO_EVENT", "SOURCE_ERROR", "NOT_COLLECTED"})
_MAX_REQUESTS = 3
_STOPWORDS = frozenset("và hoặc của cho các khi đã đang không có được là thì nên với tại trong theo do bị một những này đó vì để ra vào lên".split())


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"\w+", (s or "").lower()) if len(w) > 1 and w not in _STOPWORDS}


def resolve_reason(entry: dict[str, Any] | None, *candidates: str | None, text: str = "") -> dict[str, Any] | None:
    """Lý do giải trình của case: mã đầu tiên trong `candidates` có trong loại vi phạm (mã tài xế chọn, mã judge khớp);
    không có thì lý do có nhãn trùng nhiều từ nhất với lời giải trình (ít nhất 2 từ), còn lại None."""
    if not entry:
        return None
    reasons = entry.get("reasons", [])
    for c in candidates:
        hit = next((r for r in reasons if c and r["id"] == c), None)
        if hit:
            return hit
    # Chỉ tính từ đặc trưng (có trong nhãn của đúng một lý do): từ chung như "chuyến", "khách" không phân biệt được lý do.
    labels = {r["id"]: _words(r["label"]) for r in reasons}
    df: dict[str, int] = {}
    for ws in labels.values():
        for w in ws:
            df[w] = df.get(w, 0) + 1
    said = _words(text)
    scored = sorted(((len({w for w in said & labels[r["id"]] if df[w] == 1}), r) for r in reasons), key=lambda x: -x[0])
    if not scored or scored[0][0] < 2 or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        return None  # không đủ chắc hoặc hòa giữa hai lý do
    return scored[0][1]


def when_phrase(lo: str | None, hi: str | None) -> str:
    """", ngày 11/11 khoảng 07:00–10:20" từ cửa sổ vi phạm (giờ như chuỗi đã lưu)."""
    a = re.match(r"\d{4}-(\d{2})-(\d{2})[ T](\d{2}:\d{2})", lo or "")
    b = re.match(r"\d{4}-\d{2}-\d{2}[ T](\d{2}:\d{2})", hi or "")
    if not a:
        return ""
    return f", ngày {a[2]}/{a[1]} khoảng {a[3]}" + (f"–{b[1]}" if b else "")


def evidence_requests(entry: dict[str, Any] | None, reason: dict[str, Any] | None, facts: list[Any], when: str = "") -> list[str]:
    """Chứng từ tài xế còn thiếu, lấy từ `evidence` của lý do trong catalog: mỗi bảng đã quét mà không có bản ghi
    (NO_EVENT/SOURCE_ERROR/NOT_COLLECTED) → chứng từ thay thế cho bảng đó. Không rõ lý do thì xét mọi lý do của loại vi phạm.
    Mọi bảng đều có bản ghi nhưng vẫn chưa đủ → yêu cầu chứng từ độc lập cho chính lý do (hoặc loại vi phạm)."""
    if not entry:
        return []
    get = lambda f, k: f.get(k) if isinstance(f, dict) else getattr(f, k, None)  # noqa: E731  fact dạng dict (đã lưu) hoặc JudgeFact
    found = {get(f, "source_table") for f in facts if get(f, "data_status") == "FOUND"}
    empty = [t for t in dict.fromkeys(get(f, "source_table") for f in facts if get(f, "data_status") in _EMPTY_STATUSES) if t and t not in found]
    out: list[str] = []
    for r in [reason] if reason else entry.get("reasons", []):
        for t in empty:
            doc = (r.get("evidence") or {}).get(t)
            if doc and len(out) < _MAX_REQUESTS:
                item = f"Bổ sung: {doc}{when}."
                if item not in out:
                    out.append(item)
        empty = [t for t in empty if not (r.get("evidence") or {}).get(t)]  # mỗi bảng chỉ xin một chứng từ
    if not out and reason:  # dữ liệu hệ thống có nhưng chưa đủ kết luận → chứng từ trực tiếp cho lý do tài xế nêu
        out = [f"Bổ sung: {doc}{when}." for doc in dict.fromkeys((reason.get("evidence") or {}).values())][:_MAX_REQUESTS]
    return out  # không có gì cụ thể để xin thì để trống, không thêm câu chung


def rule_for_violation(violation_type: str | None, reason_id: str | None = None) -> ScanRule | None:
    """Rule quét theo bảng của lý do giải trình (``reason_id``, vd SELECTIVE_CANCEL.1); không có thì quét hợp các lý do của loại vi phạm."""
    entry = violation_entry(violation_type)
    if not entry:
        return None
    matched = [r for r in entry["reasons"] if reason_id and r["id"] == reason_id]
    reasons = matched or entry["reasons"]  # shortcut: lý do lạ/rỗng → gộp như cũ, không để rule rỗng
    tables = dict.fromkeys(t for r in reasons for t in r["tables"] if t in _SCANNABLE_TABLES)
    return ScanRule(
        reason_code=violation_type,
        group=entry["name"],
        description=(
            f"Quét các bảng của lý do {reason_id}." if matched
            else "Quét các bảng đối chiếu cho mọi lý do giải trình chuẩn của loại vi phạm."
        ),
        targets=tuple(ScanTarget(t, "driver_ref") for t in tables),
    )


def get_scan_plan(reason_code: str) -> ScanRule | None:
    """Public entry: return the scan rule for a reason code, or None.

    This is the single lookup point — callers never branch on reason_code.
    """
    return SCAN_REGISTRY.get(reason_code)


_MULTI_TRIP_VIOLATIONS = frozenset({"OFF_PLATFORM_TRIP"})
_MULTI_TRIP_TABLES = frozenset({"trip_event", "trip_offer", "trip_route"})


def execute_scan_rule(
    rule: ScanRule,
    context: dict[str, Any],
    session=None,
) -> list[ScanResult]:
    """Execute one scan rule against a case context.

    Args:
        rule: The ScanRule to run (from ``get_scan_plan``).
        context: Must contain at least ``driver_ref`` and optionally ``trip_id``,
            ``order_id``, ``case_id``, ``from_time``, ``to_time``.
        session: Optional SQLAlchemy session. If None, a short-lived session is
            opened via ``session_scope``.

    Returns:
        A list of ScanResult, one per target table/field scanned.
    """
    from backend.db import session_scope
    from sqlalchemy import text

    driver_ref = context.get("driver_ref") or context.get("case_id") or ""
    trip_id = context.get("trip_id")
    order_id = context.get("order_id")
    from_time = context.get("from_time")
    to_time = context.get("to_time")
    lo_dt = _parse_utc_naive(from_time)
    lo_norm = lo_dt.strftime("%Y-%m-%d %H:%M:%S.%f") if lo_dt else None
    hi_norm = _norm_time(to_time)

    results: list[ScanResult] = []

    def _run(target: ScanTarget, sess) -> None:
        query_window = None
        if from_time or to_time:
            query_window = {"from_time": from_time, "to_time": to_time}

        # Table/column names come from this module's constants and the live schema (not user input),
        # so concatenation is safe; values are always bound parameters.
        try:
            from sqlalchemy import inspect

            cols = {c["name"] for c in inspect(sess.connection()).get_columns(target.table)}
            if not cols:
                raise LookupError(f"bảng {target.table} không tồn tại")
            subject = target.field if target.field in cols else _SUBJECT_ALIAS.get(target.table)
            where, params = [], {}
            if subject in cols:  # bảng không gắn với tài xế (vd. map_context) chỉ lọc theo cửa sổ thời gian
                where.append(f"{subject} = :driver_ref")
                params["driver_ref"] = driver_ref
            if (
                trip_id
                and "trip_id" in cols
                and not (rule.reason_code in _MULTI_TRIP_VIOLATIONS and target.table in _MULTI_TRIP_TABLES)
            ):  # dòng không gắn chuyến (NULL) là dữ liệu cấp tài xế, vẫn nằm trong cửa sổ
                where.append("(trip_id = :trip_id OR trip_id IS NULL)")
                params["trip_id"] = trip_id
            if order_id and "order_id" in cols:
                where.append("(order_id = :order_id OR order_id IS NULL)")
                params["order_id"] = order_id
            elif order_id and "ref_order_id" in cols:
                where.append("(ref_order_id = :order_id OR ref_order_id IS NULL)")
                params["order_id"] = order_id

            time_where, time_params, order = _build_time_filter(target.table, cols, from_time, to_time)
            where.extend(time_where)
            params.update(time_params)
            limit = _TABLE_LIMITS.get(target.table, _DEFAULT_TABLE_LIMIT)
            sql = f"SELECT * FROM {target.table}{' WHERE ' + ' AND '.join(where) if where else ''}{order} LIMIT {limit}"
        except Exception as exc:
            rows = exc
        else:
            rows = None

        try:
            if isinstance(rows, Exception):
                raise rows
            rows = sess.execute(text(sql), params).mappings().all()
        except Exception as exc:  # table may not exist in older DBs
            results.append(
                ScanResult(
                    reason_code=rule.reason_code,
                    table=target.table,
                    field=target.field,
                    record_id=None,
                    source_table=target.table,
                    query_window=query_window,
                    data_status="SOURCE_ERROR",
                    evidence_value=None,
                    note=f"Không quét được {target.table}.{target.field}: {exc}",
                )
            )
            return

        if not rows:
            results.append(
                ScanResult(
                    reason_code=rule.reason_code,
                    table=target.table,
                    field=target.field,
                    record_id=None,
                    source_table=target.table,
                    query_window=query_window,
                    data_status="NO_EVENT",
                    evidence_value=None,
                    note=f"Không tìm thấy bản ghi trong {target.table} cho {target.field}={driver_ref}",
                )
            )
            return

        implied_by_idx: dict[int, float] = {}
        gps_segments: list[str] = []
        gps_kmhs: list[float] = []
        if target.table == "driver_gps_ping" and len(rows) > 1:
            implied_by_idx, gps_segments, gps_kmhs = _compute_gps_segment_speeds(rows)

        if target.table == "map_context":
            case_id = str(context.get("case_id") or "")
            filtered_map = [
                (row, status)
                for row, status in _filter_map_context_rows(rows, lo_dt, lo_norm, hi_norm)
                if not (
                    row.get("context_type") == "AREA_PROFILE"
                    and "Khu vực chuyến " in str(row.get("area_name") or "")
                    and (not case_id or case_id not in str(row.get("area_name") or ""))
                )
            ]
            emit_items: list[tuple[int, Mapping[str, Any], dict[str, Any] | None]] = [
                (idx, row, {"validity_status": status})
                for idx, (row, status) in enumerate(filtered_map)
            ]
        elif target.table == "driver_gps_ping":
            keep_indices = _select_key_gps_indices(rows, trip_id)
            emit_items = [
                (
                    idx,
                    rows[idx],
                    {"implied_segment_kmh": implied_by_idx[idx]} if idx in implied_by_idx else None,
                )
                for idx in keep_indices
            ]
        elif target.table == "trip_event":
            emit_items = []
            for idx, row in enumerate(rows):
                extra: dict[str, Any] = {}
                rlat, rlon = row.get("lat"), row.get("lon")
                if rlat is not None and rlon is not None:
                    plat, plon = row.get("pickup_lat"), row.get("pickup_lon")
                    dlat, dlon = row.get("dropoff_lat"), row.get("dropoff_lon")
                    if plat is not None and plon is not None:
                        extra["distance_to_pickup_m"] = round(_haversine_km(float(rlat), float(rlon), float(plat), float(plon)) * 1000)
                    if dlat is not None and dlon is not None:
                        extra["distance_to_dropoff_m"] = round(_haversine_km(float(rlat), float(rlon), float(dlat), float(dlon)) * 1000)
                emit_items.append((idx, row, extra or None))
        else:
            emit_items = [(idx, row, None) for idx, row in enumerate(rows)]

        for _, row, extra in emit_items:
            results.append(
                ScanResult(
                    reason_code=rule.reason_code,
                    table=target.table,
                    field=target.field,
                    record_id=str(next((row[k] for k in _NATURAL_KEYS if row.get(k)), None) or row.get("id") or driver_ref),
                    source_table=target.table,
                    query_window=query_window,
                    data_status="FOUND",
                    # Toàn bộ cột có giá trị của dòng: judge/chuyên viên cần đọc nội dung, không chỉ biết "có bản ghi".
                    evidence_value=_row_to_evidence(row, extra),
                    note=f"Tìm thấy {target.table} ({target.field}={driver_ref})",
                )
            )

        if gps_segments:
            results.append(
                ScanResult(
                    reason_code=rule.reason_code,
                    table=target.table,
                    field=target.field,
                    record_id="gps_implied_speed_summary",
                    source_table=target.table,
                    query_window=query_window,
                    data_status="FOUND",
                    evidence_value={
                        "segment_count": len(gps_segments),
                        "min_implied_kmh": min(gps_kmhs),
                        "max_implied_kmh": max(gps_kmhs),
                        "segments": gps_segments[:12],
                    },
                    note="Tổng hợp tốc độ Haversine ước tính giữa các ping GPS có timestamp khác nhau",
                )
            )

        if target.table == "trip_media":
            results.extend(_fetch_similar_trip_media(sess, rows, rule, target, query_window))

    own_session = session is None
    if own_session:
        from backend.db import session_scope
        with session_scope() as sess:
            for target in rule.targets:
                _run(target, sess)
    else:
        for target in rule.targets:
            _run(target, session)

    if not rule.targets:
        results.append(
            ScanResult(
                reason_code=rule.reason_code,
                table="",
                field="",
                record_id=None,
                source_table="",
                query_window=None,
                data_status="NOT_COLLECTED",
                evidence_value=None,
                note="Chưa có rule cụ thể cho lý do này → chuyển chuyên viên",
            )
        )

    return results


__all__ = [
    "ScanTarget",
    "ScanResult",
    "ScanRule",
    "ScanRegistry",
    "SCAN_REGISTRY",
    "register_rule",
    "get_scan_plan",
    "execute_scan_rule",
    "rule_for_violation",
    "seed_violation_catalog",
    "load_violation_catalog",
    "violation_entry",
    "RULE_APP_SYSTEM_ERROR",
    "RULE_CUSTOMER_REQUEST",
    "RULE_DEVICE_ISSUE",
    "RULE_ROAD_MAP_CONTEXT",
    "RULE_RELATION_SHARED_NETWORK",
    "RULE_VEHICLE_FLEET",
    "RULE_DRIVER_BUSY_OFF_DUTY",
    "RULE_GPS_INACCURATE",
    "RULE_DRIVER_ACTION",
    "RULE_EMERGENCY_SAFETY",
    "RULE_FAKE_TRIP",
    "RULE_OTHER_UNKNOWN",
]
