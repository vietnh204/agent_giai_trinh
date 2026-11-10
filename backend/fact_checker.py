"""Fact checker — validates driver claims against verified evidence.

Takes OCR results, system events, and retrieved policy clauses, then
classifies each claim in the driver's explanation as supported, contradicted,
or unverified. Purely deterministic; no network or LLM required.
"""
from __future__ import annotations

import re
from typing import Any

# ── Keyword maps ──────────────────────────────────────────────────────────

EXPLANATION_TO_OCR_CATEGORY = {
    "vehicle_breakdown": ["hư hỏng", "xe hỏng", "sửa chữa", "cứu hộ", "động cơ"],
    "maintenance_visit": ["bảo trì", "xưởng", "lịch định kỳ"],
    "depot_visit": ["kho", "ghép", "xuất kho"],
    "dispatch_instruction": ["điều phối", "lệnh", "chỉ thị"],
    "traffic_disruption": ["giao thông", "ô tắc"],
    "road_closure": ["đóng đường", "công trình"],
    "accident": ["va chạm", "sự cố"],
    "weather_event": ["mưa", "thời tiết"],
    "fuel_charging": ["n nhiên liệu", "sạc điện", "xăng"],
    "customer_change": ["điểm giao", "khách hàng"],
    "warehouse_operation": ["kho hàng"],
    "delivery_exception": ["ngoại lệ", "giao hàng"],
    "driver_wellness_rest": ["nghỉ ngơi", "sức lao động"],
    "device_gps_network": ["GPS", "mạng", "thiết bị"],
    "emergency": ["khẩn cấp"],
    "safety_security": ["an toàn", "ninh"],
}

SUPPORT_KEYWORDS = [
    "được phép", "được chấp nhận", "được ghi nhận", "được duyệt",
    "phù hợp", "hợp lệ", "đúng quy trình",
]
CONTRADICT_KEYWORDS = [
    "không được phép", "không được chấp nhận", "không được ghi nhận",
    "không được duyệt", "không phù hợp", "không hợp lệ",
    "vi phạm", "ngoài quy trình",
]


def _expected_keywords(case: dict[str, Any]) -> list[str]:
    """Return expected OCR keywords for the case's flag reason / category."""
    flag_reason = case.get("flag_reason", "")
    exp_cat = case.get("exp_cat", "")
    if exp_cat and exp_cat in EXPLANATION_TO_OCR_CATEGORY:
        return EXPLANATION_TO_OCR_CATEGORY[exp_cat]
    for key, keywords in EXPLANATION_TO_OCR_CATEGORY.items():
        if key in flag_reason:
            return keywords
    return []


def check_ocr_support(
    ocr_results: list[dict[str, Any]],
    case: dict[str, Any],
) -> dict[str, Any]:
    """Check whether OCR results support or contradict the case explanation.

    Returns a dict with:
      - supporting: bool — any OK OCR result has a matching category
      - contradicting: bool — any OK OCR result has a non-matching category
      - confirmed_categories: list[str] — OCR category values that matched
      - details: list[dict] — per-evidence check results
    """
    expected_keywords = _expected_keywords(case)
    supporting = False
    contradicting = False
    confirmed: list[str] = []
    details: list[dict[str, Any]] = []

    for ocr in ocr_results or []:
        ocr_status = ocr.get("status", "")
        ocr_fields = ocr.get("fields", [])
        ocr_category = ""
        for f in ocr_fields:
            if f.get("field") == "category":
                ocr_category = f.get("value", "").lower()
                break

        entry: dict[str, Any] = {
            "evidence_id": ocr.get("evidence_id", ""),
            "status": ocr_status,
            "ocr_category": ocr_category,
            "matches_expected": False,
        }

        if ocr_status == "OK" and ocr_category:
            matched = any(kw in ocr_category for kw in expected_keywords)
            entry["matches_expected"] = matched
            if matched:
                supporting = True
                confirmed.append(ocr_category)
            elif ocr_category:
                contradicting = True

        details.append(entry)

    return {
        "supporting": supporting,
        "contradicting": contradicting,
        "confirmed_categories": confirmed,
        "details": details,
    }


