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

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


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
    evidence_fields=("battery_level", "power_saving_mode", "location_permission", "last_boot_at", "is_mock_flag", "gap_seconds"),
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
    evidence_fields=("context_type", "area_name", "valid_from", "valid_to", "severity", "speed_limit_kmh"),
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
        ScanTarget("account_security_log", "driver_ref", "Sự kiện bảo mật tài khoản"),
        ScanTarget("device_info", "driver_ref", "Thiết bị dùng chung"),
        ScanTarget("payment_transaction", "driver_ref", "Giao dịch thanh toán"),
    ),
    evidence_fields=("link_type", "link_strength", "shared_device_ids", "shared_ip_count", "trips_together_count"),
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
        ScanTarget("vehicle_registry", "driver_ref", "Xe, phê duyệt tạm thời, hiệu lực kiểm định/bảo hiểm"),
        ScanTarget("depot_repair_order", "driver_ref", "Phiếu sửa chữa/bảo dưỡng và thời điểm tạo phiếu"),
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
    evidence_fields=("status", "status_source", "from_time", "to_time", "queue_zone", "displayed_at", "response"),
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
    evidence_fields=("accuracy_m", "provider", "satellite_count", "is_mock_flag", "gps_quality_zone", "gap_seconds"),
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


def get_scan_plan(reason_code: str) -> ScanRule | None:
    """Public entry: return the scan rule for a reason code, or None.

    This is the single lookup point — callers never branch on reason_code.
    """
    return SCAN_REGISTRY.get(reason_code)


def execute_scan_rule(
    rule: ScanRule,
    context: dict[str, Any],
    session=None,
) -> list[ScanResult]:
    """Execute one scan rule against a case context.

    Args:
        rule: The ScanRule to run (from ``get_scan_plan``).
        context: Must contain at least ``driver_ref`` and optionally ``trip_id``,
            ``case_id``, ``from_time``, ``to_time``.
        session: Optional SQLAlchemy session. If None, a short-lived session is
            opened via ``session_scope``.

    Returns:
        A list of ScanResult, one per target table/field scanned.
    """
    from backend.db import session_scope
    from sqlalchemy import text

    driver_ref = context.get("driver_ref") or context.get("case_id") or ""
    trip_id = context.get("trip_id")
    from_time = context.get("from_time")
    to_time = context.get("to_time")

    results: list[ScanResult] = []

    def _run(target: ScanTarget, sess) -> None:
        query_window = None
        if from_time or to_time:
            query_window = {"from_time": from_time, "to_time": to_time}

        # Build a parameterised SELECT against the declared table/field.
        # Table/column names come from this module's constants (not user input),
        # so concatenation is safe.
        where = f"{target.field} = :driver_ref"
        params: dict[str, Any] = {"driver_ref": driver_ref}
        if trip_id and target.table in ("driver_gps_ping", "trip_event", "trip_route", "trip_offer", "trip_media", "delivery_order"):
            where += " AND trip_id = :trip_id"
            params["trip_id"] = trip_id
        if from_time:
            where += " AND (event_time IS NOT NULL AND event_time >= :from_time OR created_at IS NOT NULL AND created_at >= :from_time OR from_time IS NOT NULL AND from_time >= :from_time OR submitted_at IS NOT NULL AND submitted_at >= :from_time OR event_time IS NOT NULL AND event_time >= :from_time)"
            params["from_time"] = from_time
        if to_time:
            where += " AND (event_time IS NOT NULL AND event_time <= :to_time OR created_at IS NOT NULL AND created_at <= :to_time OR to_time IS NOT NULL AND to_time <= :to_time OR submitted_at IS NOT NULL AND submitted_at <= :to_time)"
            params["to_time"] = to_time

        sql = f"SELECT * FROM {target.table} WHERE {where} LIMIT 10"

        try:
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

        for row in rows:
            results.append(
                ScanResult(
                    reason_code=rule.reason_code,
                    table=target.table,
                    field=target.field,
                    record_id=str(row.get("id") or row.get(target.field) or driver_ref),
                    source_table=target.table,
                    query_window=query_window,
                    data_status="FOUND",
                    evidence_value={
                        k: (v.isoformat() if isinstance(v, datetime) else v)
                        for k, v in dict(row).items()
                        if k in rule.evidence_fields or k in ("id", target.field, "driver_ref", "trip_id")
                    },
                    note=f"Tìm thấy {target.table} ({target.field}={driver_ref})",
                )
            )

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
    "RULE_OTHER_UNKNOWN",
]
