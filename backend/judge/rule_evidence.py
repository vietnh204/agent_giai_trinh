"""Trích xuất và chuẩn hóa dữ liệu DB được đối chiếu với rule base cho màn hình chuyên viên."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Mapping

from sqlalchemy import inspect, text

from backend.db import session_scope
from backend.judge.rule_base import _SECTIONS, _load as _load_rules
from backend.judge.scan_registry import (
    _NATURAL_KEYS,
    _SCANNABLE_TABLES,
    _SUBJECT_ALIAS,
    _TIME_COLS,
    _build_time_filter,
    _filter_map_context_rows,
    _haversine_km,
    _norm_time,
    _parse_utc_naive,
    _row_to_evidence,
    get_scan_plan,
    violation_entry,
)

# Giới hạn rộng hơn prompt VLM vì chuyên viên cần thấy toàn bộ bản ghi đối chiếu trong khung giờ.
_UI_TABLE_LIMITS = {"driver_gps_ping": 200, "map_context": 50}
_UI_DEFAULT_LIMIT = 100

_TABLE_LABELS: dict[str, str] = {
    "trip_route": "Chuyến & Lộ trình",
    "account_link": "Liên kết tài khoản",
    "payment_transaction": "Giao dịch thanh toán",
    "trip_offer": "Lời mời chuyến",
    "trip_event": "Sự kiện chuyến",
    "driver_gps_ping": "Nhật ký GPS",
    "device_info": "Thiết bị",
    "driver_status_log": "Trạng thái tài xế",
    "app_event_log": "Nhật ký ứng dụng",
    "platform_incident": "Sự cố toàn nền tảng",
    "communication_log": "Liên lạc khách / tài xế",
    "support_case": "Hồ sơ hỗ trợ / khiếu nại",
    "trip_fare": "Giá cước & hóa đơn",
    "delivery_order": "Đơn giao hàng",
    "cod_settlement": "Đối soát COD",
    "driver_incentive_progress": "Tiến độ thưởng",
    "depot_repair_order": "Phiếu sửa chữa / xưởng",
    "vehicle_telemetry": "Dữ liệu hành trình xe",
    "vehicle_door_sensor": "Cảm biến cửa xe",
    "cabin_occupancy_sensor": "Cảm biến khoang khách",
    "trip_media": "Ảnh / video chuyến",
    "map_context": "Bối cảnh bản đồ",
}

_TABLE_PRIORITY: tuple[str, ...] = (
    "trip_route",
    "account_link",
    "payment_transaction",
    "driver_incentive_progress",
    "cod_settlement",
    "trip_offer",
    "trip_event",
    "trip_fare",
    "delivery_order",
    "communication_log",
    "support_case",
    "driver_gps_ping",
    "device_info",
    "driver_status_log",
    "app_event_log",
    "depot_repair_order",
    "vehicle_telemetry",
    "vehicle_door_sensor",
    "cabin_occupancy_sensor",
    "trip_media",
    "map_context",
)

_ENUM_VI: dict[str, str] = {
    "REPEAT_PAIR": "Cặp lặp lại",
    "SHARED_DEVICE": "Dùng chung thiết bị",
    "SHARED_PAYMENT": "Dùng chung thanh toán",
    "SHARED_IP": "Dùng chung IP",
    "CIRCULAR_CASHFLOW": "Dòng tiền quay vòng",
    "REFERRAL": "Giới thiệu",
    "LOW": "Thấp",
    "MEDIUM": "Trung bình",
    "HIGH": "Cao",
    "CUSTOMER": "Khách hàng",
    "MERCHANT": "Đối tác/Cửa hàng",
    "TRIP_PAYMENT": "Thanh toán chuyến",
    "COD_REMITTANCE": "Nộp tiền COD",
    "REFUND": "Hoàn tiền",
    "BONUS": "Thưởng",
    "PROMO_DISCOUNT": "Khuyến mãi",
    "FEE_ADJUSTMENT": "Điều chỉnh phí",
    "SETTLED": "Đã quyết toán",
    "PAID": "Đã thanh toán",
    "PENDING": "Đang chờ",
    "FAILED": "Thất bại",
    "REFUNDED": "Đã hoàn tiền",
    "PENDING_RECONCILIATION": "Chờ đối soát",
    "SHORTFALL": "Thiếu hụt",
    "DISPUTED": "Đang tranh chấp",
    "OVERDUE_UNREMITTED": "Quá hạn chưa nộp",
    "WAIVED_DIRECT_PAY": "Miễn thu (khách chuyển thẳng)",
    "REMITTED": "Đã nộp",
    "WALLET": "Ví điện tử",
    "CASH": "Tiền mặt",
    "CARD": "Thẻ",
    "BANK_TRANSFER": "Chuyển khoản",
    "ACCEPT": "Nhận",
    "REJECT": "Từ chối",
    "TIMEOUT": "Hết giờ",
    "EXPIRED": "Hết hạn",
    "COMPLETED": "Hoàn thành",
    "CANCELLED": "Đã hủy",
    "CANCEL": "Hủy chuyến",
    "START": "Bắt đầu chuyến",
    "PICKUP": "Đón khách",
    "COMPLETE": "Hoàn thành chuyến",
    "DESTINATION_CHANGED": "Đổi điểm đến",
    "CUSTOMER_DESTINATION_CHANGE_CONFIRMED": "Khách xác nhận đổi điểm",
    "SYSTEM_VERIFIED": "Hệ thống xác minh",
    "DRIVER_ASSERTED": "Tài xế tự khai",
    "UNVERIFIED": "Chưa xác minh",
    "DRIVER": "Tài xế",
    "CUSTOMER": "Khách",
    "SYSTEM": "Hệ thống",
    "CALL": "Cuộc gọi",
    "CHAT": "Tin nhắn",
    "IN": "Đến",
    "OUT": "Đi",
    "COMPLAINT": "Khiếu nại",
    "FEEDBACK": "Phản hồi",
    "SYSTEM_REVIEW": "Hệ thống rà soát",
    "VEHICLE_BREAKDOWN": "Sự cố xe",
    "INCIDENT": "Sự cố",
    "ESCALATED": "Đã chuyển xử lý",
    "CLOSED": "Đã đóng",
    "CONFIRMED": "Đã xác nhận",
    "AREA_PROFILE": "Đặc thù khu vực",
    "ACCESS_NOTE": "Ghi chú lối vào",
    "CHARGING_STATION": "Trạm sạc",
    "GPS_QUALITY_ZONE": "Vùng GPS kém",
    "RESTRICTION": "Hạn chế lưu thông",
    "ROAD_CLOSURE": "Đóng đường",
    "CONSTRUCTION": "Thi công",
    "TRAFFIC_JAM": "Ùn tắc giao thông",
    "SPEED_ZONE": "Vùng giới hạn tốc độ",
    "TUNNEL": "Hầm",
    "RESIDENTIAL": "Khu dân cư",
    "QUEUE_ZONE": "Khu chờ khách",
    "LOW": "Thấp",
    "MEDIUM": "Trung bình",
    "HIGH": "Cao",
    "ACTIVE_IN_WINDOW": "Đang hiệu lực",
    "EXPIRED_BEFORE_TRIP": "Hết hạn trước chuyến",
    "NOT_YET_VALID": "Chưa có hiệu lực",
    "ACHIEVED": "Đạt mốc",
    "OPEN": "Mở",
    "CLOSE": "Đóng",
    "REAR_LEFT": "Cửa sau trái",
    "REAR_RIGHT": "Cửa sau phải",
    "FRONT_LEFT": "Cửa trước trái",
    "FRONT_RIGHT": "Cửa trước phải",
    "GPS_SIGNAL_LOSS_CONFIRMED": "Xác nhận mất tín hiệu GPS",
    "ALWAYS": "Luôn cho phép",
    "WHILE_IN_USE": "Chỉ khi dùng app",
    "DENIED": "Từ chối",
    "DELIVERED": "Đã giao hàng",
    "PICKED_UP": "Đã lấy hàng",
    "ACCESSIBILITY_SERVICE_ENABLED": "Bật dịch vụ trợ năng",
    "APP_CRASH": "Ứng dụng bị thoát đột ngột",
    "NETWORK_LOST": "Mất kết nối mạng",
    "SYNC": "Đồng bộ dữ liệu",
    "OFFLINE": "Ngoại tuyến",
    "ONLINE": "Trực tuyến",
    "ON_TRIP": "Đang chạy chuyến",
    "BUSY": "Đang bận",
    "IDLE": "Đang rảnh",
    "AUTO_ACCEPT_FEATURE_ENABLED": "Bật tự động nhận chuyến",
    "API_TIMEOUT": "Hết thời gian phản hồi API",
    "DUPLICATE_ACTION": "Thao tác bị ghi nhận trùng",
    "CONFIRMED_DIRECT_TRANSFER": "Xác nhận đã chuyển khoản trực tiếp",
    "RECEIVED_AND_PAID_CASH": "Đã nhận hàng và trả tiền mặt",
    "VERIFIED": "Đã xác minh",
}

_STRIP_RECORD_KEYS = frozenset({"id", "actual_polyline", "polygon_geojson"})


def _vi(val: Any) -> str:
    if val is None or val == "":
        return "—"
    return _ENUM_VI.get(str(val), str(val))


def _fmt_dt(v: Any) -> str:
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?", str(v or ""))
    if not m:
        return str(v or "—")
    sec = f":{m[6]}" if m[6] and m[6] != "00" else ""
    return f"{m[3]}/{m[2]} {m[4]}:{m[5]}{sec}"


def _fmt_hhmm(v: Any) -> str:
    m = re.match(r"^\d{4}-\d{2}-\d{2}[ T](\d{2}):(\d{2})(?::(\d{2}))?", str(v or ""))
    if not m:
        return str(v or "—")
    sec = f":{m[3]}" if m[3] and m[3] != "00" else ""
    return f"{m[1]}:{m[2]}{sec}"


def _fmt_window(lo: Any, hi: Any) -> str:
    a = re.match(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})", str(lo or ""))
    b = re.match(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})", str(hi or ""))
    if not a and not b:
        return ""
    if a and b:
        same_day = (a[1], a[2], a[3]) == (b[1], b[2], b[3])
        if same_day:
            return f"{a[4]}:{a[5]} – {b[4]}:{b[5]} · {a[3]}/{a[2]}/{a[1]}"
        return f"{a[3]}/{a[2]} {a[4]}:{a[5]} – {b[3]}/{b[2]} {b[4]}:{b[5]}"
    return _fmt_dt(lo or hi)


def _fmt_dist(m: Any) -> str:
    if m is None or m == "":
        return "chưa rõ quãng đường"
    val = float(m)
    if val < 1000:
        return f"{round(val)} m"
    km = val / 1000.0
    if abs(km - round(km)) < 1e-6:
        return f"{int(round(km))} km"
    return f"{km:.1f}".replace(".", ",") + " km"


def _fmt_dur(sec: Any) -> str:
    if sec is None or sec == "":
        return "—"
    s = float(sec)
    if s < 60:
        return f"{round(s)} giây"
    mins = round(s / 60)
    if mins < 60:
        return f"{mins} phút"
    h, r = divmod(mins, 60)
    return f"{h} giờ {r} phút" if r else f"{h} giờ"


def _fmt_money(amount: Any, currency: str = "VND") -> str:
    if amount is None or amount == "":
        return "—"
    n = float(amount)
    formatted = f"{round(n):,}".replace(",", ".")
    return f"{formatted} ₫" if currency == "VND" else f"{formatted} {currency}"


def _parse_json(val: Any) -> Any:
    if val is None or val == "":
        return None
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(str(val))
    except (TypeError, ValueError):
        return None


def _in_clause(col: str, values: list[str], prefix: str) -> tuple[str, dict[str, Any]]:
    params = {f"{prefix}_{i}": v for i, v in enumerate(values)}
    placeholders = ", ".join(f":{k}" for k in params)
    return f"{col} IN ({placeholders})", params


def rule_tables_for_violation(violation_type: str | None, flag_reason: str = "") -> list[str]:
    """Lấy toàn bộ bảng cần quét từ catalog + các bảng được nhắc trong rule base của loại vi phạm."""
    ordered: list[str] = []

    def _add(tbl: str) -> None:
        if tbl in _SCANNABLE_TABLES and tbl not in ordered:
            ordered.append(tbl)

    entry = violation_entry(violation_type)
    if entry:
        for reason in entry.get("reasons", []):
            for tbl in reason.get("tables", []):
                _add(tbl)

    if violation_type and violation_type != "COMMON" and re.fullmatch(r"[A-Z_]+", violation_type):
        rule_data = _load_rules(violation_type)
        all_rule_text = "\n".join(text for items in rule_data.values() for text in items)
        for tbl in _TABLE_PRIORITY:
            if re.search(rf"\b{re.escape(tbl)}\b", all_rule_text):
                _add(tbl)

    if not ordered and flag_reason:
        from backend.judge.adapter import JudgeAdapter

        plan = get_scan_plan(JudgeAdapter._classify_reason_code(flag_reason))
        if plan:
            for target in plan.targets:
                _add(target.table)

    if not ordered:
        for tbl in ("trip_route", "trip_event", "driver_gps_ping"):
            _add(tbl)

    priority = {tbl: idx for idx, tbl in enumerate(_TABLE_PRIORITY)}
    ordered.sort(key=lambda tbl: priority.get(tbl, 999))
    return ordered


def rule_clauses_for_violation(violation_type: str | None) -> list[dict[str, str]]:
    """Trả về danh sách quy tắc (mã, kết luận, nội dung) của loại vi phạm để chuyên viên đối chiếu."""
    if not violation_type or violation_type == "COMMON" or not re.fullmatch(r"[A-Z_]+", violation_type):
        return []
    data = _load_rules(violation_type)
    clauses: list[dict[str, str]] = []
    for key, tag, label in _SECTIONS:
        for idx, text_val in enumerate(data.get(key, []), 1):
            clauses.append({
                "code": f"{violation_type}:{tag}{idx}",
                "outcome": label,
                "text": text_val,
            })
    return clauses


def _resolve_driver_label(sess, driver_ref: str) -> str:
    if not driver_ref:
        return "Tài xế"
    try:
        cols = {c["name"] for c in inspect(sess.connection()).get_columns("users")}
        if "display_name" in cols:
            row = sess.execute(
                text("SELECT display_name FROM users WHERE user_ref = :ref"),
                {"ref": driver_ref},
            ).first()
            if row and row[0]:
                name = str(row[0]).strip()
                return name if name.lower().startswith("tài xế ") else f"Tài xế {name}"
    except Exception:
        pass
    return f"Tài xế {driver_ref}"


def _resolve_trips_and_orders(
    sess,
    case: Mapping[str, Any],
    from_time: Any,
    to_time: Any,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Tìm toàn bộ chuyến (trips) và order_id liên quan đến hồ sơ hoặc nằm trong khung giờ vi phạm."""
    driver_ref = str(case.get("driver_ref") or "")
    case_id = str(case.get("case_id") or "")
    seed_trips: list[str] = []
    seed_orders: list[str] = []

    if case.get("trip_id"):
        seed_trips.append(str(case["trip_id"]))
    if case.get("order_id"):
        seed_orders.append(str(case["order_id"]))

    inspector = inspect(sess.connection())
    if case_id and inspector.has_table("case_trips"):
        ct_rows = sess.execute(
            text("SELECT trip_id, order_id FROM case_trips WHERE case_id = :cid"),
            {"cid": case_id},
        ).mappings().all()
        for r in ct_rows:
            if r.get("trip_id") and str(r["trip_id"]) not in seed_trips:
                seed_trips.append(str(r["trip_id"]))
            if r.get("order_id") and str(r["order_id"]) not in seed_orders:
                seed_orders.append(str(r["order_id"]))

    trip_rows: list[dict[str, Any]] = []
    if inspector.has_table("trips"):
        lo = _norm_time(from_time)
        hi = _norm_time(to_time)
        clauses: list[str] = []
        params: dict[str, Any] = {}
        if seed_trips:
            in_sql, in_params = _in_clause("trip_id", seed_trips, "seed_tid")
            clauses.append(in_sql)
            params.update(in_params)
        if driver_ref and (lo or hi):
            win_parts = ["driver_ref = :driver_ref"]
            params["driver_ref"] = driver_ref
            if hi:
                win_parts.append("started_at <= :win_hi")
                params["win_hi"] = hi
            if lo:
                win_parts.append("(ended_at IS NULL OR ended_at >= :win_lo)")
                params["win_lo"] = lo
            clauses.append("(" + " AND ".join(win_parts) + ")")
        if clauses:
            sql = f"SELECT * FROM trips WHERE {' OR '.join(clauses)} ORDER BY started_at ASC"
            trip_rows = [dict(r) for r in sess.execute(text(sql), params).mappings().all()]

    ordered_trips = list(seed_trips)
    for tr in trip_rows:
        tid = str(tr.get("trip_id") or "")
        if tid and tid not in ordered_trips:
            ordered_trips.append(tid)
    return trip_rows, ordered_trips, seed_orders