def check_clause_support(
    retrieved_clauses: list[dict[str, Any]],
) -> dict[str, Any]:
    """Check whether retrieved policy clauses support or contradict the case.

    Returns a dict with:
      - supporting: bool — any clause contains support keywords
      - contradicting: bool — any clause contains contradict keywords
      - clause_refs: list[str] — all clause source refs
      - details: list[dict] — per-clause check results
    """
    supporting = False
    contradicting = False
    refs: list[str] = []
    details: list[dict[str, Any]] = []

    for clause in retrieved_clauses or []:
        text = clause.get("text", "").lower()
        ref = clause.get("source_ref", "")
        refs.append(ref)

        is_support = any(kw in text for kw in SUPPORT_KEYWORDS)
        is_contradict = any(kw in text for kw in CONTRADICT_KEYWORDS)
        if is_support:
            supporting = True
        if is_contradict:
            contradicting = True

        details.append({
            "source_ref": ref,
            "clause_id": clause.get("clause_id", ""),
            "supports": is_support,
            "contradicts": is_contradict,
        })

    return {
        "supporting": supporting,
        "contradicting": contradicting,
        "clause_refs": refs,
        "details": details,
    }


def check_events(
    events: list[dict[str, Any]],
    case: dict[str, Any],
) -> dict[str, Any]:
    """Check system events for support or contradiction.

    Returns a dict with:
      - supporting: list[dict] — verified events matching expected type
      - contradicting: list[dict] — verified events matching contradict type
      - trusted: list[dict] — all SYSTEM_VERIFIED events
    """
    flag_reason = case.get("flag_reason", "")

    FLAG_TO_EVENT_TYPE = {
        "hư hỏng xe": "VEHICLE_BREAKDOWN_CONFIRMED",
        "bảo trì xe": "MAINTENANCE_VISIT_CONFIRMED",
        "ghép kho/xuất kho": "DEPOT_VISIT_CONFIRMED",
        "chỉ thị điều phối": "DISPATCH_INSTRUCTION",
        "đơn giao thông": "TRAFFIC_DISRUPTION_CONFIRMED",
        "đóng đường": "ROAD_CLOSURE_CONFIRMED",
        "sự cố va chạm": "ACCIDENT_REPORTED",
        "biến đổi thời tiết": "WEATHER_EVENT_CONFIRMED",
        " nhiên liệu / sac dien": "FUEL_PURCHASE_CONFIRMED",
        "thay đổi điểm trả": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
        "thay đổi điểm giao": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
        "kho hàng": "WAREHOUSE_OPERATION_CONFIRMED",
        "ngoại lệ giao hàng": "DELIVERY_EXCEPTION_CONFIRMED",
        "nghỉ ngơi tài xế": "DRIVER_REST_CONFIRMED",
        "thiết bị / GPS / mang": "DEVICE_ISSUE_REPORTED",
        "khẩn cấp": "EMERGENCY_DISPATCH_CONFIRMED",
        "an toàn ninh": "SAFETY_INCIDENT_REPORTED",
    }
    FLAG_TO_CONTRADICT_TYPE = {
        "thay đổi điểm trả": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "thay đổi điểm giao": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "ghép kho/xuất kho": "DEPOT_VISIT_NOT_DETECTED",
    }

    expected_type = None
    for key, et in FLAG_TO_EVENT_TYPE.items():
        if key in flag_reason:
            expected_type = et
            break
    contradict_type = None
    for key, ct in FLAG_TO_CONTRADICT_TYPE.items():
        if key in flag_reason:
            contradict_type = ct
            break

    trusted = [e for e in events if e.get("verification") == "SYSTEM_VERIFIED"]
    supporting = [e for e in trusted if expected_type and e.get("type") == expected_type]
    contradicting = [e for e in trusted if contradict_type and e.get("type") == contradict_type]

    return {
        "supporting": supporting,
        "contradicting": contradicting,
        "trusted": trusted,
    }


__all__ = [
    "check_ocr_support",
    "check_clause_support",
    "check_events",
    "EXPLANATION_TO_OCR_CATEGORY",
]
