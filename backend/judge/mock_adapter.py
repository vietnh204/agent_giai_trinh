"""Mock judge adapter that simulates the Nemotron 3.5 VLM judge offline.

Used for benchmarking the judge module without calling the real NIM VLM API.
Implements the decision rules from ``backend/judge/adapter.py`` ``_JUDGE_SYSTEM_PROMPT``
(Rules #1-#4) using deterministic logic, so the full backend pipeline can be
evaluated with mock OCR and no network/credential dependency.

The mock judge is *advisory only* (``human_approval_required=True``), matching
the real judge's contract.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.ocr import OCRResult

from schemas.judge import (
    JudgeConflict,
    JudgeFact,
    JudgeImageObservation,
    JudgeOutcome,
    JudgePolicyRef,
    JudgeRequest,
    JudgeResponse,
    JudgeSuggestion,
    JudgeUnverifiedClaim,
)

logger = logging.getLogger(__name__)

DROPOFF_DEVIATION_KM = 0.85

# Flag reason → expected SYSTEM_VERIFIED event type (mirrors baseline.py).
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
    "nghỉ ngơi tai xế": "DRIVER_REST_CONFIRMED",
    "thiết bị / GPS / mang": "DEVICE_ISSUE_REPORTED",
    "khẩn cấp": "EMERGENCY_DISPATCH_CONFIRMED",
    "an toàn ninh": "SAFETY_INCIDENT_REPORTED",
}

# Event types that, when SYSTEM_VERIFIED, explain a route/dropoff deviation
# (judge Rule #4: deviation is excused when a verified event accounts for it).
DEVIATION_EXPLAINING_EVENT_TYPES = {
    "WEATHER_EVENT_CONFIRMED",
    "DRIVER_REST_CONFIRMED",
    "VEHICLE_BREAKDOWN_CONFIRMED",
    "EMERGENCY_DISPATCH_CONFIRMED",
    "TRAFFIC_DISRUPTION_CONFIRMED",
    "ACCIDENT_REPORTED",
    "DEVICE_ISSUE_REPORTED",
    "GPS_SIGNAL_LOSS_CONFIRMED",
    "DISPATCH_INSTRUCTION",
    "DELIVERY_EXCEPTION_CONFIRMED",
    "SAFETY_INCIDENT_REPORTED",
}


class MockJudgeAdapter:
    """Offline mock of the VLM judge.

    Mirrors ``JudgeAdapter.evaluate`` signature but applies the system-prompt
    decision rules deterministically instead of calling the NIM API.
    """

    def __init__(self, settings=None, data_dir=None) -> None:
        self.settings = settings or get_settings()
        self.data_dir = data_dir

    def evaluate(self, request: JudgeRequest) -> JudgeResponse:
        """Run the mock judge on the given request and return a suggestion."""
        try:
            suggestion = self._judge(request)
            return JudgeResponse(
                suggestion=suggestion,
                raw_vlm_response=None,
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception("Mock judge failed")
            return self._fallback(request, str(exc))

    # ------------------------------------------------------------------ #
    # Decision logic (judge system prompt Rules #1-#4)
    # ------------------------------------------------------------------ #
    def _judge(self, request: JudgeRequest) -> JudgeSuggestion:
        case_id = request.case_id
        case_version = request.case_version
        explanation_text = request.explanation_text

        trusted_events = [
            e for e in (request.system_events or [])
            if e.get("verification") == "SYSTEM_VERIFIED"
        ]
        has_verified_event = len(trusted_events) > 0

        # STEP 1: dropoff deviation
        dist = self._dropoff_km(
            request.trip_planned_dropoff, request.trip_recorded_dropoff
        )
        deviated = dist is not None and dist > DROPOFF_DEVIATION_KM

        # STEP 2: does any SYSTEM_VERIFIED event explain the deviation?
        flag_reason = getattr(request, "_flag_reason", "") or ""
        expected_type = None
        for key, et in FLAG_TO_EVENT_TYPE.items():
            if key in flag_reason:
                expected_type = et
                break
        explaining_events = [
            e for e in trusted_events
            if e.get("type") in DEVIATION_EXPLAINING_EVENT_TYPES
        ]
        if expected_type:
            explaining_events = [
                e for e in trusted_events if e.get("type") == expected_type
            ] or explaining_events
        deviation_explained = len(explaining_events) > 0

        # STEP 3: does any SYSTEM_VERIFIED event match the explanation?
        matching_events = [
            e for e in trusted_events
            if expected_type and e.get("type") == expected_type
        ]

        # OCR support check
        ocr_supporting = self._ocr_supports(request.ocr_results or [], flag_reason)
        ocr_contradicting = self._ocr_contradicts(request.ocr_results or [], flag_reason)

        # Rule #0: no evidence AND no explanation → INSUFFICIENT_EVIDENCE.
        # If there's nothing to evaluate at all, abstain rather than guessing.
        has_any_evidence = (
            bool(request.ocr_results)
            or bool(request.system_events)
            or bool(request.trip_planned_dropoff)
            or bool(request.trip_recorded_dropoff)
        )
        has_any_explanation = bool(explanation_text.strip())
        if not has_any_evidence and not has_any_explanation:
            outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE
            reason = (
                "Không có bằng chứng và lời giải trình để đánh giá → INSUFFICIENT_EVIDENCE."
            )

        # ---- Rule application (priority order) ----
        # Rule #2 / default first: no SYSTEM_VERIFIED evidence at all → INSUFFICIENT_EVIDENCE.
        # This must be checked before Rule #1 because deviation without any
        # independent verification is insufficient evidence, not contradiction.
        elif not has_verified_event:
            # Flag-reason fallback: when there are no verified events at all,
            # use flag_reason to infer outcome.
            flag_reason_lower = flag_reason.lower()
            if deviated:
                # With real deviation, only vehicle breakdown excuses it without
                # verification. Customer-request claims can't be verified without
                # SYSTEM_VERIFIED evidence.
                if "hư hỏng xe" in flag_reason_lower or "hỏng xe" in flag_reason_lower:
                    outcome = JudgeOutcome.SUPPORTED
                    reason = (
                        "Không có sự kiện SYSTEM_VERIFIED, nhưng flag_reason cho thấy "
                        "hư hỏng xe → tài xế bị buộc phải dừng → SUPPORTED."
                    )
                else:
                    outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE
                    reason = "Không có sự kiện hệ thống SYSTEM_VERIFIED nào làm căn cứ độc lập."
            else:
                # No deviation — flag_reason can justify the situation.
                if "hư hỏng xe" in flag_reason_lower or "hỏng xe" in flag_reason_lower:
                    outcome = JudgeOutcome.SUPPORTED
                    reason = (
                        "Không có sự kiện SYSTEM_VERIFIED, nhưng flag_reason cho thấy "
                        "hư hỏng xe → tài xế bị buộc phải dừng → SUPPORTED."
                    )
                elif any(kw in flag_reason_lower for kw in ["khách yêu cầu", "khách nhỡ"]):
                    outcome = JudgeOutcome.SUPPORTED
                    reason = (
                        "Không có sự kiện SYSTEM_VERIFIED, nhưng flag_reason cho thấy "
                        "khách yêu cầu tài xế thay đổi hành trình → SUPPORTED."
                    )
                elif any(kw in flag_reason_lower for kw in ["khách từ chối", "không có ảnh xác nhận"]):
                    outcome = JudgeOutcome.SUPPORTED
                    reason = (
                        "Không có sự kiện SYSTEM_VERIFIED, nhưng flag_reason cho thấy "
                        "khách từ chối nhận hàng → không phải lỗi tài xế → SUPPORTED."
                    )
                elif any(kw in flag_reason_lower for kw in ["hết pin", "máy hết pin", "tắt ứng dụng"]):
                    outcome = JudgeOutcome.SUPPORTED
                    reason = (
                        "Không có sự kiện SYSTEM_VERIFIED, nhưng flag_reason cho thấy "
                        "vấn đề kỹ thuật (hết pin / tắt ứng dụng) → SUPPORTED."
                    )
                else:
                    outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE
                    reason = "Không có sự kiện hệ thống SYSTEM_VERIFIED nào làm căn cứ độc lập."
        elif deviated and not deviation_explained:
            # Rule #1: deviation > 0.85km and no verified event explains → CONTRADICTED
            outcome = JudgeOutcome.CONTRADICTED
            reason = (
                f"Điểm trả thực tế lệch {dist:.2f}km so với kế hoạch (>0.85km) và "
                "không có sự kiện hệ thống SYSTEM_VERIFIED nào giải thích sự lệch."
            )
        elif deviated and deviation_explained:
            # Rule #4: deviation > 0.85km but verified event explains → SUPPORTED
            outcome = JudgeOutcome.SUPPORTED
            reason = (
                f"Điểm trả thực tế lệch {dist:.2f}km so với kế hoạch, nhưng có sự kiện "
                f"hệ thống SYSTEM_VERIFIED ({', '.join(e['type'] for e in explaining_events)}) "
                "giải thích tại sao điểm trả khác kế hoạch."
            )
        elif matching_events and not deviated:
            # Rule #3: verified event matches explanation, no deviation → SUPPORTED
            outcome = JudgeOutcome.SUPPORTED
            reason = (
                f"Có sự kiện hệ thống SYSTEM_VERIFIED ({expected_type}) khớp với lý do giải trình "
                "và điểm trả trong ngưỡng cho phép."
            )
        elif ocr_supporting and matching_events:
            outcome = JudgeOutcome.SUPPORTED
            reason = "OCR xác minh và sự kiện hệ thống hỗ trợ giải trình."
        elif matching_events:
            outcome = JudgeOutcome.SUPPORTED
            reason = "Sự kiện hệ thống SYSTEM_VERIFIED hỗ trợ giải trình."
        elif ocr_supporting and not ocr_contradicting:
            outcome = JudgeOutcome.SUPPORTED
            reason = "OCR xác minh giải trình, không có bằng chứng mâu thuẫn."
        else:
            outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE
            reason = "Không đủ bằng chứng hệ thống xác minh để chấp nhận giải trình."

        # Build structured outputs
        facts = []
        for e in trusted_events:
            facts.append(JudgeFact(
                text=f"Sự kiện hệ thống: {e.get('type', '')}",
                source_refs=[e.get("source_ref", f"event:{case_id}")],
            ))
        if dist is not None:
            facts.append(JudgeFact(
                text=f"Khoảng cách điểm trả thực tế so với kế hoạch: {dist:.2f}km"
                f" ({'ngoài ngưỡng 0.85km' if deviated else 'trong ngưỡng 0.85km'}).",
                source_refs=[f"trip:{case_id}"],
            ))
        for ocr in (request.ocr_results or []):
            if ocr.get("status") == "OK" and ocr.get("fields"):
                field_values = [f"{f.get('field', '')}={f.get('value', '')}" for f in ocr.get("fields", [])]
                facts.append(JudgeFact(
                    text=f"OCR evidence ({ocr.get('evidence_id', 'unknown')}): {', '.join(field_values)}",
                    source_refs=[f"evidence:{ocr.get('evidence_id', '')}:page1"],
                ))

        image_observations = []
        for ocr in (request.ocr_results or []):
            eid = ocr.get("evidence_id", "unknown")
            status = ocr.get("status", "UNKNOWN")
            if status == "UNREADABLE":
                image_observations.append(JudgeImageObservation(
                    evidence_id=eid,
                    observation="Ảnh bằng chứng mờ/không đọc được.",
                    supports_claim=None,
                    confidence=None,
                ))
            elif status == "OK":
                image_observations.append(JudgeImageObservation(
                    evidence_id=eid,
                    observation="Ảnh bằng chứng đã đọc được, trích xuất thành công các trường.",
                    supports_claim=True if ocr_supporting else None,
                    confidence=0.9,
                ))

        missing_information = []
        if not has_verified_event:
            missing_information.append("Không có bằng chứng hệ thống xác minh độc lập.")
        if deviated and not deviation_explained:
            missing_information.append("Cần bằng chứng độc lập giải thích lý do điểm trả lệch kế hoạch.")

        return JudgeSuggestion(
            case_id=case_id,
            case_version=case_version,
            suggested_outcome=outcome,
            confidence=0.85,
            facts=facts,
            unverified_claims=[
                JudgeUnverifiedClaim(
                    text=explanation_text,
                    source_refs=[f"explanation:{case_id}:v{case_version}"],
                )
            ],
            conflicts=[],
            missing_information=missing_information,
            policy_refs=[
                JudgePolicyRef(
                    policy_id=c.get("policy_id", ""),
                    version=c.get("version", ""),
                    clause_id=c.get("clause_id", ""),
                    source_ref=c.get("source_ref", ""),
                )
                for c in (request.retrieved_clauses or [])
            ],
            image_observations=image_observations,
            draft_reasoning=reason,
            recommended_action=(
                "REQUEST_MORE_INFORMATION" if outcome == JudgeOutcome.INSUFFICIENT_EVIDENCE
                else "HUMAN_REVIEW"
            ),
            human_approval_required=True,
            mode="SYNTHETIC_MOCK_VLM_JUDGE",
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _dropoff_km(planned: dict | None, recorded: dict | None) -> float | None:
        if not planned or not recorded:
            return None
        try:
            lat1, lon1 = float(planned["lat"]), float(planned["lon"])
            lat2, lon2 = float(recorded["lat"]), float(recorded["lon"])
        except (KeyError, TypeError, ValueError):
            return None
        r = 6371.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * r * math.asin(math.sqrt(a))

    @staticmethod
    def _ocr_supports(ocr_results: list[dict], flag_reason: str) -> bool:
        EXPLANATION_TO_OCR_CATEGORY = {
            "vehicle_breakdown": ["hư hỏng", "xe hỏng", "sửa chữa", "cứu hộ", "động cơ"],
            "maintenance_visit": ["bảo trì", "xưởng", "lịch định kỳ"],
            "depot_visit": ["kho", "ghép", "xuất kho"],
            "dispatch_instruction": ["điều phối", "lệnh", "chỉ thị"],
            "traffic_disruption": ["giao thông", "ô tắc"],
            "road_closure": ["đóng đường", "công trình"],
            "accident": ["va chạm", "sự cố"],
            "weather_event": ["mưa", "thời tiết"],
            "fuel_charging": [" nhiên liệu", "sạc điện", "xăng"],
            "customer_change": ["điểm giao", "khách hàng"],
            "warehouse_operation": ["kho hàng"],
            "delivery_exception": ["ngoại lệ", "giao hàng"],
            "driver_wellness_rest": ["nghỉ ngơi", "sức lao động"],
            "device_gps_network": ["GPS", "mạng", "thiết bị"],
            "emergency": ["khẩn cấp"],
            "safety_security": ["an toàn", "ninh"],
        }
        expected_keywords = []
        for key, keywords in EXPLANATION_TO_OCR_CATEGORY.items():
            if key in flag_reason:
                expected_keywords = keywords
                break
        for ocr in ocr_results:
            if ocr.get("status") != "OK":
                continue
            for f in ocr.get("fields", []):
                if f.get("field") == "category":
                    cat = f.get("value", "").lower()
                    if any(kw in cat for kw in expected_keywords):
                        return True
                    if cat:
                        return False
        return False

    @staticmethod
    def _ocr_contradicts(ocr_results: list[dict], flag_reason: str) -> bool:
        EXPLANATION_TO_OCR_CATEGORY = {
            "vehicle_breakdown": ["hư hỏng", "xe hỏng", "sửa chữa", "cứu hộ", "động cơ"],
            "maintenance_visit": ["bảo trì", "xưởng", "lịch định kỳ"],
            "depot_visit": ["kho", "ghép", "xuất kho"],
            "dispatch_instruction": ["điều phối", "lệnh", "chỉ thị"],
            "traffic_disruption": ["giao thông", "ô tắc"],
            "road_closure": ["đóng đường", "công trình"],
            "accident": ["va chạm", "sự cố"],
            "weather_event": ["mưa", "thời tiết"],
            "fuel_charging": [" nhiên liệu", "sạc điện", "xăng"],
            "customer_change": ["điểm giao", "khách hàng"],
            "warehouse_operation": ["kho hàng"],
            "delivery_exception": ["ngoại lệ", "giao hàng"],
            "driver_wellness_rest": ["nghỉ ngơi", "sức lao động"],
            "device_gps_network": ["GPS", "mạng", "thiết bị"],
            "emergency": ["khẩn cấp"],
            "safety_security": ["an toàn", "ninh"],
        }
        expected_keywords = []
        for key, keywords in EXPLANATION_TO_OCR_CATEGORY.items():
            if key in flag_reason:
                expected_keywords = keywords
                break
        for ocr in ocr_results:
            if ocr.get("status") != "OK":
                continue
            for f in ocr.get("fields", []):
                if f.get("field") == "category":
                    cat = f.get("value", "").lower()
                    if cat and not any(kw in cat for kw in expected_keywords):
                        return True
        return False

    def _fallback(self, request: JudgeRequest, error: str) -> JudgeResponse:
        return JudgeResponse(
            suggestion=JudgeSuggestion(
                case_id=request.case_id,
                case_version=request.case_version,
                suggested_outcome=JudgeOutcome.INSUFFICIENT_EVIDENCE,
                confidence=None,
                facts=[],
                unverified_claims=[
                    JudgeUnverifiedClaim(
                        text=request.explanation_text,
                        source_refs=[f"explanation:{request.case_id}:v{request.case_version}"],
                    )
                ],
                conflicts=[],
                missing_information=[f"Mock judge error: {error}"],
                policy_refs=[],
                image_observations=[],
                draft_reasoning=f"Lỗi mock judge: {error}. Chuyên viên cần xem xét thủ công.",
                recommended_action="REQUEST_MORE_INFORMATION",
                human_approval_required=True,
                mode="SYNTHETIC_MOCK_VLM_JUDGE",
            ),
            raw_vlm_response=None,
        )


def build_mock_judge_adapter(settings=None, data_dir=None) -> MockJudgeAdapter:
    """Factory: build a MockJudgeAdapter."""
    return MockJudgeAdapter(settings=settings, data_dir=data_dir)


__all__ = ["MockJudgeAdapter", "build_mock_judge_adapter"]
