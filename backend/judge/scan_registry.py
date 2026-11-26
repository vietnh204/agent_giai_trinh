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
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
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
    evidence_fields=("link_type", "link_strength", "shared_ip_count", "trips_together_count", "actual_distance_m", "txn_type", "amount", "counterpart_ref", "context_type", "area_name"),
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
    "app_event_log": ("client_time", None), "trip_offer": ("sent_at", None), "trip_event": ("event_created_at", None),
    "payment_transaction": ("created_at", None), "communication_log": ("started_at", None), "support_case": ("created_at", None),
    "delivery_order": ("event_time", None), "device_info": ("observed_at", None), "driver_gps_ping": ("created_at", None),
    "account_security_log": ("event_time", None), "trip_media": ("uploaded_at", None),
    "driver_status_log": ("from_time", "to_time"), "map_context": ("valid_from", "valid_to"),
    "account_link": ("last_seen", None), "depot_repair_order": ("check_in", "check_out"),
    "vehicle_registry": ("assignment_from", "assignment_to"),
}
# Bảng gọi tài xế/tài khoản bằng cột khác `driver_ref`.
_SUBJECT_ALIAS = {"vehicle_registry": "assigned_driver_ref", "account_link": "account_id"}


# Khóa tự nhiên để chuyên viên truy ngược bản ghi (ưu tiên hơn id tự tăng).
_NATURAL_KEYS = ("event_id", "offer_id", "txn_id", "support_case_id", "media_id", "ticket_id")


def _norm_time(v: Any) -> str | None:
    """Đưa mốc thời gian (ISO, có/không múi giờ) về định dạng chuỗi của SQLite để so sánh được."""
    if not v:
        return None
    dt = v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%d %H:%M:%S.%f")


VIOLATION_CATALOG: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[1] / "violation_catalog.json").read_text(encoding="utf-8")
)
# Catalog lẫn tên cột (created_at, sent...) và policy_config (chính sách dùng chung, RAG đã lo) → chỉ quét bảng dữ liệu thật.
_SCANNABLE_TABLES = set(_TIME_COLS) | {"trip_route", "trip_fare"}


def rule_for_violation(violation_type: str | None) -> ScanRule | None:
    """Rule quét hợp các bảng của mọi lý do giải trình thuộc loại vi phạm (theo violation_catalog.json)."""
    entry = VIOLATION_CATALOG.get(violation_type or "")
    if not entry:
        return None
    tables = dict.fromkeys(t for r in entry["reasons"] for t in r["tables"] if t in _SCANNABLE_TABLES)
    return ScanRule(
        reason_code=violation_type,
        group=entry["name"],
        description="Quét các bảng đối chiếu cho mọi lý do giải trình chuẩn của loại vi phạm.",
        targets=tuple(ScanTarget(t, "driver_ref") for t in tables),
    )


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

        # Table/column names come from this module's constants and the live schema (not user input),
        # so concatenation is safe; values are always bound parameters.
        try:
            from sqlalchemy import inspect

            cols = {c["name"] for c in inspect(sess.get_bind()).get_columns(target.table)}
            if not cols:
                raise LookupError(f"bảng {target.table} không tồn tại")
            subject = target.field if target.field in cols else _SUBJECT_ALIAS.get(target.table)
            where, params = [], {}
            if subject in cols:  # bảng không gắn với tài xế (vd. map_context) chỉ lọc theo cửa sổ thời gian
                where.append(f"{subject} = :driver_ref")
                params["driver_ref"] = driver_ref
            if trip_id and "trip_id" in cols:  # dòng không gắn chuyến (NULL) là dữ liệu cấp tài xế, vẫn nằm trong cửa sổ
                where.append("(trip_id = :trip_id OR trip_id IS NULL)")
                params["trip_id"] = trip_id
            start_col, end_col = _TIME_COLS.get(target.table, (None, None))
            if start_col in cols:
                lo, hi = _norm_time(from_time), _norm_time(to_time)
                if end_col:  # bản ghi có khoảng hiệu lực: lấy phần giao với cửa sổ
                    if hi:
                        where.append(f"{start_col} <= :to_time")
                    if lo:
                        where.append(f"({end_col} IS NULL OR {end_col} >= :from_time)")
                else:
                    if hi:
                        where.append(f"{start_col} <= :to_time")
                    if lo:
                        where.append(f"{start_col} >= :from_time")
                params.update({k: v for k, v in (("from_time", lo), ("to_time", hi)) if v})
            order = f" ORDER BY {start_col}" if start_col in cols else ""
            sql = f"SELECT * FROM {target.table}{' WHERE ' + ' AND '.join(where) if where else ''}{order} LIMIT 10"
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

        for row in rows:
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
                    evidence_value={
                        k: (v.isoformat() if isinstance(v, datetime) else v)
                        for k, v in dict(row).items()
                        if v is not None and k != "id"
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
    "rule_for_violation",
    "VIOLATION_CATALOG",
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
