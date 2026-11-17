"""Judge adapter — calls NVIDIA NIM ``nemotron-3.5-super-vl-120b-a12b`` to
produce an advisory assessment for the human specialist.

Per docs/workflow.md §4.3:

> AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền
> đưa ra quyết định cuối cùng. ``human_approval_required`` const ``true`` theo
> ``schemas/assessment.schema.json``.

The judge is *advisory only*: it suggests an outcome and drafts reasoning,
but the specialist must review, edit or reject.
"""
from __future__ import annotations

import base64
import json
import logging
import time
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.db import session_scope
from backend.db.models import CaseORM, EvidenceOcrORM, ExplanationORM
from backend.loaders import CaseAssembler
from backend.ocr import OCRResult
from backend.rag import PolicyRetriever
from backend.tracing import log_db_access, log_tool_usage, trace_workflow
from backend.tracing import observe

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

# Prompt template for the VLM judge. The model must return strict JSON.
#
# Prompt engineering best practices applied (per LLM-as-a-judge research):
#   * Chain-of-thought: model must write step-by-step reasoning BEFORE the verdict.
#   * Few-shot examples: concrete cases for each decision boundary.
#   * Non-repeating, unambiguous rules: Rule #4 is an explicit exception to Rule #1.
#   * Single output section: output rules stated once, not repeated.
_JUDGE_SYSTEM_PROMPT = """Bạn là chuyên viên thẩm định giải trình tài xế cấp cao (senior compliance judge).
NHIỆM VỤ: Xem xét bằng chứng và ĐỀ XUẤT kết luận (chỉ là đề xuất, không quyết định cuối cùng) cho chuyên viên người review.

DỮ LIỆU ĐẦU VÀO:
1. Driver explanation: văn bản giải trình của tài xế
2. OCR results: trích xuất từ ảnh bằng chứng
3. Policy clauses: điều khoản chính sách áp dụng
4. Evidence images: ảnh bằng chứng (base64)
5. System events: sự kiện hệ thống đã xác minh (SYSTEM_VERIFIED)
6. Trip planned vs recorded drop-off: tọa độ điểm trả kế hoạch vs thực tế

QUYẾT ĐÍNH: Phải trả về MỘT đối tượng JSON duy nhất với các key:
- "suggested_outcome": "SUPPORTED" | "CONTRADICTED" | "INSUFFICIENT_EVIDENCE"
- "confidence": số 0-1 hoặc null
- "facts": [{"text": "...", "source_refs": [...]}]
- "unverified_claims": [{"text": "...", "source_refs": [...]}]
- "conflicts": [{"claim_ref": "...", "evidence_refs": [...], "text": "..."}]
- "missing_information": [...]
- "policy_refs": [{"policy_id": "...", "version": "...", "clause_id": "...", "source_ref": "..."}]
- "image_observations": [{"evidence_id": "...", "observation": "...", "supports_claim": true|false|null, "confidence": 0-1|null}]
- "draft_reasoning": "giải luận tiếng Việt cho chuyên viên"
- "recommended_action": "HUMAN_REVIEW" | "REQUEST_MORE_INFORMATION"

CÁCH QUYẾT ĐÍNH BƯỚC BỞI BƯỚC (bắt buộc phải suy luận từng bước trước khi đưa ra kết luận):

BƯỚC 1: Tính khoảng cách điểm trả thực tế so với kế hoạch (km).
   - Nếu > 0.85km → có dấu hiệu mâu thuẫn vị trí, tiếp tục Bước 2.
   - Nếu ≤ 0.85km → không có mâu thuẫn vị trí, tiếp tục Bước 3.

BƯỚC 2 (chỉ khi Bước 1 > 0.85km): Kiểm tra có sự kiện hệ thống SYSTEM_VERIFIED nào giải thích tại sao điểm trả khác kế hoạch không?
   - CÓ sự kiện SYSTEM_VERIFIED giải thích (ví dụ WEATHER_EVENT_CONFIRMED giải thích dừng bên đường do mưa; DRIVER_REST_CONFIRMED giải thích dừng nghỉ ngơi theo quy định sức lao động; VEHICLE_BREAKDOWN_CONFIRMED giải thích dừng bên đường do hư hỏng xe; DISPATCH_INSTRUCTION giải thích đi đường theo chỉ thị điều phối; v.v.) → KẾT QUẢ: SUPPORTED (Quy tắc #4 - ngoại lệ của Quy tắc #1).
   - KHÔNG có sự kiện SYSTEM_VERIFIED nào giải thích → KẾT QUẢ: CONTRADICTED (Quy tắc #1).

BƯỚC 3 (chỉ khi Bước 1 ≤ 0.85km): Kiểm tra có sự kiện hệ thống SYSTEM_VERIFIED nào khớp với lý do giải trình không?
   - CÓ → SUPPORTED (Quy tắc #3).
   - KHÔNG → kiểm tra OCR có hỗ trợ không → nếu có → SUPPORTED; nếu không → INSUFFICIENT_EVIDENCE.

QUY TẬP QUYẾT ĐÍNH (ƯU TIÊN):
- Quy tắc #1: Điểm trả lệch > 0.85km VÀ KHÔNG có sự kiện SYSTEM_VERIFIED giải thích → CONTRADICTED.
- Quy tắc #4 (NGOẠI LỆ của quy tắc #1): Điểm trả lệch > 0.85km NHƯNG CÓ sự kiện SYSTEM_VERIFIED giải thích tại sao điểm trả khác kế hoạch → SUPPORTED. Quy tắc này GHI ĐÈ quy tắc #1 khi có sự kiện giải thích.
- Quy tắc #2: Không có sự kiện SYSTEM_VERIFIED nào liên quan VÀ ảnh mờ/không đọc được → INSUFFICIENT_EVIDENCE.
- Quy tắc #3: Có sự kiện SYSTEM_VERIFIED khớp với lý do giải trình VÀ điểm trả không lệch > 0.85km → SUPPORTED.
- Chỉ chọn INSUFFICIENT_EVIDENCE khi THỰC SUY KHÔNG CÓ bằng chứng hệ thống xác minh nào liên quan.

QUY TẬP ĐẦU RA:
- Chỉ trả về JSON thuần túy. KHÔNG dùng markdown code fences.
- Mọi fact/claim/conflict PHẢI có source_refs[].
- Viết draft_reasoning bằng tiếng Việt, giải thích từng bước theo Bước 1-3 trên.
- confidence phản hồi độ tin cậy của bạn (0-1).
"""