def _clean_record(row: Mapping[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if v is None or k in _STRIP_RECORD_KEYS:
            continue
        out[k] = str(v) if isinstance(v, datetime) else v
    return out


# ── Per-table Vietnamese formatters ─────────────────────────────────────────


def _format_trip_route(
    rows: list[dict[str, Any]],
    trip_rows: list[dict[str, Any]],
    driver_label: str,
    window_label: str,
) -> dict[str, Any] | None:
    by_trip: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for tr in trip_rows:
        tid = str(tr.get("trip_id") or "")
        if tid:
            by_trip[tid] = dict(tr)
            order.append(tid)
    for rr in rows:
        tid = str(rr.get("trip_id") or "")
        if not tid:
            continue
        if tid not in by_trip:
            by_trip[tid] = {}
            order.append(tid)
        by_trip[tid].update(rr)

    if not order:
        return None

    merged = [by_trip[tid] for tid in order]
    distances: list[str] = []
    lines: list[str] = []
    records: list[dict[str, Any]] = []

    for item in merged:
        tid = str(item.get("trip_id") or "—")
        dist_str = _fmt_dist(item.get("actual_distance_m"))
        distances.append(dist_str)
        dur_str = _fmt_dur(item.get("actual_duration_sec")) if item.get("actual_duration_sec") is not None else None
        start_s = _fmt_hhmm(item.get("started_at")) if item.get("started_at") else None
        end_s = _fmt_hhmm(item.get("ended_at")) if item.get("ended_at") else None
        time_span = f"{start_s} – {end_s}" if start_s and end_s else (start_s or "")

        parts = [f"Chuyến {tid}"]
        if time_span:
            parts[0] += f" ({time_span})"
        parts.append(f"quãng đường {dist_str}")
        if dur_str:
            parts.append(f"thời lượng {dur_str}")
        if item.get("status"):
            parts.append(_vi(item["status"]))

        dev = _parse_json(item.get("deviation_metrics_json"))
        if isinstance(dev, dict):
            dev_parts = []
            if dev.get("distance_diff_pct") is not None:
                dev_parts.append(f"lệch quãng đường {float(dev['distance_diff_pct']):g}%")
            if dev.get("duration_diff_pct") is not None:
                dev_parts.append(f"lệch thời gian {float(dev['duration_diff_pct']):g}%")
            if dev.get("detour_segments"):
                dev_parts.append(f"{dev['detour_segments']} đoạn đi vòng")
            if dev_parts:
                parts.append(", ".join(dev_parts))

        alts = _parse_json(item.get("alternative_routes_json"))
        if isinstance(alts, list) and alts:
            alt_desc = "; ".join(
                " · ".join(
                    p
                    for p in (
                        str(a.get("name") or ""),
                        _fmt_dist(a.get("distance_m")) if a.get("distance_m") is not None else "",
                        _fmt_dur(a.get("duration_sec")) if a.get("duration_sec") is not None else "",
                    )
                    if p
                )
                for a in alts
                if isinstance(a, dict)
            )
            if alt_desc:
                parts.append(f"tuyến chuẩn: {alt_desc}")

        p_lat, p_lon = item.get("planned_dropoff_lat"), item.get("planned_dropoff_lon")
        r_lat, r_lon = item.get("recorded_dropoff_lat"), item.get("recorded_dropoff_lon")
        if None not in (p_lat, p_lon, r_lat, r_lon):
            drop_km = _haversine_km(float(p_lat), float(p_lon), float(r_lat), float(r_lon))
            if drop_km >= 0.05:
                parts.append(f"lệch điểm trả {_fmt_dist(drop_km * 1000)}")

        lines.append(" · ".join(parts))
        records.append(_clean_record(item))

    if len(merged) > 1:
        win_text = f" trong khoảng {window_label}" if window_label else ""
        summary = f"{driver_label} có {len(merged)} cuốc{win_text}, độ dài các cuốc: {', '.join(distances)}."
    else:
        one = merged[0]
        tid = one.get("trip_id") or "—"
        t_win = ""
        if one.get("started_at") or one.get("ended_at"):
            s = _fmt_hhmm(one.get("started_at")) if one.get("started_at") else "?"
            e = _fmt_hhmm(one.get("ended_at")) if one.get("ended_at") else "?"
            t_win = f" ({s} – {e})"
        elif window_label:
            t_win = f" (khung {window_label})"
        summary = f"{driver_label} có 1 cuốc {tid}{t_win}: độ dài {distances[0]}"
        if one.get("actual_duration_sec") is not None:
            summary += f", thời lượng {_fmt_dur(one['actual_duration_sec'])}"
        summary += "."

    return {
        "table": "trip_route",
        "label": _TABLE_LABELS["trip_route"],
        "count": len(merged),
        "summary": summary,
        "lines": lines,
        "records": records,
    }


def _format_account_link(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        devices = _parse_json(r.get("shared_device_ids_json"))
        dev_cnt = len(devices) if isinstance(devices, list) else 0
        risk = _vi(r.get("risk_level")) if r.get("risk_level") else "—"
        role = _vi(r.get("related_account_role")) if r.get("related_account_role") else "—"
        trips_total = r.get("trips_together_count")
        trips_30d = r.get("trips_together_30d")
        trip_str = f"{trips_total} chuyến chung" if trips_total is not None else "—"
        if trips_30d is not None:
            trip_str += f" ({trips_30d} chuyến/30 ngày)"
        if r.get("repeat_trip_ratio"):
            trip_str += f" · tỷ lệ lặp {round(float(r['repeat_trip_ratio']) * 100, 1)}%"
        parts = [
            f"Liên kết với {r.get('related_account_id', '—')} ({role}): {_vi(r.get('link_type'))} (rủi ro {risk})",
            trip_str,
            f"chung IP: {r.get('shared_ip_count', 0)}, thiết bị: {dev_cnt}, thẻ: {r.get('shared_instrument_count', 0)}",
        ]
        if r.get("merchant_orders_count"):
            parts.append(f"đơn cửa hàng: {r['merchant_orders_count']}")
        if r.get("circular_transfer_count"):
            parts.append(f"quay vòng tiền: {r['circular_transfer_count']}")
        if r.get("first_seen") or r.get("last_seen"):
            parts.append(f"từ {_fmt_dt(r.get('first_seen'))} đến {_fmt_dt(r.get('last_seen'))}")
        lines.append(" · ".join(parts))

    first = rows[0]
    if len(rows) == 1:
        summary = lines[0]
    else:
        summary = f"Phát hiện {len(rows)} liên kết tài khoản (gần nhất: {first.get('related_account_id', '—')}, {_vi(first.get('link_type'))})."
    return {
        "table": "account_link",
        "label": _TABLE_LABELS["account_link"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_payment_transaction(rows: list[dict[str, Any]], violation_type: str | None) -> dict[str, Any]:
    lines: list[str] = []
    has_return_flow = False
    for r in rows:
        txn_type = str(r.get("txn_type") or "")
        if txn_type in ("TRANSFER_IN", "REFUND"):
            has_return_flow = True
        cur = str(r.get("currency") or "VND")
        parts = [
            f"{_fmt_dt(r.get('created_at'))}: {_vi(txn_type)} {_fmt_money(r.get('amount'), cur)}",
            f"phương thức {_vi(r.get('method'))}",
            _vi(r.get("status")),
        ]
        if r.get("counterpart_ref"):
            parts.append(f"người nhận {r['counterpart_ref']}")
        if r.get("ref_trip_id"):
            parts.append(f"chuyến {r['ref_trip_id']}")
        if r.get("refund_reason"):
            parts.append(f"lý do hoàn: {r['refund_reason']}")
        if r.get("gateway_error_code"):
            parts.append(f"mã lỗi cổng: {r['gateway_error_code']}")
        lines.append(" · ".join(parts))

    total_amt = sum(float(r.get("amount") or 0) for r in rows)
    summary = f"{len(rows)} giao dịch (tổng {_fmt_money(total_amt)}): {_vi(rows[0].get('txn_type'))} qua {_vi(rows[0].get('method'))} ({_vi(rows[0].get('status'))})"
    if violation_type in ("FAKE_TRIP", "COLLUSION") and not has_return_flow:
        summary += "; chưa ghi nhận tiền hoàn/chuyển ngược lại tài khoản liên kết."
    return {
        "table": "payment_transaction",
        "label": _TABLE_LABELS["payment_transaction"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_trip_offer(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    rts: list[int] = []
    lines: list[str] = []
    for r in rows:
        resp = str(r.get("response") or "UNKNOWN")
        counts[resp] = counts.get(resp, 0) + 1
        rt = r.get("response_time_ms")
        if rt is not None:
            rts.append(int(rt))
        parts = [
            f"{_fmt_dt(r.get('sent_at'))}: {_vi(resp)}",
            f"phản hồi {rt} ms" if rt is not None else "chưa phản hồi",
        ]
        if r.get("price") is not None:
            parts.append(f"cước {_fmt_money(r['price'])}")
        if r.get("distance_to_pickup_m") is not None:
            parts.append(f"cách điểm đón {_fmt_dist(r['distance_to_pickup_m'])}")
        if r.get("service_type"):
            parts.append(str(r["service_type"]))
        lines.append(" · ".join(parts))

    breakdown = ", ".join(f"{cnt} {_vi(k).lower()}" for k, cnt in counts.items())
    summary = f"{len(rows)} lời mời chuyến ({breakdown})"
    if rts:
        lo_rt, hi_rt = min(rts), max(rts)
        spread = hi_rt - lo_rt
        rt_list = ", ".join(f"{x} ms" for x in rts)
        span_txt = f"{lo_rt} ms" if lo_rt == hi_rt else f"{lo_rt}–{hi_rt} ms"
        summary += f"; thời gian phản hồi: {span_txt} (chênh {spread} ms: {rt_list})."
    return {
        "table": "trip_offer",
        "label": _TABLE_LABELS["trip_offer"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_trip_event(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    labels: list[str] = []
    for r in rows:
        etype = _vi(r.get("event_type"))
        labels.append(etype)
        parts = [
            f"{_fmt_dt(r.get('event_created_at'))}: {etype}",
            f"bởi {_vi(r.get('actor'))}",
            _vi(r.get("verification")),
        ]
        if r.get("trip_id"):
            parts.append(f"chuyến {r['trip_id']}")
        if r.get("customer_ref"):
            parts.append(f"khách {r['customer_ref']}")
        if r.get("cancel_by"):
            parts.append(f"hủy bởi {_vi(r['cancel_by'])}")
        if r.get("cancel_reason_code"):
            parts.append(f"mã lý do {r['cancel_reason_code']}")
        if r.get("wait_duration_sec") is not None:
            parts.append(f"chờ {_fmt_dur(r['wait_duration_sec'])}")
        c_dt = _parse_utc_naive(r.get("event_created_at"))
        r_dt = _parse_utc_naive(r.get("event_received_at"))
        if c_dt and r_dt:
            delay = round((r_dt - c_dt).total_seconds())
            if delay >= 30:
                parts.append(f"độ trễ đồng bộ {_fmt_dur(delay)}")
        lines.append(" · ".join(parts))

    unique_labels = list(dict.fromkeys(labels))
    summary = f"{len(rows)} sự kiện chuyến: {', '.join(unique_labels[:5])}"
    if len(unique_labels) > 5:
        summary += f" (+{len(unique_labels) - 5} loại khác)"
    return {
        "table": "trip_event",
        "label": _TABLE_LABELS["trip_event"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_gps_ping(rows: list[dict[str, Any]]) -> dict[str, Any]:
    speeds: list[float] = []
    mock_count = 0
    non_gps_providers: set[str] = set()
    lines: list[str] = []

    for r in rows:
        spd = r.get("speed_kmh") if r.get("speed_kmh") is not None else r.get("speed")
        if spd is not None:
            speeds.append(float(spd))
        if r.get("is_mock_flag"):
            mock_count += 1
        prov = r.get("provider")
        if prov and prov != "GPS":
            non_gps_providers.add(str(prov))

        flags: list[str] = []
        if r.get("is_mock_flag"):
            flags.append("cờ giả lập vị trí")
        if prov and prov != "GPS":
            flags.append(f"nguồn {prov}")

        lat = f"{float(r['lat']):.5f}" if r.get("lat") is not None else "—"
        lon = f"{float(r['lon']):.5f}" if r.get("lon") is not None else "—"
        spd_txt = "đứng yên" if spd == 0 else (f"{spd:g} km/h" if spd is not None else "—")
        parts = [f"{_fmt_dt(r.get('created_at'))}: ({lat}, {lon})", f"tốc độ {spd_txt}"]
        if flags:
            parts.append("⚠ " + ", ".join(flags))
        lines.append(" · ".join(parts))

    summary_parts = [f"{len(rows)} điểm GPS"]
    if speeds:
        lo_s, hi_s = min(speeds), max(speeds)
        summary_parts.append(f"tốc độ {lo_s:g}–{hi_s:g} km/h" if lo_s != hi_s else f"tốc độ {lo_s:g} km/h")
    if mock_count:
        summary_parts.append(f"{mock_count} điểm có cờ giả lập")
    if non_gps_providers:
        summary_parts.append(f"nguồn khác GPS: {', '.join(sorted(non_gps_providers))}")

    return {
        "table": "driver_gps_ping",
        "label": _TABLE_LABELS["driver_gps_ping"],
        "count": len(rows),
        "summary": " · ".join(summary_parts),
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_device_info(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [f"{_fmt_dt(r.get('observed_at'))}: {r.get('model', 'Thiết bị')} ({r.get('os_version', '—')})"]
        if r.get("battery_level") is not None:
            parts.append(f"pin {r['battery_level']}%")
        if r.get("power_saving_mode"):
            parts.append("bật tiết kiệm pin")
        if r.get("location_permission"):
            parts.append(f"quyền vị trí: {_vi(r['location_permission'])}")
        if r.get("network_type"):
            parts.append(f"mạng {r['network_type']}")
        if r.get("last_boot_at"):
            parts.append(f"khởi động lại lúc {_fmt_dt(r['last_boot_at'])}")
        if r.get("mock_location"):
            parts.append("⚠ bật giả lập vị trí (mock_location=1)")
        if r.get("rooted"):
            parts.append("⚠ máy đã root")
        if r.get("automation_flag"):
            parts.append("⚠ phát hiện tự động hóa (automation_flag=1)")
        if r.get("attestation_result"):
            parts.append(f"attestation: {r['attestation_result']}")
        lines.append(" · ".join(parts))
    return {
        "table": "device_info",
        "label": _TABLE_LABELS["device_info"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} bản ghi thiết bị · {lines[0]}",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_status_log(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [
            f"{_fmt_dt(r.get('from_time'))} – {_fmt_dt(r.get('to_time'))}: {_vi(r.get('status'))}",
            f"nguồn {_vi(r.get('status_source'))}",
        ]
        if r.get("heartbeat_gap_sec"):
            parts.append(f"mất heartbeat {_fmt_dur(r['heartbeat_gap_sec'])}")
        lines.append(" · ".join(parts))
    return {
        "table": "driver_status_log",
        "label": _TABLE_LABELS["driver_status_log"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} khoảng trạng thái: {', '.join(_vi(r.get('status')) for r in rows)}",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_app_event(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [f"{_fmt_dt(r.get('client_time'))}: {_vi(r.get('event_type'))}"]
        if r.get("server_time") and r["server_time"] != r.get("client_time"):
            parts.append(f"server nhận {_fmt_dt(r['server_time'])}")
        if r.get("error_code"):
            parts.append(f"mã lỗi {r['error_code']}")
        if r.get("api_latency_ms") is not None:
            parts.append(f"độ trễ {r['api_latency_ms']} ms")
        if r.get("network_type"):
            parts.append(f"mạng {_vi(r['network_type'])}")
        lines.append(" · ".join(parts))
    return {
        "table": "app_event_log",
        "label": _TABLE_LABELS["app_event_log"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} sự kiện app: {', '.join(_vi(r.get('event_type')) for r in rows[:4])}",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_communication(rows: list[dict[str, Any]]) -> dict[str, Any]:
    calls = sum(1 for r in rows if r.get("channel") == "CALL")
    chats = sum(1 for r in rows if r.get("channel") == "CHAT")
    lines: list[str] = []
    for r in rows:
        parts = [
            f"{_fmt_dt(r.get('started_at'))}: {_vi(r.get('channel'))} {_vi(r.get('direction')).lower()}",
            f"từ {_vi(r.get('sender_role'))}",
        ]
        if r.get("channel") == "CALL" and r.get("answered") is not None:
            parts.append("nghe máy" if r["answered"] else "không nghe máy")
        if r.get("duration_sec"):
            parts.append(_fmt_dur(r["duration_sec"]))
        if r.get("message_text"):
            parts.append(f"\"{r['message_text']}\"")
        lines.append(" · ".join(parts))
    summary = f"{len(rows)} lượt liên lạc ({calls} cuộc gọi, {chats} tin nhắn)."
    return {
        "table": "communication_log",
        "label": _TABLE_LABELS["communication_log"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_support_case(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [
            f"{_fmt_dt(r.get('created_at'))}: {_vi(r.get('case_type'))}",
            f"tạo bởi {_vi(r.get('created_by'))}",
            _vi(r.get("status")),
        ]
        if r.get("outcome"):
            parts.append(f"kết quả: {_vi(r['outcome'])}")
        if r.get("summary"):
            parts.append(str(r["summary"]))
        if r.get("handler_note"):
            parts.append(f"ghi chú: {r['handler_note']}")
        lines.append(" · ".join(parts))
    return {
        "table": "support_case",
        "label": _TABLE_LABELS["support_case"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} hồ sơ hỗ trợ / khiếu nại.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_trip_fare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        cur = str(r.get("currency") or "VND")
        quoted = r.get("quoted_fare")
        final = r.get("final_fare")
        parts = [
            f"Chuyến {r.get('trip_id', '—')}: báo giá {_fmt_money(quoted, cur)} → thu {_fmt_money(final, cur)}",
            f"thanh toán {_vi(r.get('payment_method'))}",
        ]
        if quoted is not None and final is not None and float(final) != float(quoted):
            diff = float(final) - float(quoted)
            sign = "+" if diff > 0 else ""
            parts.append(f"chênh {sign}{_fmt_money(diff, cur)}")
        if r.get("receipt_id"):
            parts.append(f"biên lai {r['receipt_id']}")
        adj = _parse_json(r.get("adjustments_json"))
        if adj:
            parts.append(f"điều chỉnh: {json.dumps(adj, ensure_ascii=False)}")
        lines.append(" · ".join(parts))
    return {
        "table": "trip_fare",
        "label": _TABLE_LABELS["trip_fare"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} bảng giá cước.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_delivery_order(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [f"{_fmt_dt(r.get('event_time'))}: đơn {r.get('order_id', '—')} · {_vi(r.get('event_type'))}"]
        if r.get("address_original"):
            parts.append(f"địa chỉ gốc: {r['address_original']}")
        if r.get("address_changed"):
            parts.append(f"đổi sang: {r['address_changed']}")
        if r.get("otp_result"):
            parts.append(f"OTP: {_vi(r['otp_result'])}")
        if r.get("receiver_confirmation"):
            parts.append(f"xác nhận nhận hàng: {_vi(r['receiver_confirmation'])}")
        if r.get("package_scan_result"):
            parts.append(f"kiểm gói: {r['package_scan_result']}")
        if r.get("cod_amount") is not None:
            parts.append(f"COD {_fmt_money(r['cod_amount'])}")
        if r.get("refund_status"):
            parts.append(f"hoàn tiền: {r['refund_status']}")
        if r.get("merchant_complaint_ref"):
            parts.append(f"khiếu nại shop: {r['merchant_complaint_ref']}")
        lines.append(" · ".join(parts))
    return {
        "table": "delivery_order",
        "label": _TABLE_LABELS["delivery_order"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} bản ghi đơn giao hàng.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_cod_settlement(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [
            f"Đơn {r.get('order_id', '—')}: phải thu {_fmt_money(r.get('cod_expected_amount'))}",
            f"đã thu {_fmt_money(r.get('cod_collected_amount'))}",
            f"đã nộp {_fmt_money(r.get('cod_remitted_amount'))}",
            _vi(r.get("remittance_status")),
        ]
        if r.get("collected_at"):
            parts.append(f"thu lúc {_fmt_dt(r['collected_at'])}")
        if r.get("due_at"):
            parts.append(f"hạn nộp {_fmt_dt(r['due_at'])}")
        lines.append(" · ".join(parts))
    return {
        "table": "cod_settlement",
        "label": _TABLE_LABELS["cod_settlement"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} bản ghi đối soát COD.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_incentive(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [
            f"{r.get('campaign_name') or r.get('campaign_id', 'Chương trình thưởng')}",
            f"khung {_fmt_dt(r.get('window_start'))} – {_fmt_dt(r.get('window_end'))}",
            f"hoàn thành {r.get('completed_trips', 0)}/{r.get('target_trips', 0)} chuyến",
            f"thưởng {_fmt_money(r.get('bonus_amount'))}",
            _vi(r.get("status")),
        ]
        if r.get("achieved_at"):
            parts.append(f"đạt mốc lúc {_fmt_dt(r['achieved_at'])}")
        lines.append(" · ".join(parts))
    return {
        "table": "driver_incentive_progress",
        "label": _TABLE_LABELS["driver_incentive_progress"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} chương trình thưởng.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_depot_repair(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        partner = "xưởng đối tác" if r.get("is_partner") else "xưởng ngoài"
        parts = [
            f"Phiếu {r.get('ticket_id', '—')} tại {r.get('depot_id', '—')} ({partner})",
            f"vào xưởng {_fmt_dt(r.get('check_in'))}",
        ]
        if r.get("check_out"):
            parts.append(f"ra {_fmt_dt(r['check_out'])}")
        if r.get("ticket_created_at"):
            parts.append(f"lập phiếu {_fmt_dt(r['ticket_created_at'])}")
        if r.get("cost") is not None:
            parts.append(f"chi phí {_fmt_money(r['cost'])}")
        if r.get("submitted_by"):
            parts.append(f"người lập {r['submitted_by']}")
        lines.append(" · ".join(parts))
    return {
        "table": "depot_repair_order",
        "label": _TABLE_LABELS["depot_repair_order"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} phiếu sửa chữa.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_vehicle_telemetry(rows: list[dict[str, Any]]) -> dict[str, Any]:
    speeds = [float(r["speed_kmh"]) for r in rows if r.get("speed_kmh") is not None]
    odos = [float(r["odometer_km"]) for r in rows if r.get("odometer_km") is not None]
    lines = [
        " · ".join(
            p
            for p in (
                f"{_fmt_dt(r.get('recorded_at'))}: xe {r.get('plate', '—')}",
                f"tốc độ {r['speed_kmh']} km/h" if r.get("speed_kmh") is not None else "",
                "bật máy" if r.get("ignition_on") else ("tắt máy" if r.get("ignition_on") == 0 else ""),
                f"công-tơ-mét {r['odometer_km']} km" if r.get("odometer_km") is not None else "",
            )
            if p
        )
        for r in rows
    ]
    summary = f"{len(rows)} bản ghi telemetry xe"
    if speeds:
        lo_sp, hi_sp = min(speeds), max(speeds)
        summary += f" (tốc độ {lo_sp:g} km/h)" if lo_sp == hi_sp else f" (tốc độ {lo_sp:g}–{hi_sp:g} km/h)"
    if len(odos) >= 2 and max(odos) > min(odos):
        summary += f" · quãng đường {max(odos) - min(odos):g} km"
    return {
        "table": "vehicle_telemetry",
        "label": _TABLE_LABELS["vehicle_telemetry"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_door_sensor(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines = [
        " · ".join(
            p
            for p in (
                f"{_fmt_dt(r.get('event_time'))}: {_vi(r.get('door_position'))} {_vi(r.get('action'))}",
                f"thời lượng {_fmt_dur(r['duration_sec'])}" if r.get("duration_sec") is not None else "",
                f"tốc độ xe {r['vehicle_speed_kmh']} km/h" if r.get("vehicle_speed_kmh") is not None else "",
            )
            if p
        )
        for r in rows
    ]
    return {
        "table": "vehicle_door_sensor",
        "label": _TABLE_LABELS["vehicle_door_sensor"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} sự kiện cảm biến cửa xe.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_cabin_sensor(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines = [
        " · ".join(
            p
            for p in (
                f"{_fmt_dt(r.get('observed_at'))}: {'có khách' if r.get('occupancy_detected') else 'không có khách'}",
                f"ước tính {r['passenger_count_est']} người" if r.get("passenger_count_est") is not None else "",
                "đèn trần bật" if r.get("dome_light_on") else "",
            )
            if p
        )
        for r in rows
    ]
    return {
        "table": "cabin_occupancy_sensor",
        "label": _TABLE_LABELS["cabin_occupancy_sensor"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} bản ghi cảm biến khoang khách.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_trip_media(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lines: list[str] = []
    for r in rows:
        parts = [f"{r.get('media_id', '—')}: {r.get('media_type', '—')} (tải bởi {_vi(r.get('uploaded_by'))})"]
        if r.get("uploaded_at"):
            parts.append(f"tải lên {_fmt_dt(r['uploaded_at'])}")
        if r.get("exif_time"):
            parts.append(f"EXIF {_fmt_dt(r['exif_time'])}")
        if r.get("edit_flag"):
            parts.append("⚠ có dấu hiệu chỉnh sửa")
        sim = _parse_json(r.get("similar_media_ids_json"))
        if isinstance(sim, list) and sim:
            parts.append(f"trùng/tương tự: {', '.join(str(x) for x in sim)}")
        lines.append(" · ".join(parts))
    return {
        "table": "trip_media",
        "label": _TABLE_LABELS["trip_media"],
        "count": len(rows),
        "summary": lines[0] if len(rows) == 1 else f"{len(rows)} tệp media chuyến.",
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_map_context(rows: list[dict[str, Any]]) -> dict[str, Any]:
    active_cnt = sum(1 for r in rows if r.get("validity_status") == "ACTIVE_IN_WINDOW")
    lines: list[str] = []
    for r in rows:
        parts = [
            f"{r.get('area_name', '—')} ({_vi(r.get('context_type'))})",
            f"mức {_vi(r.get('severity')).lower()}",
            _vi(r.get("validity_status")),
        ]
        if r.get("restriction_type"):
            parts.append(f"hạn chế: {r['restriction_type']}")
        if r.get("valid_from") or r.get("valid_to"):
            parts.append(f"hiệu lực {_fmt_dt(r.get('valid_from'))} – {_fmt_dt(r.get('valid_to'))}")
        if r.get("accessibility_note"):
            parts.append(str(r["accessibility_note"]))
        lines.append(" · ".join(parts))

    top_names = ", ".join(str(r.get("area_name") or "—") for r in rows[:2])
    extra = f" (+{len(rows) - 2} khu vực khác)" if len(rows) > 2 else ""
    summary = f"{len(rows)} khu vực bản đồ ({active_cnt} đang hiệu lực): {top_names}{extra}."
    return {
        "table": "map_context",
        "label": _TABLE_LABELS["map_context"],
        "count": len(rows),
        "summary": summary,
        "lines": lines,
        "records": [_clean_record(r) for r in rows],
    }


def _format_table_item(
    table: str,
    rows: list[dict[str, Any]],
    *,
    trip_rows: list[dict[str, Any]],
    driver_label: str,
    window_label: str,
    violation_type: str | None,
) -> dict[str, Any] | None:
    if table == "trip_route":
        return _format_trip_route(rows, trip_rows, driver_label, window_label)
    if not rows:
        return None
    if table == "account_link":
        return _format_account_link(rows)
    if table == "payment_transaction":
        return _format_payment_transaction(rows, violation_type)
    if table == "trip_offer":
        return _format_trip_offer(rows)
    if table == "trip_event":
        return _format_trip_event(rows)
    if table == "driver_gps_ping":
        return _format_gps_ping(rows)
    if table == "device_info":
        return _format_device_info(rows)
    if table == "driver_status_log":
        return _format_status_log(rows)
    if table == "app_event_log":
        return _format_app_event(rows)
    if table == "communication_log":
        return _format_communication(rows)
    if table == "support_case":
        return _format_support_case(rows)
    if table == "trip_fare":
        return _format_trip_fare(rows)
    if table == "delivery_order":
        return _format_delivery_order(rows)
    if table == "cod_settlement":
        return _format_cod_settlement(rows)
    if table == "driver_incentive_progress":
        return _format_incentive(rows)
    if table == "depot_repair_order":
        return _format_depot_repair(rows)
    if table == "vehicle_telemetry":
        return _format_vehicle_telemetry(rows)
    if table == "vehicle_door_sensor":
        return _format_door_sensor(rows)
    if table == "cabin_occupancy_sensor":
        return _format_cabin_sensor(rows)
    if table == "trip_media":
        return _format_trip_media(rows)
    if table == "map_context":
        return _format_map_context(rows)
    return {
        "table": table,
        "label": _TABLE_LABELS.get(table, table),
        "count": len(rows),
        "summary": f"{len(rows)} bản ghi trong {table}.",
        "lines": [json.dumps(_clean_record(r), ensure_ascii=False) for r in rows],
        "records": [_clean_record(r) for r in rows],
    }


def _query_table_rows(
    sess,
    table: str,
    *,
    driver_ref: str,
    trip_ids: list[str],
    order_ids: list[str],
    from_time: Any,
    to_time: Any,
) -> list[dict[str, Any]]:
    inspector = inspect(sess.connection())
    if not inspector.has_table(table):
        return []
    cols = {c["name"] for c in inspector.get_columns(table)}
    if not cols:
        return []

    where: list[str] = []
    params: dict[str, Any] = {}
    subject = "driver_ref" if "driver_ref" in cols else _SUBJECT_ALIAS.get(table)
    if subject and subject in cols and driver_ref:
        where.append(f"{subject} = :driver_ref")
        params["driver_ref"] = driver_ref

    if "trip_id" in cols and trip_ids:
        in_sql, in_params = _in_clause("trip_id", trip_ids, "tid")
        if table in ("trip_route", "trip_fare"):
            where.append(in_sql)
        else:
            where.append(f"({in_sql} OR trip_id IS NULL)")
        params.update(in_params)

    if "order_id" in cols and order_ids:
        in_sql, in_params = _in_clause("order_id", order_ids, "oid")
        where.append(f"({in_sql} OR order_id IS NULL)")
        params.update(in_params)

    time_where, time_params, order_sql = _build_time_filter(table, cols, from_time, to_time)
    where.extend(time_where)
    params.update(time_params)

    limit = _UI_TABLE_LIMITS.get(table, _UI_DEFAULT_LIMIT)
    sql = f"SELECT * FROM {table}{' WHERE ' + ' AND '.join(where) if where else ''}{order_sql} LIMIT {limit}"
    rows = [dict(r) for r in sess.execute(text(sql), params).mappings().all()]

    if table == "map_context" and rows:
        lo_dt = _parse_utc_naive(from_time)
        lo_norm = lo_dt.strftime("%Y-%m-%d %H:%M:%S.%f") if lo_dt else None
        hi_norm = _norm_time(to_time)
        rows = [
            _row_to_evidence(r, {"validity_status": status})
            for r, status in _filter_map_context_rows(rows, lo_dt, lo_norm, hi_norm)
        ]

    if table == "trip_media" and rows:
        seen = {str(r["media_id"]) for r in rows if r.get("media_id")}
        for row in list(rows):
            refs = _parse_json(row.get("similar_media_ids_json"))
            if not isinstance(refs, list):
                continue
            for mid in refs:
                mid_str = str(mid).strip() if mid else ""
                if not mid_str or mid_str in seen:
                    continue
                seen.add(mid_str)
                extra = sess.execute(
                    text("SELECT * FROM trip_media WHERE media_id = :mid"),
                    {"mid": mid_str},
                ).mappings().all()
                rows.extend(dict(er) for er in extra)

    return rows


def collect_rule_evidence(case: Mapping[str, Any], session=None) -> dict[str, Any]:
    """Trích xuất toàn bộ dữ liệu DB liên quan tới rule base cho màn hình chuyên viên."""
    violation_type = case.get("violation_type")
    flag_reason = str(case.get("flag_reason") or "")
    from_time = case.get("violation_from") or case.get("occurred_at")
    to_time = case.get("violation_to") or case.get("flagged_at")
    window_label = _fmt_window(from_time, to_time)
    entry = violation_entry(violation_type) if violation_type else None
    tables = rule_tables_for_violation(violation_type, flag_reason=flag_reason)

    def _collect(sess) -> dict[str, Any]:
        driver_ref = str(case.get("driver_ref") or "")
        driver_label = _resolve_driver_label(sess, driver_ref)
        trip_rows, trip_ids, order_ids = _resolve_trips_and_orders(sess, case, from_time, to_time)

        effective_tables = list(tables)
        if len(trip_rows) > 1 and "trip_route" not in effective_tables:
            effective_tables.insert(0, "trip_route")

        items: list[dict[str, Any]] = []
        empty_tables: list[dict[str, str]] = []

        for tbl in effective_tables:
            try:
                rows = _query_table_rows(
                    sess,
                    tbl,
                    driver_ref=driver_ref,
                    trip_ids=trip_ids,
                    order_ids=order_ids,
                    from_time=from_time,
                    to_time=to_time,
                )
                formatted = _format_table_item(
                    tbl,
                    rows,
                    trip_rows=trip_rows,
                    driver_label=driver_label,
                    window_label=window_label,
                    violation_type=violation_type,
                )
            except Exception:
                formatted = None
            if formatted:
                items.append(formatted)
            else:
                empty_tables.append({"table": tbl, "label": _TABLE_LABELS.get(tbl, tbl)})

        return {
            "violation_type": violation_type,
            "violation_name": entry["name"] if entry else None,
            "window": {
                "from_time": from_time,
                "to_time": to_time,
                "label": window_label,
            },
            "items": items,
            "empty_tables": empty_tables,
            "rules": rule_clauses_for_violation(violation_type),
        }

    if session is not None:
        return _collect(session)
    with session_scope() as sess:
        return _collect(sess)


__all__ = [
    "collect_rule_evidence",
    "rule_clauses_for_violation",
    "rule_tables_for_violation",
]
