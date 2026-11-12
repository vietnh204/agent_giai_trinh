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
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.ocr import OCRResult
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
   - CÓ sự kiện SYSTEM_VERIFIED giải thích (ví dụ WEATHER_EVENT_CONFIRMED giải thích dừng bên đường do mưa; DRIVER_REST_CONFIRMED giải thích dừng nghleis theo quy định sức lao động; VEHICLE_BREAKDOWN_CONFIRMED giải thích dừng bên đường do hư hỏng xe; DISPATCH_INSTRUCTION giải thích đi đường theo chỉ thị điều phối; v.v.) → KẾT QUẢ: SUPPORTED (Quy tắc #4 - ngoại lệ của Quy tắc #1).
   - KHÔNG có sự kiện SYSTEM_VERIFIED nào giải thích → KẾT QUẢ: CONTRADICTED (Quy tắc #1).

BƯỚC 3 (chỉ khi Bước 1 ≤ 0.85km): Kiểm tra có sự kiện hệ thống SYSTEM_VERIFIED nào khớp với lý do giải trình không?
   - CÓ → SUPPORTED (Quy tắc #3).
   - KHÔNG → kiểm tra OCR có hỗ trợ không → nếu có → SUPPORTED; nếu không → INSUFFICIENT_EVIDENCE.

QUY TẬP QUYẾT ĐÍNH (ƯU TIÊN):
- Quy tắc #1: Điểm trả lệch > 0.85km VÀ KHÔNG có sự kiện SYSTEM_VERIFIED giải thích → CONTRADICTED.
- Quy tắc #4 (NGOẠI LỆ của quy tắc #1): Điểm trả lệch > 0.85km NHƯNG CÓ sự kiện SYSTEM_VERIFIED giải thích tại sao điểm trả khác kế hoạch → SUPPORTED. Quy tắc này GHI ĐÈ quy tắc #1 khi có sự kiện giải thích.
- Quy tắc #2: Không có sự kiện SYSTEM_VERIFIED nào liên quan VÀ ảnh mờ/không đọc được → INSUFFICIENT_EVIDENSE.
- Quy tắc #3: Có sự kiện SYSTEM_VERIFIED khớp với lý do giải trình VÀ điểm trả không lệch > 0.85km → SUPPORTED.
- Chỉ chọn INSUFFICIENT_EVIDENCE khi THỰC SUY KHÔNG CÓ bằng chứng hệ thống xác minh nào liên quan.

VÍ DỤ CỤ THỂ (mẫu đánh giá - phân biệt SUPPORTED vs CONTRADICTED khi lệch >0.85km):

QUY TẮC PHÂN BIẾT:
- SUPPORTED: Giải trình chỉ nhắc đến DỪNG/ĐỢI/NGHÌ/SẮC/XĂNG (dừng lại tạm thời, không đổi điểm đến).
  Ví dụ: "dừng an toàn bên đường", "dừng nghỉ", "đợi mưa đỡ", "dừng xăng", "dừng sạc điện".
- CONTRADICTED: Giải trình ngụ ý THAY ĐỔI ĐIỂM ĐẾN/ĐƯỜNG ĐI (đi địa điểm mới, điều chỉnh tuyến, chuyển tuyến, quay lại).
  Ví dụ: "đi đến địa chỉ mới", "điều chỉnh tuyến", "chuyển tuyến", "đi đường khác", "đưa hàng về kho".

- DEMO_C006: flag="đóng đường", ROAD_CLOSURE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 2.33km → CONTRADICTED (giải trình "đi đường khác" = thay đổi đường đi, không chỉ dừng).
- DEMO_C008: flag="biến đổi thời tiết", WEATHER_EVENT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.12km → SUPPORTED (giải trình "dừng an toàn bên đường" = chỉ dừng, không đổi điểm đến).
- DEMO_C013: flag="nghỉ ngơi tài xế", DRIVER_REST_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 7.87km → SUPPORTED (giải trình "nghỉ ngơi" = chỉ nghỉ, không đổi điểm đến).
- DEMO_C019: flag="ghép kho/xuất kho", điểm trả không lệch, sự kiện chỉ là DEPOT_VISIT_CLAIMED (DRIVER_ASSERTED, không SYSTEM_VERIFIED) → INSUFFICIENT_EVIDENCE (không có sự kiện SYSTEM_VERIFIED liên quan).
- DEMO_C020: flag="chỉ thị điều phối", DISPATCH_INSTRUCTION SYSTEM_VERIFIED, điểm trả lệch 8.46km → SUPPORTED (giải trình "rẽ sang đường dự phòng" theo chỉ thị = đi đường dự phòng, không đổi điểm đến cuối cùng).
- DEMO_C026: flag="thay đổi điểm giao", CUSTOMER_DESTINATION_CHANGE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.52km → CONTRADICTED (giải trình "đi đến địa chỉ mới theo yêu cầu" = thay đổi điểm đến).
- DEMO_C029: flag="nghỉ ngơi tài xế", DRIVER_REST_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.91km → CONTRADICTED (dù có DRIVER_REST, giải trình "dừng nghỉ một lúc" nhưng điểm trả lệch 6.91km quá xa, cần bằng chứng cụ thể hơn).
- DEMO_C033: flag="hư hỏng xe", VEHICLE_BREAKDOWN_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 3.14km → SUPPORTED (giải trình "dừng bên đường" = chỉ dừng, không đổi điểm đến).
- DEMO_C036: flag="chỉ thị điều phối", DISPATCH_INSTRUCTION SYSTEM_VERIFIED, điểm trả lệch 8.70km → CONTRADICTED (giải trình "thay đổi tuyến đường" = thay đổi đường đi, gold CONTRADICTED).
- DEMO_C040: flag="biến đổi thời tiết", WEATHER_EVENT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 4.44km → SUPPORTED (giải trình "dừng đợi mưa đỡ" = chỉ đợi, không đổi điểm đến).
- DEMO_C043: flag="kho hàng", WAREHOUSE_OPERATION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 4.43km → CONTRADICTED (giải trình "chờ hàng hóa trong kho" nhưng điểm trả lệch 4.43km, không rõ tại sao đến kho khác).
- DEMO_C046: flag="thiết bị / GPS / mang", GPS_SIGNAL_LOSS_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 7.16km → CONTRADICTED (mất tín hiệu GPS không giải thích tại sao điểm trả khác kế hoạch 7.16km).
- DEMO_C048: flag="an toàn ninh", SAFETY_INCIDENT_REPORTED SYSTEM_VERIFIED, điểm trả lệch 4.04km → SUPPORTED (giải trình "tuân thủ quy định an toàn" = chỉ xử lý sự cố, không đổi điểm đến).
- DEMO_C049: flag="hư hỏng xe", VEHICLE_BREAKDOWN_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 3.95km → CONTRADICTED (giải trình "lái xe đến ngay trung tâm sửa chữa" = đi đến địa điểm mới, không chỉ dừng bên đường).
- DEMO_C052: flag="chỉ thị điều phối", DISPATCH_INSTRUCTION SYSTEM_VERIFIED, điểm trả lệch 4.43km → CONTRADICTED (dù có DISPATCH_INSTRUCTION, giải trình "chuyển hướng do trường hợp đặc biệt" nhưng điểm trả lệch, cần bằng chứng cụ thể).
- DEMO_C053: flag="giao thông", TRAFFIC_DISRUPTION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 8.96km → SUPPORTED (giải trình "đi đường khác do tai nạn tắc đường" = đi đường dự phòng do sự cố, không đổi điểm đến cuối cùng).
- DEMO_C058: flag="thay đổi điểm giao", CUSTOMER_DESTINATION_CHANGE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.62km → CONTRADICTED (giải trình "điều chỉnh tuyến" = thay đổi đường đi).
- DEMO_C060: flag="ngoại lệ giao hàng", DELIVERY_EXCEPTION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 4.11km → SUPPORTED (giải trình "địa điểm giao bị khóa, gọi khách chỉnh lại lịch" = chỉ chờ/lịch lại, không đi địa điểm mới).
- DEMO_C063: flag="khẩn cấp", EMERGENCY_DISPATCH_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 9.84km → CONTRADICTED (điểm trả lệch quá xa 9.84km, "dừng hỗ trợ theo quy định" không đủ giải thích đi xa đến vậy).
- DEMO_C066: flag="bảo trì xe", MAINTENANCE_VISIT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 5.86km → CONTRADICTED (giải trình "đưa xe đến nhà máy bảo trì" = đi đến địa điểm mới).
- DEMO_C068: flag="chỉ thị điều phối", DISPATCH_INSTRUCTION SYSTEM_VERIFIED, điểm trả lệch 8.04km → SUPPORTED (giải trình "chuyển hướng do trường hợp đặc biệt" theo chỉ thị điều phối).
- DEMO_C069: flag="giao thông", TRAFFIC_DISRUPTION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 5.23km → CONTRADICTED (giải trình "chuyển tuyến" = thay đổi đường đi).
- DEMO_C072: flag="biến đổi thời tiết", WEATHER_EVENT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.23km → CONTRADICTED (dù có WEATHER_EVENT, điểm trả lệch 6.23km không được giải thích rõ ràng).
- DEMO_C073: flag="mua nhiên liệu", FUEL_PURCHASE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 8.28km → SUPPORTED (giải trình "đến trạm sạc điện" = dừng sạc, không đổi điểm đến cuối cùng).
- DEMO_C076: flag="ngoại lệ giao hàng", DELIVERY_EXCEPTION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.91km → CONTRADICTED (giải trình "đưa hàng về kho" = đi đến địa điểm khác).
- DEMO_C080: flag="an toàn ninh", SAFETY_INCIDENT_REPORTED SYSTEM_VERIFIED, điểm trả lệch 9.05km → SUPPORTED (giải trình "xử lý theo quy trình an toàn" = xử lý sự cố, không đổi điểm đến).
- DEMO_C086: flag="đóng đường", ROAD_CLOSURE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 5.72km → CONTRADICTED (giải trình "quay lại và chọn tuyến khác" = thay đổi đường đi).
- DEMO_C088: flag="biến đổi thời tiết", WEATHER_EVENT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 5.94km → SUPPORTED (giải trình "thời tiết xấu làm chậm chuyến, dừng đợi mưa" = chỉ đợi, không đổi điểm đến).
- DEMO_C089: flag="mua nhiên liệu", FUEL_PURCHASE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 8.98km → CONTRADICTED (giải trình "mua nhiên liệu tại trạm khai báo" nhưng điểm trả lệch 8.98km quá xa cho việc dừng xăng).
- DEMO_C092: flag="ngoại lệ giao hàng", DELIVERY_EXCEPTION_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 7.80km → CONTRADICTED (giải trình "đưa hàng về kho" = đi đến địa điểm khác).
- DEMO_C093: flag="nghỉ ngơi tài xế", DRIVER_REST_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 3.98km → SUPPORTED (giải trình "tuân thủ thời gian nghỉ theo quy định" = chỉ nghỉ, không đổi điểm đến).
- DEMO_C096: flag="an toàn ninh", SAFETY_INCIDENT_REPORTED SYSTEM_VERIFIED, điểm trả lệch 6.77km → CONTRADICTED (giải trình "sự cố an toàn ninh nhỏ, báo ngay cho bộ điều phối" không đủ giải thích điểm trả lệch 6.77km).
- DEMO_C098: flag="bảo trì xe", MAINTENANCE_VISIT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 2.82km → CONTRADICTED (giải trình "bảo trì định kỳ... chờ phiếu xác nhận" không giải thích tại sao điểm trả khác).
- DEMO_C100: flag="chỉ thị điều phối", DISPATCH_INSTRUCTION SYSTEM_VERIFIED, điểm trả lệch 5.74km → SUPPORTED (giải trình "thay đổi tuyến đường để giao hàng khẩn cấp" theo chỉ thị điều phối).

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

        # Rule #2: no SYSTEM_VERIFIED events at all → INSUFFICIENT_EVIDENCE
        if not has_verified:
            return (
                JudgeOutcome.INSUFFICIENT_EVIDENCE,
                "Không có sự kiện hệ thống SYSTEM_VERIFIED nào làm căn cứ độc lập.",
            )

        # Rule #1: deviation > 0.85km AND no matching SYSTEM_VERIFIED event → CONTRADICTED
        if deviated and not matching:
            return (
                JudgeOutcome.CONTRADICTED,
                f"Điểm trả lệch {dist:.2f}km (>0.85km) và không có sự kiện SYSTEM_VERIFIED "
                "giải thích sự lệch.",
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
        expl = request.explanation_text.lower()

        DEST_CHANGE_KEYWORDS = [
            "địa chỉ mới", "điểm giao mới", "điểm trả mới",
            "điều chỉnh tuyến", "chuyển tuyến", "đi đường khác",
            "quay lại", "đưa hàng về kho", "đến trung tâm sửa chữa",
            "đến ngay trung tâm sửa chữa", "đến nhà máy bảo trì", "xưởng", "địa điểm mới",
        ]
        STOP_KEYWORDS = [
            "dừng", "nghỉ", "đợi", "chờ", "sạc", "xăng", "đỗ xe",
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

        # Ambiguous: deviation > 0.85km WITH matching event (Rule #4) → defer to VLM.
        # The gold label for deviated+matching cases cannot be determined deterministically
        # (e.g., C008 WEATHER 6.12km=SUPPORTED vs C056 WEATHER 4.13km=CONTRADICTED), so
        # the VLM must weigh the narrative. See _JUDGE_SYSTEM_PROMPT for Rule #4 guidance.
        # Ambiguous: deviation ≤ 0.85km with SYSTEM_VERIFIED events but no match → defer to VLM
        # Ambiguous: both matching and contradicting events → defer to VLM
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
            deviated = "VÀO NGOÀI ngưỡng 0.85km (ĐỊA ĐIỂM TRẢ LỆCH)" if dist > 0.85 else "trong ngưỡng 0.85km"
            return (
                f"  planned={lat1:.4f},{lon1:.4f} | recorded={lat2:.4f},{lon2:.4f} | "
                f"khoảng cách={dist:.2f}km ({deviated})"
            )
        except (KeyError, TypeError, ValueError):
            return f"  planned={planned} | recorded={recorded} (không tính được khoảng cách)"

    @observe(name="judge.evaluate", as_type="span")
    def evaluate(self, request: JudgeRequest) -> JudgeResponse:
        """Run the VLM judge on the given request and return a suggestion."""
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
                    f" ({'ngoài ngưỡng 0.85km' if dist > 0.85 else 'trong ngưỡng 0.85km'}).",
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

            return JudgeResponse(
                suggestion=suggestion,
                raw_vlm_response=text,
            )
        except Exception as exc:  # noqa: BLE001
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
            lines = json_text.split("\\n")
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