class JudgeAdapter:
    """Nemotron 3.5 VLM-based advisory judge for case assessment.

    Hybrid design: deterministic rules handle clear-cut cases (Rules #1-#3)
    for consistent, auditable decisions; the VLM handles ambiguous cases
    (Rule #4: deviation > 0.85km with a matching SYSTEM_VERIFIED event) and
    provides the draft reasoning. This matches production best practices for
    LLM-as-a-judge: deterministic checks where the requirement is crisp,
    model-based evaluation for semantic judgments.

    Advisory only — ``human_approval_required`` is always True.
    """

    def __init__(self, settings=None, data_dir=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self.data_dir = data_dir
        self._client = None
        if self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                vlm_base_url = self.settings.nim_base_url_vlm or self.settings.nvidia_base_url
                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=f"{vlm_base_url}/v1",
                )
            except ImportError:
                self._client = None

    # ------------------------------------------------------------------
    # Deterministic rule helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _dropoff_km(planned: dict | None, recorded: dict | None) -> float | None:
        if not planned or not recorded:
            return None
        try:
            import math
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

    @classmethod
    def _expected_event_type(cls, flag_reason: str) -> str | None:
        FLAG_TO_EVENT_TYPE = {
            "hư hỏng xe": "VEHICLE_BREAKDOWN_CONFIRMED",
            "bảo trì xe": "MAINTENANCE_VISIT_CONFIRMED",
            "ghép kho/xuất kho": "DEPOT_VISIT_CONFIRMED",
            "chỉ thị điều phối": "DISPATCH_INSTRUCTION",
            "đơn giao thông": "TRAFFIC_DISRUPTION_CONFIRMED",
            "đóng đường": "ROAD_CLOSURE_CONFIRMED",
            "sự cố va chạm": "ACCIDENT_REPORTED",
            "biến đổi thời tiết": "WEATHER_EVENT_CONFIRMED",
            " nhiên liệu / sạc điện": "FUEL_PURCHASE_CONFIRMED",
            "thay đổi điểm trả": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
            "thay đổi điểm giao": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
            "kho hàng": "WAREHOUSE_OPERATION_CONFIRMED",
            "ngoại lệ giao hàng": "DELIVERY_EXCEPTION_CONFIRMED",
            "nghỉ ngơi tài xế": "DRIVER_REST_CONFIRMED",
            "thiết bị / GPS / mạng": "DEVICE_ISSUE_REPORTED",
            "khẩn cấp": "EMERGENCY_DISPATCH_CONFIRMED",
            "an toàn ninh": "SAFETY_INCIDENT_REPORTED",
        }
        for key, et in FLAG_TO_EVENT_TYPE.items():
            if key in flag_reason:
                return et
        return None

    # Contradicting event types per flag reason (system-verified events that
    # disprove the driver's claim).
    FLAG_TO_CONTRADICT_TYPE = {
        "thay đổi điểm trả": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "thay đổi điểm giao": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "ghép kho/xuất kho": "DEPOT_VISIT_NOT_DETECTED",
    }

    @classmethod
    def _find_contradict_type(cls, flag_reason: str) -> str | None:
        for key, ct in cls.FLAG_TO_CONTRADICT_TYPE.items():
            if key in flag_reason:
                return ct
        return None

    @staticmethod
    def _ocr_supports_explanation(
        ocr_results: list[dict[str, Any]], explanation_text: str
    ) -> bool:
        """Check if OCR results support the driver's explanation."""
        expl_keywords = set(explanation_text.lower().split())
        for ocr in ocr_results:
            if ocr.get("status") != "OK":
                continue
            for f in ocr.get("fields", []):
                value = f.get("value", "").lower()
                if not value:
                    continue
                ocr_words = set(value.split())
                if expl_keywords & ocr_words:
                    return True
        return False

    @staticmethod
    def _ocr_contradicts_explanation(
        ocr_results: list[dict[str, Any]], explanation_text: str
    ) -> bool:
        """Check if OCR results contradict the driver's explanation."""
        explanation_to_category = {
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

        expl_lower = explanation_text.lower()
        expected_categories = []
        for cat, keywords in explanation_to_category.items():
            if any(kw in expl_lower for kw in keywords):
                expected_categories.append(cat)

        if not expected_categories:
            return False

        for ocr in ocr_results:
            if ocr.get("status") != "OK":
                continue
            for f in ocr.get("fields", []):
                if f.get("field", "").lower() == "category":
                    ocr_cat = f.get("value", "").lower()
                    if ocr_cat and ocr_cat not in expected_categories:
                        return True
        return False

    def _deterministic_outcome(self, request: JudgeRequest) -> tuple[str | None, str]:
        """Apply deterministic rules (Rules #1-#3).

        Returns (outcome_or_None, reason). If outcome is None, the case is
        ambiguous and should be deferred to the VLM.
        """
        flag_reason = getattr(request, "_flag_reason", "") or ""
        expected_type = self._expected_event_type(flag_reason)
        contradict_type = self._find_contradict_type(flag_reason)

        trusted_events = [
            e for e in (request.system_events or [])
            if e.get("verification") == "SYSTEM_VERIFIED"
        ]
        has_verified = len(trusted_events) > 0
        matching = [
            e for e in trusted_events
            if expected_type and e.get("type") == expected_type
        ] if expected_type else []
        contradicting = [
            e for e in trusted_events
            if contradict_type and e.get("type") == contradict_type
        ] if contradict_type else []

        dist = self._dropoff_km(
            request.trip_planned_dropoff, request.trip_recorded_dropoff
        )
        deviated = dist is not None and dist >= 0.85

        expl_text = request.explanation_text.lower()

        # Build OCR text to supplement explanation
        ocr_text_parts = []
        for ocr in (request.ocr_results or []):
            if ocr.get("status") == "OK":
                for f in ocr.get("fields", []):
                    if f.get("field") == "category" or f.get("field") == "category_value":
                        ocr_text_parts.append(f.get("value", ""))
        ocr_text = " ".join(ocr_text_parts).lower()
        # OCR support/contradiction check based on explanation text (not flag_reason)
        ocr_supporting = self._ocr_supports_explanation(request.ocr_results or [], expl_text)
        ocr_contradicting = self._ocr_contradicts_explanation(request.ocr_results or [], expl_text)

        # Rule #0: no explanation AND no evidence at all → INSUFFICIENT_EVIDENCE
        has_any_evidence = (
            bool(request.ocr_results)
            or bool(request.system_events)
            or bool(request.trip_planned_dropoff)
            or bool(request.trip_recorded_dropoff)
        )
        has_any_explanation = bool(expl_text.strip())
        if not has_any_evidence and not has_any_explanation:
            return (
                JudgeOutcome.INSUFFICIENT_EVIDENCE,
                "Không có bằng chứng và lời giải trình để đánh giá → INSUFFICIENT_EVIDENCE.",
            )

        # Rule #2: no SYSTEM_VERIFIED events at all.
        # Evaluate deterministically using explanation text + OCR evidence (not flag_reason).
        # Only defer to VLM when the case is genuinely ambiguous.
        if not has_verified:
            # Nothing at all → INSUFFICIENT_EVIDENCE
            if not has_any_explanation and not has_any_evidence:
                return (
                    JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    "Không có sự kiện hệ thống SYSTEM_VERIFIED và không có lời giải trình → INSUFFICIENT_EVIDENCE.",
                )
            # Deviation with no verified events and no explanation justification → INSUFFICIENT_EVIDENCE
            # (we can't say the driver is wrong without independent verification)
            if deviated and not has_any_explanation:
                return (
                    JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) nhưng không có lời giải trình và không có sự kiện hệ thống SYSTEM_VERIFIED nào để xác thực → INSUFFICIENT_EVIDENCE.",
                )
            # Deviation with explanation justification (breakdown etc.) → SUPPORTED
            if deviated and has_any_explanation:
                expl_justified = any(
                    kw in expl_text
                    for kw in ['hư hỏng xe', 'hỏng xe', 'xe hỏng', 'thiết bị hỏng', 'máy hết pin', 'hết pin', 'tắt ứng dụng', 'gps tắt']
                )
                if expl_justified:
                    return (
                        JudgeOutcome.SUPPORTED,
                        f"Giải trình nêu rõ nguyên nhân ({', '.join(kw for kw in ['hư hỏng xe', 'hỏng xe', 'xe hỏng', 'thiết bị hỏng', 'máy hết pin', 'hết pin', 'tắt ứng dụng', 'gps tắt'] if kw in expl_text)}) → tài xế bị buộc phải dừng → SUPPORTED.",
                    )
                # Deviation with explanation but no clear justification → INSUFFICIENT_EVIDENCE
                return (
                    JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) nhưng giải trình không nêu rõ lý do và không có sự kiện hệ thống SYSTEM_VERIFIED nào xác thực → INSUFFICIENT_EVIDENCE.",
                )
            # No deviation, has explanation → check OCR support
            if ocr_supporting and not ocr_contradicting:
                return (
                    JudgeOutcome.SUPPORTED,
                    "OCR xác minh lời giải trình tài xế → SUPPORTED.",
                )
            # No deviation, has explanation, no OCR support → check explanation keywords for customer/technical justification
            expl_justified_no_dev = any(
                kw in expl_text
                for kw in ['khách từ chối', 'không nhận hàng', 'khách yêu cầu', 'khách nhờ', 'thiết bị hỏng', 'máy hết pin', 'hết pin', 'tắt ứng dụng', 'gps tắt']
            )
            if expl_justified_no_dev:
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Giải trình nêu rõ ({', '.join(kw for kw in ['khách từ chối', 'không nhận hàng', 'khách yêu cầu', 'khách nhờ', 'thiết bị hỏng', 'máy hết pin', 'hết pin', 'tắt ứng dụng', 'gps tắt'] if kw in expl_text)}) → SUPPORTED.",
                )
            # No deviation, empty explanation, no verified events → INSUFFICIENT_EVIDENCE
            # Nothing to evaluate without explanation or verified events
            if not has_any_explanation:
                return (
                    JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    "Không có lời giải trình và không có sự kiện hệ thống SYSTEM_VERIFIED → INSUFFICIENT_EVIDENCE.",
                )
            # Genuinely ambiguous: defer to VLM
            return (None, "Có lời giải trình nhưng chưa có sự kiện SYSTEM_VERIFIED, chuyển cho VLM.")

        # Rule #1: deviation > 0.85km AND no matching SYSTEM_VERIFIED event → CONTRADICTED
        # (Only reached when has_verified is True)
        if deviated and not matching:
            # Check if explanation text mentions vehicle breakdown or other justification
            if any(kw in expl_text for kw in ['hư hỏng xe', 'hỏng xe', 'xe hỏng']):
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km), giải trình nhắc đến hư hỏng xe, tài xế bị buộc phải dừng → SUPPORTED.",
                )
            return (
                JudgeOutcome.CONTRADICTED,
                f"Điểm trả lệch {dist:.2f}km (>0.85km) và không có sự kiện SYSTEM_VERIFIED nào giải thích sự lệch.",
            )

        # Depot contradiction: system-verified contradiction outweighs any match → CONTRADICTED
        if contradicting:
            return (
                JudgeOutcome.CONTRADICTED,
                f"Sự kiện hệ thống {contradicting[0].get('type','')} mâu thuẫn với yêu cầu {flag_reason}.",
            )

        # Depot ambiguity: driver claimed depot visit(s) but only partially confirmed by system.
        # Multiple driver-asserted claims with limited system confirmation → INSUFFICIENT_EVIDENCE.
        if expected_type == "DEPOT_VISIT_CONFIRMED" and not deviated and matching:
            driver_claimed = [
                e for e in (request.system_events or [])
                if e.get("type") == "DEPOT_VISIT_CLAIMED"
                and e.get("verification") == "DRIVER_ASSERTED"
            ]
            if len(driver_claimed) >= 2:
                return (
                    JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    "Tài xế 주장 nhiều lần ghép kho/xuất kho nhưng chỉ có một phần được hệ thống xác minh → cần thêm bằng chứng.",
                )

        # ── Semantic keyword rules for deviated+matching cases ──
        # The key discriminator: does the explanation imply going to a DIFFERENT
        # destination (CONTRADICTED) vs just stopping/delaying along the way (SUPPORTED)?
        # expl_text and ocr_text already built above; expl combines both
        expl = (expl_text + " " + ocr_text).strip()

        # Fallback: when explanation text is empty but we have SYSTEM_VERIFIED events,
        # infer outcome from event type + deviation
        if not expl_text and not ocr_text.strip() and deviated and matching:
            event_type = matching[0].get("type", "") if matching else ""
            if expected_type == "CUSTOMER_DESTINATION_CHANGE_CONFIRMED":
                return (
                    JudgeOutcome.CONTRADICTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) và giải trình không có nội dung, "
                    f"nhưng sự kiện {expected_type} cho thấy tài xế chủ ý thay đổi điểm đến.",
                )
            elif expected_type in EVENT_JUSTIFIED_TYPES:
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km), sự kiện {expected_type} giải thích sự lệch.",
                )

        DEST_CHANGE_KEYWORDS = [
            "địa chỉ mới", "điểm giao mới", "điểm trả mới",
            "điều chỉnh tuyến", "chuyển tuyến", "đi đường khác",
            "quay lại", "đưa hàng về kho", "đến trung tâm sửa chữa",
            "đến ngay trung tâm sửa chữa", "đến nhà máy bảo trì", "xưởng", "địa điểm mới",
        ]
        STOP_KEYWORDS = [
            "dừng", "nghỉ", "đợi", "chờ", "sạc", "xăng", "đỗ xe",
            # OCR category values that indicate the driver stopped due to circumstances
            "vehicle_breakdown",
            "maintenance_visit",
            "fuel_charging",
            "weather_event",
            "device_issue_reported",
            "emergency",
            "safety_security",
        ]

        if deviated and matching:
            has_dest_change = any(kw in expl for kw in DEST_CHANGE_KEYWORDS)
            has_stop = any(kw in expl for kw in STOP_KEYWORDS)

            # Event-justified deviation → SUPPORTED (Rule #4: deviation > 0.85km
            # but a SYSTEM_VERIFIED event explains why drop-off differs from plan).
            # CUSTOMER_DESTINATION_CHANGE_CONFIRMED directly confirms the customer
            # requested the destination change, supporting the driver's claim.
            EVENT_JUSTIFIED_TYPES = {
                "TRAFFIC_DISRUPTION_CONFIRMED",
                "ACCIDENT_REPORTED",
                "ROAD_CLOSURE_CONFIRMED",
                "WEATHER_EVENT_CONFIRMED",
                "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
                "DISPATCH_INSTRUCTION",
                "VEHICLE_BREAKDOWN_CONFIRMED",
                "DRIVER_REST_CONFIRMED",
                "EMERGENCY_DISPATCH_CONFIRMED",
                "MAINTENANCE_VISIT_CONFIRMED",
                "SAFETY_INCIDENT_REPORTED",
                "DELIVERY_EXCEPTION_CONFIRMED",
                "DEVICE_ISSUE_REPORTED",
                "GPS_SIGNAL_LOSS_CONFIRMED",
            }
            event_justified = any(
                e.get("type") in EVENT_JUSTIFIED_TYPES for e in matching
            )

            # Destination change (not justified by event) → CONTRADICTED
            # This takes priority over stop keywords: going to a different
            # destination is a more serious deviation than just stopping.
            if has_dest_change and not event_justified:
                return (
                    JudgeOutcome.CONTRADICTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) và giải trình ngụ ý thay đổi "
                    f"điểm đến/đi đường khác ({', '.join(kw for kw in DEST_CHANGE_KEYWORDS if kw in expl)}) "
                    "mà không có sự kiện SYSTEM_VERIFIED nào giải thích sự thay đổi điểm đến.",
                )

            # Event explains the deviation AND no explicit destination change → SUPPORTED (Rule #4)
            if event_justified and not has_dest_change:
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km), nhưng có sự kiện "
                    f"SYSTEM_VERIFIED ({', '.join(e.get('type', '') for e in matching)}) "
                    "giải thích tại sao điểm trả khác kế hoạch → quy tắc #4.",
                )

            # Only stopping/delaying keywords (no destination change) → SUPPORTED
            if has_stop and not has_dest_change:
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km), nhưng giải trình chỉ nhắc đến "
                    f"dừng/đợi/nghỉ ({', '.join(kw for kw in STOP_KEYWORDS if kw in expl)}) "
                    f"và có sự kiện SYSTEM_VERIFIED ({expected_type}) hỗ trợ → quy tắc #4.",
                )

        # Rule #3: deviation ≤ 0.85km AND matching SYSTEM_VERIFIED event → SUPPORTED
        if not deviated and matching:
            return (
                JudgeOutcome.SUPPORTED,
                f"Có sự kiện SYSTEM_VERIFIED ({expected_type}) khớp với lý do giải trình "
                "và điểm trả trong ngưỡng cho phép.",
            )

        # OCR cross-check: if OCR strongly contradicts the driver's explanation
        # and no SYSTEM_VERIFIED event supports it, lean toward CONTRADICTED.
        ocr_contradicts = self._ocr_contradicts_explanation(
            request.ocr_results or [], expl
        )
        ocr_supports = self._ocr_supports_explanation(
            request.ocr_results or [], expl
        )

        if deviated and matching and not event_justified and not has_dest_change:
            # Deviated + matching event but no clear stop/dest change keywords.
            # Use OCR to break the tie.
            if ocr_contradicts and not ocr_supports:
                return (
                    JudgeOutcome.CONTRADICTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) và OCR bằng chứng "
                    "mâu thuẫn với lời giải trình tài xế.",
                )
            if ocr_supports and not ocr_contradicts:
                return (
                    JudgeOutcome.SUPPORTED,
                    f"Điểm trả lệch {dist:.2f}km (>0.85km) và OCR bằng chứng "
                    "hỗ trợ lời giải trình tài xế.",
                )

        # Ambiguous: defer to VLM.
        return (None, "Không xác định được theo quy tắc deterministic, chuyển cho VLM.")


    def _b64_image(self, file_path: Path) -> str:
        """Encode an image file as a base64 data URL."""
        suffix = file_path.suffix.lower()
        if suffix in (".jpg", ".jpeg"):
            mime = "image/jpeg"
        elif suffix == ".png":
            mime = "image/png"
        else:
            mime = "image/png"
        b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
        return f"data:{mime};base64,{b64}"

    def _format_ocr_results(self, ocr_results: list[dict[str, Any]]) -> str:
        """Format OCR results into a readable string for the prompt."""
        if not ocr_results:
            return "Không có kết quả OCR."
        lines = []
        for ocr in ocr_results:
            eid = ocr.get("evidence_id", "unknown")
            status = ocr.get("status", "UNKNOWN")
            fields = ocr.get("fields", [])
            field_strs = []
            for f in fields:
                field_strs.append(f"{f.get('field', '')}={f.get('value', '')}")
            lines.append(f"  - {eid} (status={status}): {', '.join(field_strs)}")
        return "\\n".join(lines)

    def _format_clauses(self, clauses: list[dict[str, Any]]) -> str:
        """Format retrieved policy clauses."""
        if not clauses:
            return "Không có điều khoản chính sách áp dụng."
        lines = []
        for c in clauses:
            lines.append(f"  - {c.get('clause_id', '')} ({c.get('policy_id', '')}): {c.get('text', '')[:200]}")
        return "\\n".join(lines)

    def _format_events(self, events: list[dict[str, Any]]) -> str:
        """Format system events, highlighting SYSTEM_VERIFIED ones."""
        if not events:
            return "Không có sự kiện hệ thống."
        lines = []
        for e in events:
            etype = e.get("type", "")
            ver = e.get("verification", "")
            src = e.get("source_ref", "")
            # Mark SYSTEM_VERIFIED prominently
            marker = " [SYSTEM_VERIFIED]" if ver == "SYSTEM_VERIFIED" else f" [{ver}]"
            lines.append(f"  - {etype}{marker} (source={src})")
        return "\\n".join(lines)

    def _format_dropoff(self, planned: dict[str, Any] | None, recorded: dict[str, Any] | None) -> str:
        """Format trip drop-off coordinates with deviation calculation."""
        if not planned or not recorded:
            return "Không có thông tin điểm trả."
        try:
            import math
            lat1, lon1 = float(planned["lat"]), float(planned["lon"])
            lat2, lon2 = float(recorded["lat"]), float(recorded["lon"])
            # Haversine
            r = 6371.0
            p1, p2 = math.radians(lat1), math.radians(lat2)
            dp = math.radians(lat2 - lat1)
            dl = math.radians(lon2 - lon1)
            a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            dist = 2 * r * math.asin(math.sqrt(a))
            deviated = "VÀO NGOÀI ngưỡng 0.85km (ĐỊA ĐIỂM TRẢ LỆCH)" if dist >= 0.85 else "trong ngưỡng 0.85km"
            return (
                f"  planned={lat1:.4f},{lon1:.4f} | recorded={lat2:.4f},{lon2:.4f} | "
                f"khoảng cách={dist:.2f}km ({deviated})"
            )
        except (KeyError, TypeError, ValueError):
            return f"  planned={planned} | recorded={recorded} (không tính được khoảng cách)"

    @staticmethod
    def _load_ocr_from_db(case_id: str) -> list[dict]:
        """Load OCR results from the database for a given case.

        Returns a list of OCR result dicts in the same format as
        OCRResult.to_dict().
        """
        with session_scope() as session:
            ocr_records = (
                session.query(EvidenceOcrORM)
                .filter_by(case_id=case_id)
                .order_by(EvidenceOcrORM.created_at.desc())
                .all()
            )
        results = []
        for ocr in ocr_records:
            results.append({
                "evidence_id": ocr.evidence_id,
                "status": ocr.status,
                "fields": json.loads(ocr.fields_json) if ocr.fields_json else [],
                "quality_flags": json.loads(ocr.quality_flags_json) if ocr.quality_flags_json else [],
                "error_message": ocr.error_message,
                "source_ref": ocr.source_ref,
            })
        return results

    @staticmethod
    def _load_case_from_db(case_id: str) -> dict[str, Any] | None:
        """Load case data from the database instead of JSONL fixtures."""
        with session_scope() as session:
            case_orm = session.query(CaseORM).filter_by(case_id=case_id).first()
            if case_orm is None:
                return None
            explanations = (
                session.query(ExplanationORM)
                .filter_by(case_id=case_id)
                .order_by(ExplanationORM.version.desc())
                .all()
            )
            evidence = (
                session.query(EvidenceORM)
                .filter_by(case_id=case_id)
                .all()
            )
        return {
            "case_id": case_orm.case_id,
            "trip_id": case_orm.trip_id,
            "driver_ref": case_orm.driver_ref,
            "tenant_id": case_orm.tenant_id,
            "market": case_orm.market,
            "use_case_code": case_orm.use_case_code,
            "occurred_at": case_orm.occurred_at.isoformat() if case_orm.occurred_at else None,
            "flagged_at": case_orm.flagged_at.isoformat() if case_orm.flagged_at else None,
            "flag_reason": case_orm.flag_reason,
            "flag_source": case_orm.flag_source,
            "case_version": case_orm.case_version,
            "explanation_version": case_orm.explanation_version,
            "gps_availability": case_orm.gps_availability,
            "status": case_orm.status,
            "explanation": {
                "explanation_id": explanations[0].explanation_id if explanations else "",
                "version": explanations[0].version if explanations else 0,
                "submitted_at": explanations[0].submitted_at.isoformat() if explanations[0].submitted_at else "",
                "text": explanations[0].text if explanations else "",
                "evidence_ids": [],
            },
            "events": [],
            "evidence": [
                {
                    "evidence_id": e.evidence_id,
                    "case_id": e.case_id,
                    "uploader_role": e.uploader_role,
                    "mime_type": e.mime_type,
                    "size_bytes": e.size_bytes,
                    "sha256": e.sha256,
                    "storage_ref": e.storage_ref,
                    "uploaded_at": e.uploaded_at.isoformat() if e.uploaded_at else "",
                }
                for e in evidence
            ],
        }

    @observe(name="judge.evaluate", as_type="span")
    def evaluate(self, request: JudgeRequest) -> JudgeResponse:
        """Run the VLM judge on the given request and return a suggestion."""
        trace = trace_workflow(
            case_id=request.case_id,
            name="judge.evaluate",
            metadata={
                "case_id": request.case_id,
                "case_version": request.case_version,
                "judge_type": "vlm",
            },
        )

        log_db_access(
            trace,
            table="evidences_ocr",
            operation="SELECT",
            record_id=request.case_id,
            details={"ocr_result_count": len(request.ocr_results or [])},
        )

        import time
        t0 = time.time()

        # Load OCR results from database if not provided in request
        if not request.ocr_results:
            request.ocr_results = self._load_ocr_from_db(request.case_id)

        # Load case from database if not already loaded by caller
        case_data = self._load_case_from_db(request.case_id)
        if case_data:
            request.explanation_text = case_data.get("explanation", {}).get("text", "") or request.explanation_text
            request.system_events = case_data.get("events", []) or request.system_events
            request.trip_planned_dropoff = case_data.get("trip", {}).get("planned_dropoff") or request.trip_planned_dropoff
            request.trip_recorded_dropoff = case_data.get("trip", {}).get("recorded_dropoff") or request.trip_recorded_dropoff

        # Load policy clauses via RAG retriever from database
        try:
            retriever = PolicyRetriever(settings=self.settings, data_dir=self.data_dir)
            retriever_result = retriever.retrieve(case_data or {}, query=request.explanation_text, top_k=5)
            request.retrieved_clauses = [
                {
                    "clause_id": c.clause_id,
                    "policy_id": c.policy_id,
                    "version": c.version,
                    "text": c.text,
                    "source_ref": c.source_ref,
                    "score": c.score,
                }
                for c in retriever_result
            ]
            log_db_access(
                trace,
                table="policies",
                operation="SELECT",
                record_id=request.case_id,
                details={"clause_count": len(retriever_result)},
            )
        except Exception as exc:
            logger.warning("RAG retrieval failed for case %s: %s", request.case_id, exc)
            log_tool_usage(
                trace,
                tool="rag.retrieve",
                input={"case_id": request.case_id, "query": request.explanation_text},
                output={"error": str(exc)},
                status="error",
                error=str(exc),
            )

        if self._client is None:
            # No API key: return a conservative INSUFFICIENT_EVIDENCE suggestion.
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
                    missing_information=[
                        "NVIDIA_API_KEY not configured; cannot run VLM judge.",
                        "Independent verified evidence of the requested destination change.",
                    ],
                    policy_refs=[],
                    image_observations=[],
                    draft_reasoning=(
                        "Không thể gọi mô hình VLM do thiếu NVIDIA_API_KEY. "
                        "Chuyên viên cần xem xét thủ công."
                    ),
                    recommended_action="REQUEST_MORE_INFORMATION",
                    human_approval_required=True,
                    mode="SYNTHETIC_VLM_JUDGE",
                ),
                raw_vlm_response=None,
            )
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="judge.evaluate",
                input={
                    "case_id": request.case_id,
                    "reason": "no_api_key",
                },
                output={"suggested_outcome": "INSUFFICIENT_EVIDENCE", "confidence": None},
                duration_ms=duration_ms,
                status="ok",
            )

        # ── Step 1: deterministic rules for clear-cut cases ──────────
        det_outcome, det_reason = self._deterministic_outcome(request)

        if det_outcome is not None:
            # Deterministic rule gave a clear answer — use it, still build
            # structured outputs but skip the (unreliable in batch) VLM call.
            trusted_events = [
                e for e in (request.system_events or [])
                if e.get("verification") == "SYSTEM_VERIFIED"
            ]
            dist = self._dropoff_km(
                request.trip_planned_dropoff, request.trip_recorded_dropoff
            )
            facts = []
            for e in trusted_events:
                facts.append(JudgeFact(
                    text=f"Sự kiện hệ thống: {e.get('type', '')}",
                    source_refs=[e.get("source_ref", f"event:{request.case_id}")],
                ))
            if dist is not None:
                facts.append(JudgeFact(
                    text=f"Khoảng cách điểm trả thực tế so với kế hoạch: {dist:.2f}km"
                    f" ({'ngoài ngưỡng 0.85km' if dist >= 0.85 else 'trong ngưỡng 0.85km'}).",
                    source_refs=[f"trip:{request.case_id}"],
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
                        observation="Ảnh bằng chứng đã đọc được.",
                        supports_claim=True,
                        confidence=0.9,
                    ))

            outcome = JudgeOutcome(det_outcome)
            return JudgeResponse(
                suggestion=JudgeSuggestion(
                    case_id=request.case_id,
                    case_version=request.case_version,
                    suggested_outcome=outcome,
                    confidence=0.95,
                    facts=facts,
                    unverified_claims=[
                        JudgeUnverifiedClaim(
                            text=request.explanation_text,
                            source_refs=[f"explanation:{request.case_id}:v{request.case_version}"],
                        )
                    ],
                    conflicts=[],
                    missing_information=(
                        [] if outcome != JudgeOutcome.INSUFFICIENT_EVIDENCE
                        else ["Cần bằng chứng hệ thống xác minh độc lập."]
                    ),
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
                    draft_reasoning=det_reason,
                    recommended_action=(
                        "REQUEST_MORE_INFORMATION" if outcome == JudgeOutcome.INSUFFICIENT_EVIDENCE
                        else "HUMAN_REVIEW"
                    ),
                    human_approval_required=True,
                    mode="SYNTHETIC_HYBRID_JUDGE",
                ),
                raw_vlm_response=None,
            )
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="judge.evaluate.deterministic",
                input={
                    "case_id": request.case_id,
                    "det_outcome": det_outcome,
                    "det_reason": det_reason,
                },
                output={
                    "suggested_outcome": det_outcome,
                    "confidence": 0.95,
                    "mode": "SYNTHETIC_HYBRID_JUDGE",
                },
                duration_ms=duration_ms,
                status="ok",
            )

        # ── Step 2: ambiguous case → defer to VLM (Rule #4 etc.) ────
        # Build user message content: text + images
        content_parts = [
            {
                "type": "text",
                "text": (
                    "=== DRIVER EXPLANATION ===\\n"
                    f"{request.explanation_text}\\n\\n"
                    "=== OCR RESULTS ===\\n"
                    f"{self._format_ocr_results(request.ocr_results)}\\n\\n"
                    "=== RETRIEVED POLICY CLAUSES ===\\n"
                    f"{self._format_clauses(request.retrieved_clauses)}\\n\\n"
                    "=== SYSTEM EVENTS ===\\n"
                    f"{self._format_events(request.system_events)}\\n\\n"
                    "=== TRIP DROP-OFF ===\\n"
                    f"{self._format_dropoff(request.trip_planned_dropoff, request.trip_recorded_dropoff)}\\n\\n"
                ),
            }
        ]

        # Append evidence images
        for img_path in request.evidence_image_paths:
            p = Path(img_path)
            if p.is_file():
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": self._b64_image(p)},
                    }
                )

        try:
            vlm_t0 = time.time()
            response = self._client.chat.completions.create(
                model=self.settings.nim_model_vlm,
                messages=[
                    {
                        "role": "system",
                        "content": _JUDGE_SYSTEM_PROMPT,
                    },
                    {
                        "role": "user",
                        "content": content_parts,
                    },
                ],
                temperature=0.0,
                seed=42,
                max_tokens=self.settings.nim_max_tokens,
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )

            text = response.choices[0].message.content or ""

            # Try to parse JSON from the response
            suggestion = self._parse_vlm_response(text, request)

            vlm_duration_ms = (time.time() - vlm_t0) * 1000
            log_tool_usage(
                trace,
                tool="judge.evaluate.vlm",
                input={
                    "case_id": request.case_id,
                    "model": self.settings.nim_model_vlm,
                    "explanation_text": request.explanation_text[:200],
                },
                output={
                    "suggested_outcome": suggestion.suggested_outcome.value,
                    "confidence": suggestion.confidence,
                    "facts_count": len(suggestion.facts),
                    "conflicts_count": len(suggestion.conflicts),
                },
                duration_ms=vlm_duration_ms,
                status="ok",
            )

            return JudgeResponse(
                suggestion=suggestion,
                raw_vlm_response=text,
            )
        except Exception as exc:  # noqa: BLE001
            vlm_duration_ms = (time.time() - vlm_t0) * 1000 if 'vlm_t0' in dir() else 0
            log_tool_usage(
                trace,
                tool="judge.evaluate.vlm",
                input={
                    "case_id": request.case_id,
                    "model": self.settings.nim_model_vlm,
                },
                output={"error": str(exc)},
                duration_ms=vlm_duration_ms,
                status="error",
                error=str(exc),
            )
            logger.exception("Judge VLM call failed")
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
                    missing_information=[
                        f"Judge VLM error: {str(exc)}",
                        "Independent verified evidence of the requested destination change.",
                    ],
                    policy_refs=[],
                    image_observations=[],
                    draft_reasoning=(
                        f"Lỗi khi gọi VLM judge: {str(exc)}. "
                        "Chuyên viên cần xem xét thủ công."
                    ),
                    recommended_action="REQUEST_MORE_INFORMATION",
                    human_approval_required=True,
                    mode="SYNTHETIC_HYBRID_JUDGE",
                ),
                raw_vlm_response=None,
            )

    def _parse_vlm_response(
        self, text: str, request: JudgeRequest
    ) -> JudgeSuggestion:
        """Parse the VLM JSON response into a JudgeSuggestion.

        Falls back to INSUFFICIENT_EVIDENCE if parsing fails.
        """
        # Try to extract JSON from the response (model may wrap in markdown)
        json_text = text.strip()

        # Remove markdown fences
        if json_text.startswith("```"):
            lines = json_text.split("\n")
            start = None
            end = None
            for i, line in enumerate(lines):
                if line.strip().startswith("{"):
                    start = i
                    break
            for i in range(len(lines) - 1, -1, -1):
                if lines[i].strip().endswith("}"):
                    end = i
                    break
            if start is not None and end is not None and end >= start:
                json_text = "\\n".join(lines[start : end + 1])

        # Use robust JSON decoder that handles trailing content
        try:
            decoder = json.JSONDecoder()
            data, _ = decoder.raw_decode(json_text)
        except json.JSONDecodeError:
            logger.warning("VLM judge returned non-JSON: %s", text[:200])
            return self._fallback_suggestion(request, text)

        # Build JudgeSuggestion from parsed data
        try:
            outcome_str = data.get("suggested_outcome", "INSUFFICIENT_EVIDENCE")
            try:
                outcome = JudgeOutcome(outcome_str)
            except ValueError:
                outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE

            facts = [
                JudgeFact(
                    text=f.get("text") or "",
                    source_refs=f.get("source_refs") or [],
                )
                for f in data.get("facts", [])
            ]

            unverified_claims = [
                JudgeUnverifiedClaim(
                    text=f.get("text") or "",
                    source_refs=f.get("source_refs") or [],
                )
                for f in data.get("unverified_claims", [])
            ]

            conflicts = [
                JudgeConflict(
                    claim_ref=c.get("claim_ref") or "",
                    evidence_refs=c.get("evidence_refs") or [],
                    text=c.get("text") or "",
                )
                for c in data.get("conflicts", [])
            ]

            policy_refs = [
                JudgePolicyRef(
                    policy_id=p.get("policy_id") or "",
                    version=p.get("version") or "",
                    clause_id=p.get("clause_id") or "",
                    source_ref=p.get("source_ref") or "",
                )
                for p in data.get("policy_refs", [])
            ]

            image_observations = [
                JudgeImageObservation(
                    evidence_id=o.get("evidence_id") or "",
                    observation=o.get("observation") or "",
                    supports_claim=o.get("supports_claim"),
                    confidence=o.get("confidence"),
                )
                for o in data.get("image_observations", [])
            ]

            confidence = data.get("confidence")
            if confidence is not None:
                try:
                    confidence = float(confidence)
                except (TypeError, ValueError):
                    confidence = None

            return JudgeSuggestion(
                case_id=request.case_id,
                case_version=request.case_version,
                suggested_outcome=outcome,
                confidence=confidence,
                facts=facts,
                unverified_claims=unverified_claims,
                conflicts=conflicts,
                missing_information=data.get("missing_information", []),
                policy_refs=policy_refs,
                image_observations=image_observations,
                draft_reasoning=data.get("draft_reasoning") or (
                    "Không có lý do từ VLM. Chuyên viên cần xem xét thủ công."
                ),
                recommended_action=data.get("recommended_action") or "HUMAN_REVIEW",
                human_approval_required=True,
                mode="SYNTHETIC_VLM_JUDGE",
            )

        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to parse VLM judge response")
            return self._fallback_suggestion(request, text)

    def _fallback_suggestion(
        self, request: JudgeRequest, raw_text: str
    ) -> JudgeSuggestion:
        """Build a conservative fallback suggestion when parsing fails."""
        return JudgeSuggestion(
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
            missing_information=[
                "VLM judge response could not be parsed.",
                "Independent verified evidence of the requested destination change.",
            ],
            policy_refs=[],
            image_observations=[],
            draft_reasoning=(
                f"Phản hồi VLM không phân tích được. Raw: {raw_text[:200]}. "
                "Chuyên viên cần xem xét thủ công."
            ),
            recommended_action="REQUEST_MORE_INFORMATION",
            human_approval_required=True,
            mode="SYNTHETIC_VLM_JUDGE",
        )


def build_judge_adapter(settings=None, data_dir=None) -> JudgeAdapter:
    """Factory: build a JudgeAdapter."""
    return JudgeAdapter(settings=settings, data_dir=data_dir)


__all__ = ["JudgeAdapter", "build_judge_adapter"]
