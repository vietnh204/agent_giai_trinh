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
import random
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.db import session_scope
from backend.db.models import CaseORM, EvidenceOcrORM, EvidenceORM, ExplanationORM, TripsORM
from backend.loaders import CaseAssembler
from backend.loaders.db_loaders import DBEventLoader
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

from backend.judge.scan_registry import (
    SCAN_REGISTRY,
    ScanResult,
    execute_scan_rule,
    get_scan_plan,
    rule_for_violation,
    violation_entry,
)

logger = logging.getLogger(__name__)

# Prompt template for the VLM judge. The model must return strict JSON.
#
# Prompt engineering best practices applied (per LLM-as-a-judge research):
#   * Chain-of-thought: model must write step-by-step reasoning BEFORE the verdict.
#   * Few-shot examples: concrete cases for each decision boundary.
#   * Non-repeating, unambiguous rules: Rule #4 is an explicit exception to Rule #1.
#   * Single output section: output rules stated once, not repeated.
_JUDGE_SYSTEM_PROMPT = """Bạn là chuyên viên thẩm định giải trình tài xế (chỉ ĐỀ XUẤT, không quyết định cuối).
Đánh giá tính ĐÚNG/SAI thực tế của LỜI GIẢI TRÌNH theo DB (SUPPORTED | CONTRADICTED | INSUFFICIENT_EVIDENCE), KHÔNG kết luận CONTRADICTED chỉ vì vi phạm chính sách/quy trình.

SUY LUẬN (viết vào "draft_reasoning" TRƯỚC khi chọn "suggested_outcome"):
Suy luận nội bộ súc tích, đi thẳng vào bằng chứng.
1. Đối chiếu NGUYÊN NHÂN CỐT LÕI với TOÀN BỘ bảng [FOUND], SYSTEM EVENTS, điểm trả và THỜI ĐIỂM VỤ VIỆC.
2. Kiểm tra MÂU THUẪN trước khi xét SUPPORTED (có mâu thuẫn trực tiếp → CONTRADICTED, không hạ xuống IE):
   - OFFLINE_MOVEMENT.3: driver_status_log status=OFFLINE, status_source="DRIVER" LUÔN bác bỏ "app tự văng/forced logout/tự nhảy Offline" (dù có SESSION_LOST/FORCED_LOGOUT); KHÔNG áp dụng bác bỏ này cho lời khai "thiết bị hỏng/GPS tắt" khi không có violation_type.
   - OFFLINE_MOVEMENT.4: driver_gps_ping chạy liên tục 40–50p (speed 35–45 km/h) trước depot_repair_order (ticket_created_at/check_in tạo sau sự kiện/muộn hàng giờ), hoặc submitted_by="DRIVER" tạo sau sự kiện, hoặc nhận trip_offer mới sau khi hủy.
   - GPS_SPOOFING: max_implied_kmh > 150 km/h (vd >1000 km/h trong 10s, provider=GPS) không có TUNNEL/GPS_QUALITY_ZONE hiệu lực trong map_context (kể cả mock_location=0).
   - IDLE_ONLINE: thời lượng ping speed=0.0 (vd 2h) hoặc có trip_offer TIMEOUT lúc idle mâu thuẫn thời gian nghỉ khai báo (vd "30p") / "không có offer".
   - PREMATURE_STATUS.4 & sync-latency: khai "bấm nhầm" khi app_event_log NO_EVENT và GPS chạy ~25 km/h xa điểm đón; trip_event event_received_at chỉ trễ vài giây (vd 5s) khi không có lỗi đồng bộ.
   - SELECTIVE_CANCEL.3: trip_offer distance_to_pickup_m lớn (vd 1200m) + cancel_reason_code="PICKUP_TOO_FAR" không có map_context TRAFFIC_JAM khớp giờ khi khai "kẹt cứng tê liệt".
   - COLLUSION: account_link SHARED_DEVICE + nhiều REFUND về tài khoản liên kết (kể cả delivery_order ghi MISSING_ITEM).
   - delivery_order.otp_result="VERIFIED" + payment_transaction SETTLED (bác bỏ "không OTP/hủy hàng"); payment_transaction SETTLED đủ tiền khớp trip_fare (bác bỏ "khách trả thiếu").
   - vehicle_registry hết hạn (inspection_valid_until < ngày chuyến không có đổi xe hiệu lực, temporary_approval_to < ngày chuyến); map_context EXPIRED_BEFORE_TRIP chỉ CONTRADICTED khi kèm bằng chứng trực tiếp ở bảng khác (vd DRIVER nhờ khách hủy / GPS xa điểm đón 3 km); account_security_log chỉ CONTRADICTED khi (face_match_score < 0.4 + liveness < 0.4) HOẶC đăng nhập thành phố khác; chat thô tục/nhờ hủy do DRIVER gửi / pin cao khi khai hết pin / cờ mock|automation|rooted|autoclick hoặc BOT_AUTO_ACCEPT response_time_ms < 200ms đều; trip_media.exif_time sau chuyến hoặc similar_media_ids_json trỏ ảnh cũ.
3. SUPPORTED nếu không có mâu thuẫn ở bảng [FOUND] nào VÀ có bằng chứng DB/hệ thống độc lập khớp nguyên nhân cốt lõi:
   - SYSTEM_VERIFIED (ROAD_CLOSURE_CONFIRMED, MAINTENANCE_VISIT_CONFIRMED...);
   - BOT_AUTO_ACCEPT.1/.2: (1) trip_offer response_time_ms dao động tự nhiên (>300ms, vd 400–2100ms) + device_info sạch (mock_location=0, rooted=0, không automation_flag/autoclick) → SUPPORTED; (2) nếu app_event_log có AUTO_ACCEPT_FEATURE_ENABLED / PLATFORM_AUTO_ACCEPT thì response_time_ms nhanh (~190–210ms) là do tính năng của nền tảng → SUPPORTED (KHÔNG gắn CONTRADICTED vì response_time_ms nhanh khi PLATFORM_AUTO_ACCEPT đang bật);
   - Sạc điện: map_context CHARGING_STATION (ACTIVE_IN_WINDOW) khớp khung giờ + driver_gps_ping có speed=0.0 tại khung giờ sạc (KHÔNG đòi hóa đơn/OCR hay depot_repair_order, không hạ IE vì xe chạy trước giờ sạc);
   - FAKE_TRIP.1: thanh toán CARD SETTLED khớp trip_route bình thường + support_case khách xác nhận 5 sao + account_link yếu (ACQUAINTANCE, không SHARED_DEVICE, không TRANSFER_IN) dù trip_event trống;
   - CUSTOMER_MISCONDUCT.2: communication_log có tin CUSTOMER chửi/đe dọa TRƯỚC tin DRIVER và tin DRIVER không chửi bới thô tục (không coi lời đáp cứng rắn như "nói chuyện cho đàng hoàng" là bác bỏ);
   - PREMATURE_STATUS.1 (accuracy_m cao/CELL + GPS_QUALITY_ZONE/rìa điểm đón); OFFER_TIMEOUT (speed ~55 km/h lúc offer hoặc PUSH_NOT_DELIVERED/FCM_UNAVAILABLE/notification_permission=DENIED — không bác bỏ vì offer khác được ACCEPT hay lệch chi tiết phụ); UNREGISTERED_VEHICLE (xe chính có depot_repair_order có check_in/check_out thực tế — KHÔNG coi check_in=NULL/chỉ có ticket_created_at là đang sửa — hoặc đổi xe PENDING/APPROVED_TEMP khớp giờ dù approval_status="PENDING"); DELIVERY_FALSE_CONFIRM.4 (MISSING_ITEM + merchant_complaint_logged=1 dù support_case trống); CUSTOMER_DATA_ABUSE (via_masked=0 chỉ là cờ vi phạm, không bác bỏ nếu DB khớp). Không hạ xuống IE chỉ vì bảng của lý do khác đang NO_EVENT.
4. INSUFFICIENT_EVIDENCE: còn lại, đặc biệt khi thiếu xác minh độc lập hoặc tín hiệu hai chiều/tự khai:
   - UNREGISTERED_VEHICLE.1: depot_repair_order có check_in=NULL & check_out=NULL (chỉ có ticket_created_at) → TUYỆT ĐỐI KHÔNG chọn SUPPORTED → INSUFFICIENT_EVIDENCE;
   - CUSTOMER_MISCONDUCT: khai khách chửi/xúc phạm qua điện thoại (CALL) và communication_log chỉ có bản ghi CALL không có transcript/nội dung → INSUFFICIENT_EVIDENCE;
   - SELECTIVE_CANCEL.8: khai sự cố sức khỏe đột xuất chỉ có support_case(created_by="DRIVER") → INSUFFICIENT_EVIDENCE (kể cả khi vẫn ONLINE hay nhận trip_offer khác sau >=15 phút: không chứng minh hay bác bỏ được lý do y tế);
   - mâu thuẫn/sai lệch chi tiết chỉ trong dữ liệu tự khai (support_case created_by="DRIVER" khác tên đồ vật) hoặc DRIVER tự hủy thiếu chat khách → IE;
   - tín hiệu hai chiều: DELIVERY_FALSE_CONFIRM có SYNC_409 cùng giờ nhưng giao lệch xa/NOT_VERIFIED; ACCOUNT_SHARING.2 có LOW_LIGHT + liveness cao nhưng face_match_score ~0.31 và không đăng nhập thành phố khác; map_context EXPIRED_BEFORE_TRIP đơn lẻ không kèm bằng chứng bảng khác; GPS_OFF PERMISSION_REVOKED khi khai máy nóng tự ngắt; account_link ACQUAINTANCE + TRANSFER_IN (tuyệt đối không SUPPORTED);
   - triệu chứng/hành động đơn lẻ (screen_on=0 + speed=0 không chứng minh "quên trong túi"; last_boot_at không lỗi crash; accuracy_m cao không GPS_QUALITY_ZONE; ảnh/OCR tự nộp không map_context sự cố), BOT_AUTO_ACCEPT 250–350ms với device_info sạch, hoặc chỉ có tín hiệu rủi ro chung. Thiếu GPS/ảnh mờ/UNREADABLE không phải CONTRADICTED.

ĐẦU RA: MỘT JSON thuần (không markdown), đúng thứ tự key:
- "draft_reasoning": chuỗi string (KHÔNG phải list), <= 80 từ tiếng Việt nêu bản ghi cụ thể (bảng:id) và kết luận
- "matched_reason_id": id lý do chuẩn hoặc null
- "suggested_outcome": "SUPPORTED" | "CONTRADICTED" | "INSUFFICIENT_EVIDENCE"
- "confidence": số 0-1
- "facts": tối đa 6 mục chính [{"text": "...", "source_refs": ["bảng:id"]}]
- "unverified_claims": [{"text": "...", "source_refs": [...]}]
- "conflicts": [{"claim_ref": "...", "evidence_refs": [...], "text": "..."}]
- "missing_information": ["..."]
- "policy_refs": tối đa 2 điều khoản [{"policy_id": "...", "version": "...", "clause_id": "...", "source_ref": "..."}]
- "image_observations": [{"evidence_id": "...", "observation": "...", "supports_claim": true|false|null, "confidence": 0-1|null}]
- "recommended_action": "HUMAN_REVIEW" | "REQUEST_MORE_INFORMATION"
Mọi fact/claim/conflict PHẢI có source_refs."""


_JUDGE_VOTES = 3  # số mẫu bỏ phiếu mỗi lần gọi model (một request, n mẫu)
_NON_TABLE_TOKENS = frozenset({"created_at", "received_at", "sent", "delivered", "displayed", "policy_config"})
_NOISY_FACT_COLS = frozenset({
    "driver_ref", "currency", "source", "map_version", "app_version",
    "os_version", "vehicle_color", "evidence_ref", "offer_ttl_sec",
    "is_background", "satellite_count",
})
_TRUNCATE_JSON_COLS = frozenset({"alternative_routes_json", "eta_series_json", "repair_items_json"})
_MAP_RELEVANCE_KEYWORDS = (
    "đường", "ngập", "tắc", "thi công", "hầm", "tòa nhà", "sạc",
    "cao ốc", "tốc độ", "khu dân cư", "bến xe", "xăng", "cấm", "phân luồng",
)


def _format_fact_kv(k: str, v: Any) -> str:
    s = re.sub(r"(\d{2}:\d{2}:\d{2})\.000000\b", r"\1", str(v))
    if k in _TRUNCATE_JSON_COLS and len(s) > 120:
        s = s[:120] + "..."
    return f"{k}={s}"


def _is_parse_failed(suggestion: JudgeSuggestion) -> bool:
    """Return True if this suggestion was produced by the non-JSON fallback parser."""
    return bool(getattr(suggestion, "_parse_failed", False))


def _as_refs(v: Any) -> list[str]:
    """VLM đôi khi trả source_refs là chuỗi thay vì list; ép về list để một trường sai không làm hỏng cả phản hồi."""
    if not v:
        return []
    return [str(x) for x in v] if isinstance(v, list) else [str(v)]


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
        self._model = self.settings.nim_model_vlm
        # JUDGE_PROVIDER=deepseek: judge gọi DeepSeek; deepseek không hỗ trợ n>1/chat_template_kwargs, và ở temperature 0 đủ ổn định nên 1 mẫu.
        self._call_kwargs: dict[str, Any] = {
            "temperature": 0.1,
            "n": 1,
            "extra_body": {
                "chat_template_kwargs": {"enable_thinking": True},
                "reasoning_budget": 1024,
            },
        }
        self._is_deepseek = False
        if self.settings.judge_provider == "deepseek" and self.settings.deepseek_api_key:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.settings.deepseek_api_key, base_url=self.settings.deepseek_base_url)
            self._model = self.settings.judge_deepseek_model
            self._is_deepseek = True
            self._call_kwargs = (
                {"temperature": 0.0}
                if "reasoner" in self._model
                else {"temperature": 0.0, "response_format": {"type": "json_object"}}
            )
        elif self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                vlm_base_url = self.settings.nim_base_url_vlm or self.settings.nvidia_base_url
                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=f"{vlm_base_url}/v1",
                    max_retries=6,  # NIM hay trả 429 khi nhiều case chạy song song; SDK tự lùi theo Retry-After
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

    # ── Reason-code classification (flag_reason → stable code) ────────────

    REASON_KEYWORDS: dict[str, list[str]] = {
        "FAKE_TRIP": ["cuốc ảo", "chuyến ảo", "tạo cuốc"],
        "APP_SYSTEM_ERROR": [
            "lỗi ứng dụng", "app crash", "ứng dụng lỗi", "lỗi app", "đồng bộ",
            "sai timestamp", "thời gian sai", "lỗi đồng bộ", "lỗi hệ thống",
        ],
        "CUSTOMER_REQUEST": [
            "khách yêu cầu", "khách hủy", "không liên lạc", "không nghe máy",
            "đổi điểm", "thay đổi điểm", "khách từ chối", "không nhận hàng",
        ],
        "DEVICE_ISSUE": [
            "hết pin", "sập nguồn", "tiết kiệm pin", "khởi động lại", "đổi máy",
            "thiết bị lỗi", "gps tắt", "quyền vị trí", "mock location",
        ],
        "ROAD_MAP_CONTEXT": [
            "đóng đường", "tắc đường", "bản đồ sai", "điểm đón khó", "khu vực hạn chế",
            "giao thông", "ô tắc", "tai nạn", "phân luồng",
        ],
        "RELATION_SHARED_NETWORK": [
            "người quen", "dùng chung", "chung mạng", "chung thiết bị",
            "chung ip", "thanh toán chung", "quan hệ",
        ],
        "VEHICLE_FLEET": [
            "xe hỏng", "hư hỏng xe", "sửa xe", "bảo dưỡng", "sự cố xe", "hết nhiên liệu",
            "hết xăng", "xe thay thế", "kiểm định", "đội xe",
        ],
        "DRIVER_BUSY_OFF_DUTY": [
            "hết ca", "nghỉ ngắn", "đang bận", "đi sạc", "đổ xăng", "đổ nhiên liệu",
            "hàng đợi", "ít khách",
        ],
        "GPS_INACCURATE": [
            "gps lệch", "gps trôi", "gps nhảy", "tọa độ nhảy", "sai vị trí gps", "tốc độ sai",
        ],
        "DRIVER_ACTION": [
            "bấm nhầm", "vô tình tắt", "quên tắt", "thao tác nhanh", "vuốt đóng",
        ],
        "EMERGENCY_SAFETY": [
            "khẩn cấp", "sức khỏe", "an toàn", "sos", "cấp cứu",
            "nguy hiểm", "đe dọa",
        ],
    }

    @classmethod
    def _classify_reason_code(cls, flag_reason: str) -> str:
        """Classify free-text flag_reason into a stable reason code.

        This is *classification* (mapping text to a code), not a ruling.
        The actual scan/ruling is delegated to the registry rule for that code.
        """
        reason_lower = (flag_reason or "").lower()
        for code, keywords in cls.REASON_KEYWORDS.items():
            if any(kw in reason_lower for kw in keywords):
                return code
        return "OTHER_UNKNOWN"

    # ── Deterministic layer: registry-based scan, no rulings ─────────────

    def _deterministic_outcome(
        self, request: JudgeRequest
    ) -> tuple[JudgeOutcome | None, str, list[JudgeFact]]:
        """Apply deterministic scan via the registry.

        Per 20_case_vi_pham_ly_do_bang_can_quet.md: rules do NOT conclude
        tài xế đúng/sai. They return evidence descriptors (table, field,
        record_id, data_status, query_window) for the specialist.

        Returns:
            (outcome_or_None, reason, facts). Outcome is always INSUFFICIENT_EVIDENCE
            (never SUPPORTED/CONTRADICTED) — the specialist decides. None means
            defer to VLM (ambiguous or human_review_required).
        """
        flag_reason = getattr(request, "_flag_reason", "") or ""
        # Loại vi phạm có trong catalog → quét đúng các bảng của nó; case cũ không có loại thì đoán theo từ khóa flag_reason.
        rule = rule_for_violation(getattr(request, "_violation_type", None), getattr(request, "_reason_id", None)) or get_scan_plan(
            self._classify_reason_code(flag_reason)
        )

        if rule is None:
            return (None, f"Không có rule cho lý do '{flag_reason}', chuyển cho VLM.", [])
        reason_code = rule.reason_code

        # Build context from the request for the scan engine.
        context = {
            "driver_ref": getattr(request, "_driver_ref", "") or "",
            "case_id": request.case_id,
            "trip_id": getattr(request, "_trip_id", "") or "",
            "order_id": getattr(request, "_order_id", "") or "",
            "from_time": getattr(request, "_from_time", None),
            "to_time": getattr(request, "_to_time", None),
        }

        results = execute_scan_rule(rule, context)

        # Turn scan results into JudgeFacts for the advisory suggestion.
        facts: list[JudgeFact] = []
        for r in results:
            if not r.source_table:  # kết quả giữ chỗ "chưa có rule": không có nguồn nên không phải fact
                continue
            refs = [f"{r.source_table}:{r.record_id}" if r.record_id else r.source_table]
            if r.evidence_value:  # giữ JudgeFact.fields nguyên vẹn; nén fact_text đưa vào prompt
                body = ", ".join(
                    _format_fact_kv(k, v)
                    for k, v in r.evidence_value.items()
                    if k not in _NOISY_FACT_COLS
                )
                fact_text = f"[{r.data_status}] {r.table}({r.record_id}): {body}"[:1600]
            else:
                fact_text = f"[{r.data_status}] {r.table}.{r.field} → {r.note}"
            facts.append(JudgeFact(
                text=fact_text, source_refs=refs, source_table=r.source_table, source_id=r.record_id,
                data_status=r.data_status, fields=r.evidence_value or None,
            ))

        # Nhãn đánh giá lời giải trình: chưa có lời giải trình thì không có gì để ủng hộ hay bác bỏ.
        if getattr(request, "_explanation_missing", not (request.explanation_text or "").strip()):
            return (
                JudgeOutcome.INSUFFICIENT_EVIDENCE,
                "Tài xế chưa nộp lời giải trình → INSUFFICIENT_EVIDENCE.",
                facts,
            )

        # If no scanned DB evidence found, only defer to VLM when SYSTEM_VERIFIED events or contradicting OCR exist.
        # Must run BEFORE rule.human_review_required so OTHER_UNKNOWN with zero DB/system evidence abstains cleanly.
        has_verified_event = any(
            (e or {}).get("verification") == "SYSTEM_VERIFIED"
            for e in (request.system_events or [])
        )
        has_contradicting_ocr = self._ocr_contradicts_explanation(
            request.ocr_results or [], request.explanation_text or ""
        )
        if (
            not facts
            or all(r.data_status in ("NO_EVENT", "SOURCE_ERROR", "NOT_COLLECTED") for r in results)
        ) and not (has_verified_event or has_contradicting_ocr):
            return (
                JudgeOutcome.INSUFFICIENT_EVIDENCE,
                "Không có bằng chứng hệ thống xác minh từ các bảng quét → INSUFFICIENT_EVIDENCE.",
                facts,
            )

        # If the rule mandates human review, never conclude here.
        if rule.human_review_required:
            return (
                None,
                f"Rule {reason_code} yêu cầu xem xét chuyên viên ({rule.group}).",
                facts,
            )

        # Evidence found but no conclusion — specialist decides.
        return (
            None,
            f"Đã quét {len(results)} bảng theo rule {reason_code}; "
            "chuyên viên xem xét bằng chứng và đưa ra quyết định.",
            facts,
        )


    def _match_reason(self, explanation: str, entry: dict[str, Any]) -> dict[str, Any] | None:
        """Bước nhẹ: chọn lý do chuẩn khớp lời giải trình để chỉ đưa các bảng liên quan vào prompt chính (ít token, ít nhiễu)."""
        listing = "\n".join(f"{r['id']}: {r['label']}" for r in entry["reasons"])
        extra = self._call_kwargs.get("extra_body")
        try:
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": "Chọn đúng MỘT id lý do giải trình chuẩn khớp nhất với lời giải trình của tài xế. Chỉ trả về id (ví dụ ABC.1), không giải thích."},
                    {"role": "user", "content": f"Lời giải trình: {explanation}\n\nDanh sách lý do:\n{listing}"},
                ],
                max_tokens=16, temperature=0.0, **({"extra_body": extra} if extra else {}),
            )
            m = re.search(r"[A-Z_]+\.\d+", resp.choices[0].message.content or "")
        except Exception:  # noqa: BLE001 — không chọn được thì dùng toàn bộ dữ liệu quét
            logger.warning("Reason matching failed for %s", entry.get("name"), exc_info=True)
            return None
        return next((r for r in entry["reasons"] if m and r["id"] == m.group(0)), None)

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
        return "\n".join(lines)

    def _format_clauses(self, clauses: list[dict[str, Any]]) -> str:
        """Format retrieved policy clauses."""
        if not clauses:
            return "Không có điều khoản chính sách áp dụng."
        lines = []
        for c in clauses:
            lines.append(f"  - {c.get('clause_id', '')} ({c.get('policy_id', '')}): {c.get('text', '')[:140]}")
        return "\n".join(lines)

    @staticmethod
    def _format_scan_facts(facts: list[JudgeFact], query_text: str = "") -> str:
        if not facts:
            return "(không có)"
        found_facts: list[JudgeFact] = []
        empty_tables: list[str] = []
        for f in facts:
            status = f.data_status
            if not status:
                m = re.match(r"^\[([A-Z_]+)\]", f.text or "")
                status = m.group(1) if m else "FOUND"
            if status in ("NO_EVENT", "SOURCE_ERROR", "NOT_COLLECTED"):
                tbl = f.source_table or (f.source_refs[0] if f.source_refs else f.text)
                if tbl and tbl not in empty_tables:
                    empty_tables.append(tbl)
            else:
                found_facts.append(f)

        map_indices = [i for i, f in enumerate(found_facts) if f.source_table == "map_context"]
        keep_map_indices: set[int] | None = None
        if len(map_indices) > 4:
            q_lower = (query_text or "").lower()
            q_words = {w for w in re.findall(r"\w+", q_lower) if len(w) >= 2}
            matched_kws = [kw for kw in _MAP_RELEVANCE_KEYWORDS if kw in q_lower]

            def _map_score(idx: int) -> tuple[int, int, int]:
                mf = found_facts[idx]
                fields = mf.fields or {}
                txt_lower = (mf.text or "").lower()
                is_active = int(
                    fields.get("validity_status") == "ACTIVE_IN_WINDOW"
                    or "validity_status=active_in_window" in txt_lower
                )
                kw_hits = sum(1 for kw in matched_kws if kw in txt_lower)
                meta_text = f"{fields.get('area_name', '')} {fields.get('context_type', '')}".lower()
                word_hits = len(q_words & set(re.findall(r"\w+", meta_text)))
                return (is_active, kw_hits, word_hits)

            ranked = sorted(map_indices, key=_map_score, reverse=True)
            keep_map_indices = set(ranked[:4])

        found_lines: list[str] = []
        for i, f in enumerate(found_facts):
            if keep_map_indices is not None and f.source_table == "map_context" and i not in keep_map_indices:
                continue
            found_lines.append(f"- {f.text} [{', '.join(f.source_refs)}]")
        if empty_tables:
            found_lines.append(f"- [NO_EVENT / KHÔNG CÓ BẢN GHI]: {', '.join(empty_tables)}")
        return "\n".join(found_lines) or "(không có)"

    def _format_events(self, events: list[dict[str, Any]]) -> str:
        """Format system events, highlighting SYSTEM_VERIFIED ones."""
        if not events:
            return "Không có sự kiện hệ thống."
        meta_keys = (
            "actor",
            "cancel_by",
            "cancel_reason_code",
            "lat",
            "lon",
            "pickup_lat",
            "pickup_lon",
            "event_created_at",
        )
        lines = []
        for e in events:
            etype = e.get("type", "")
            ver = e.get("verification", "")
            src = e.get("source_ref", "")
            # Mark SYSTEM_VERIFIED prominently
            marker = " [SYSTEM_VERIFIED]" if ver == "SYSTEM_VERIFIED" else f" [{ver}]"
            extras = [f"{k}={e[k]}" for k in meta_keys if e.get(k) is not None and e.get(k) != ""]
            if not e.get("event_created_at") and e.get("occurred_at"):
                extras.append(f"occurred_at={e['occurred_at']}")
            meta_str = f" | {', '.join(extras)}" if extras else ""
            lines.append(f"  - {etype}{marker} (source={src}){meta_str}")
        return "\n".join(lines)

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
            trip_orm = (
                session.query(TripsORM).filter_by(trip_id=case_orm.trip_id).first()
                if case_orm.trip_id
                else None
            )
        trip_data: dict[str, Any] = {}
        if trip_orm is not None:
            trip_data = {
                "trip_id": trip_orm.trip_id,
                "driver_ref": trip_orm.driver_ref,
                "started_at": trip_orm.started_at.isoformat() if trip_orm.started_at else None,
                "ended_at": trip_orm.ended_at.isoformat() if trip_orm.ended_at else None,
                "planned_dropoff": (
                    {"lat": trip_orm.planned_dropoff_lat, "lon": trip_orm.planned_dropoff_lon}
                    if trip_orm.planned_dropoff_lat is not None or trip_orm.planned_dropoff_lon is not None
                    else None
                ),
                "recorded_dropoff": (
                    {"lat": trip_orm.recorded_dropoff_lat, "lon": trip_orm.recorded_dropoff_lon}
                    if trip_orm.recorded_dropoff_lat is not None or trip_orm.recorded_dropoff_lon is not None
                    else None
                ),
                "status": trip_orm.status,
                "source_ref": trip_orm.source_ref,
            }
        # trip_event: đa số dòng có case_id NULL (sự kiện mức chuyến), nên lọc theo trip_id thay vì case_id.
        events = DBEventLoader().load_for_case({"case_id": case_id, "trip_id": case_orm.trip_id})
        return {
            "case_id": case_orm.case_id,
            "trip_id": case_orm.trip_id,
            "order_id": case_orm.order_id,
            "account_id": case_orm.account_id,
            "driver_ref": case_orm.driver_ref,
            "tenant_id": case_orm.tenant_id,
            "market": case_orm.market,
            "use_case_code": case_orm.use_case_code,
            "occurred_at": case_orm.occurred_at.isoformat() if case_orm.occurred_at else None,
            "flagged_at": case_orm.flagged_at.isoformat() if case_orm.flagged_at else None,
            "violation_from": case_orm.violation_from.isoformat() if case_orm.violation_from else None,
            "violation_to": case_orm.violation_to.isoformat() if case_orm.violation_to else None,
            "violation_type": case_orm.violation_type,
            "flag_reason": case_orm.flag_reason,
            "flag_source": case_orm.flag_source,
            "case_version": case_orm.case_version,
            "explanation_version": case_orm.explanation_version,
            "gps_availability": case_orm.gps_availability,
            "status": case_orm.status,
            "trip": trip_data,
            "explanation": {
                "explanation_id": explanations[0].explanation_id if explanations else "",
                "version": explanations[0].version if explanations else 0,
                "submitted_at": explanations[0].submitted_at.isoformat() if explanations and explanations[0].submitted_at else "",
                "text": explanations[0].text if explanations else "",
                "reason_code": explanations[0].reason_code if explanations else None,
                "evidence_ids": [],
            },
            "events": events,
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

    def _create_chat_completion(self, **kwargs: Any) -> Any:
        """Call chat.completions.create with exponential backoff on 429 and transient 502/503/504."""
        backoffs = (10.0, 20.0, 40.0, 60.0)
        for attempt in range(len(backoffs) + 1):
            try:
                return self._client.chat.completions.create(**kwargs)
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                if status is None:
                    resp = getattr(exc, "response", None)
                    status = getattr(resp, "status_code", None)
                is_rate_limit = status == 429 or type(exc).__name__ == "RateLimitError" or "429" in str(exc)
                is_transient_5xx = status in (502, 503, 504)
                if attempt >= len(backoffs) or not (is_rate_limit or is_transient_5xx):
                    raise
                delay = backoffs[attempt] + random.uniform(0.0, 2.0)
                logger.warning(
                    "Judge LLM transient error (attempt %d/%d, status=%s), retrying in %.1fs: %s",
                    attempt + 1,
                    len(backoffs),
                    status,
                    delay,
                    exc,
                )
                time.sleep(delay)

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
            # API thay giải trình rỗng bằng câu giữ chỗ, nên xét "chưa giải trình" theo DB.
            request._explanation_missing = not (case_data["explanation"]["text"] or "").strip()
            request.explanation_text = case_data.get("explanation", {}).get("text", "") or request.explanation_text
            request.system_events = case_data.get("events", []) or request.system_events
            trip_data = case_data.get("trip") or {}
            request.trip_planned_dropoff = trip_data.get("planned_dropoff") or request.trip_planned_dropoff
            request.trip_recorded_dropoff = trip_data.get("recorded_dropoff") or request.trip_recorded_dropoff
            # Context for registry-based scan (table/field to scan per reason code)
            request._driver_ref = case_data.get("driver_ref", "")
            request._trip_id = case_data.get("trip_id", "")
            request._order_id = case_data.get("order_id") or ""
            request._flag_reason = getattr(request, "_flag_reason", "") or case_data.get("flag_reason", "")
            # Cửa sổ quét = violation_from..violation_to; case cũ chưa có thì lùi về occurred_at..flagged_at.
            request._occurred_at = case_data.get("occurred_at")
            request._flagged_at = case_data.get("flagged_at")
            request._from_time = case_data.get("violation_from") or case_data.get("occurred_at")
            request._to_time = case_data.get("violation_to") or case_data.get("flagged_at")
            request._violation_type = case_data.get("violation_type", "")
            request._reason_id = case_data.get("explanation", {}).get("reason_code") or None

        # Load policy clauses via RAG retriever from database
        try:
            retriever = PolicyRetriever(settings=self.settings, data_dir=self.data_dir, use_db=True)
            retriever_result = retriever.retrieve(case_data or {}, query=request.explanation_text, top_k=3)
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

        det_outcome, det_reason, det_facts = self._deterministic_outcome(request)

        if self._client is None:
            # No API key: return a conservative INSUFFICIENT_EVIDENCE suggestion.
            return JudgeResponse(
                suggestion=JudgeSuggestion(
                    case_id=request.case_id,
                    case_version=request.case_version,
                    suggested_outcome=JudgeOutcome.INSUFFICIENT_EVIDENCE,
                    confidence=None,
                    facts=list(det_facts),
                    unverified_claims=[
                        JudgeUnverifiedClaim(
                            text=request.explanation_text,
                            source_refs=[f"explanation:{request.case_id}:v{request.case_version}"],
                        )
                    ],
                    conflicts=[],
                    missing_information=[
                        "Chưa cấu hình NVIDIA_API_KEY; không thể chạy VLM judge.",
                        "Cần bằng chứng độc lập đã được hệ thống xác minh về việc đổi điểm đến/điểm đón.",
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
        if det_outcome is not None:
            # Deterministic rule gave a clear answer — use it, still build
            # structured outputs but skip the (unreliable in batch) VLM call.
            facts = list(det_facts)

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
        # Explanation first (driver's side of the story), then flag_reason as
        # ALLEGED reason (not proven fact), then supporting evidence.
        flag_reason = getattr(request, "_flag_reason", "") or ""
        violation_type = getattr(request, "_violation_type", "") or ""
        entry = violation_entry(violation_type)
        # Không lọc cứng det_facts theo một _match_reason đơn lẻ: giữ toàn bộ dữ liệu quét để VLM đối chiếu cả bằng chứng chéo bảng.
        scan_facts = det_facts
        if entry:
            reasons_section = f"{violation_type} — {entry['name']}\n" + "\n".join(
                f"- {r['id']}: {r['label']} → đối chiếu: {', '.join(t for t in r['tables'] if t not in _NON_TABLE_TOKENS) or '(không có)'}"
                for r in entry["reasons"]
            )
        else:
            reasons_section = "(không có danh mục lý do; đối chiếu với SYSTEM EVENTS)"
        occurred_at = getattr(request, "_occurred_at", None) or "(không có)"
        from_time = getattr(request, "_from_time", None) or "(không có)"
        to_time = getattr(request, "_to_time", None) or "(không có)"
        flagged_at = getattr(request, "_flagged_at", None) or "(không có)"
        content_parts = [
            {
                "type": "text",
                "text": (
                    "=== LỜI GIẢI TRÌNH CỦA TÀI XẾ ===\n"
                    f"{request.explanation_text}\n\n"
                    "=== LÝ DO GẮN CỜ (giả định của hệ thống, chưa chứng thực) ===\n"
                    f"{flag_reason or '(không có)'}\n\n"
                    "=== THỜI ĐIỂM VỤ VIỆC / CHUYẾN ===\n"
                    f"occurred_at={occurred_at} | violation_from={from_time} | violation_to={to_time} | flagged_at={flagged_at}\n\n"
                    "=== LOẠI VI PHẠM VÀ LÝ DO GIẢI TRÌNH CHUẨN ===\n"
                    f"{reasons_section}\n\n"
                    "=== DỮ LIỆU QUÉT TỪ DB (dữ liệu hệ thống, chưa kết luận) ===\n"
                    f"{self._format_scan_facts(scan_facts, query_text=f'{request.explanation_text} {flag_reason}')}\n\n"
                    "=== SYSTEM EVENTS ===\n"
                    f"{self._format_events(request.system_events)}\n\n"
                    "=== OCR ẢNH BẰNG CHỨNG ===\n"
                    f"{self._format_ocr_results(request.ocr_results)}\n\n"
                    "=== ĐIỀU KHOẢN CHÍNH SÁCH ===\n"
                    f"{self._format_clauses(request.retrieved_clauses)}\n\n"
                    "=== ĐIỂM TRẢ ===\n"
                    f"{self._format_dropoff(request.trip_planned_dropoff, request.trip_recorded_dropoff)}\n"
                ),
            }
        ]

        vlm_t0 = time.time()
        is_deepseek = getattr(self, "_is_deepseek", False) or (
            self.settings.judge_provider == "deepseek" and "deepseek" in (self._model or "").lower()
        )
        if "reasoner" in self._model:
            vlm_max_tokens = 6144 if is_deepseek else 16000
            retry_max_tokens = 8192 if is_deepseek else 16000
        elif is_deepseek:
            vlm_max_tokens = 1536
            retry_max_tokens = 2048
        else:
            vlm_max_tokens = max(self.settings.nim_max_tokens, 10240)
            retry_max_tokens = max(self.settings.nim_max_tokens, 12288)
        try:
            response = self._create_chat_completion(
                model=self._model,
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
                max_tokens=vlm_max_tokens,
                **self._call_kwargs,  # NIM: n=1 + enable_thinking=True
            )

            # Một mẫu đơn lẻ đổi kết luận giữa các lần chạy: lấy đa số nếu n>1, hoặc giữ 1 mẫu có thinking.
            parsed_samples = [
                (c.message.content or "", self._parse_vlm_response(c.message.content or "", request))
                for c in response.choices
            ]
            if not any(not _is_parse_failed(s) for _, s in parsed_samples):
                retry_kwargs = dict(self._call_kwargs)
                retry_kwargs["n"] = 1
                retry_kwargs["temperature"] = 0.0
                retry_response = self._create_chat_completion(
                    model=self._model,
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
                    max_tokens=retry_max_tokens,
                    **retry_kwargs,
                )
                retry_samples = [
                    (c.message.content or "", self._parse_vlm_response(c.message.content or "", request))
                    for c in retry_response.choices
                ]
                if any(not _is_parse_failed(s) for _, s in retry_samples):
                    parsed_samples = retry_samples

            text, suggestion = self._majority_vote(parsed_samples)
            suggestion.facts = list(det_facts) + list(suggestion.facts)

            vlm_duration_ms = (time.time() - vlm_t0) * 1000
            log_tool_usage(
                trace,
                tool="judge.evaluate.vlm",
                input={
                    "case_id": request.case_id,
                    "model": self._model,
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
                    "model": self._model,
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
                    facts=list(det_facts),
                    unverified_claims=[
                        JudgeUnverifiedClaim(
                            text=request.explanation_text,
                            source_refs=[f"explanation:{request.case_id}:v{request.case_version}"],
                        )
                    ],
                    conflicts=[],
                    missing_information=[
                        f"Lỗi VLM judge: {str(exc)}",
                        "Cần bằng chứng độc lập đã được hệ thống xác minh về việc đổi điểm đến/điểm đón.",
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

    @staticmethod
    def _majority_vote(samples: list[tuple[str, JudgeSuggestion]]) -> tuple[str, JudgeSuggestion]:
        """Kết luận đa số giữa các mẫu hợp lệ; loại bỏ mẫu lỗi phân tích JSON nếu còn ít nhất 1 mẫu hợp lệ."""
        valid_samples = [(t, s) for t, s in samples if not _is_parse_failed(s)]
        pool = valid_samples if valid_samples else samples
        votes = Counter(s.suggested_outcome for _, s in pool)
        top, count = votes.most_common(1)[0]
        outcome = top if count * 2 > len(pool) else JudgeOutcome.INSUFFICIENT_EVIDENCE
        for text, s in pool:  # giữ suy luận của một mẫu cùng kết luận để draft khớp nhãn
            if s.suggested_outcome == outcome:
                return text, s
        text, s = pool[0]
        note = f"Các lần đánh giá không thống nhất ({', '.join(o.value for o in votes)}) nên để INSUFFICIENT_EVIDENCE. "
        return text, s.model_copy(update={"suggested_outcome": outcome, "draft_reasoning": note + s.draft_reasoning})

    def _parse_vlm_response(
        self, text: str, request: JudgeRequest
    ) -> JudgeSuggestion:
        """Parse the VLM JSON response into a JudgeSuggestion.

        Falls back to INSUFFICIENT_EVIDENCE if parsing fails.
        """
        # Model có thể bọc JSON trong markdown fence hoặc viết lời dẫn: đọc từ dấu "{" đầu tiên, bỏ phần thừa phía sau.
        try:
            data, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
        except (ValueError, json.JSONDecodeError):
            # JSON thường hỏng ở các list phụ phía sau; kết luận và suy luận viết ở đầu vẫn dùng được.
            outcome = re.search(r'"suggested_outcome"\s*:\s*"(SUPPORTED|CONTRADICTED|INSUFFICIENT_EVIDENCE)"', text)
            if not outcome:
                logger.warning("VLM judge returned non-JSON: %s", text[:200])
                return self._fallback_suggestion(request, text)
            draft = re.search(r'"draft_reasoning"\s*:\s*("(?:[^"\\]|\\.)*"|\[.*?\])', text, re.DOTALL)
            draft_text = None
            if draft:
                try:
                    parsed_draft = json.loads(draft.group(1))
                    draft_text = (
                        "\n".join(str(x) for x in parsed_draft if x is not None)
                        if isinstance(parsed_draft, list)
                        else str(parsed_draft)
                    )
                except json.JSONDecodeError:
                    draft_text = None
            if not draft_text:
                partial_draft = re.search(r'"draft_reasoning"\s*:\s*"(.*)', text, re.DOTALL)
                if partial_draft:
                    draft_text = partial_draft.group(1).rstrip('",} \n\r\t').replace("\\n", "\n") or None
            data = {
                "suggested_outcome": outcome.group(1),
                "draft_reasoning": draft_text,
                "missing_information": ["Phản hồi VLM sai định dạng ở phần chi tiết; chỉ giữ kết luận và suy luận."],
            }

        # Build JudgeSuggestion from parsed data
        try:
            outcome_str = data.get("suggested_outcome", "INSUFFICIENT_EVIDENCE")
            try:
                outcome = JudgeOutcome(outcome_str)
            except ValueError:
                outcome = JudgeOutcome.INSUFFICIENT_EVIDENCE

            raw_facts = data.get("facts")
            facts = [
                JudgeFact(
                    text=str(f.get("text") or ""),
                    source_refs=_as_refs(f.get("source_refs")),
                )
                for f in (raw_facts if isinstance(raw_facts, list) else [])
                if isinstance(f, dict)
            ]

            raw_claims = data.get("unverified_claims")
            unverified_claims = [
                JudgeUnverifiedClaim(
                    text=str(f.get("text") or ""),
                    source_refs=_as_refs(f.get("source_refs")),
                )
                for f in (raw_claims if isinstance(raw_claims, list) else [])
                if isinstance(f, dict)
            ]

            raw_conflicts = data.get("conflicts")
            conflicts = [
                JudgeConflict(
                    claim_ref=str(c.get("claim_ref") or ""),
                    evidence_refs=_as_refs(c.get("evidence_refs")),
                    text=str(c.get("text") or ""),
                )
                for c in (raw_conflicts if isinstance(raw_conflicts, list) else [])
                if isinstance(c, dict)
            ]

            raw_policy_refs = data.get("policy_refs")
            policy_refs = [
                JudgePolicyRef(
                    policy_id=str(p.get("policy_id") or ""),
                    version=str(p.get("version") or ""),
                    clause_id=str(p.get("clause_id") or ""),
                    source_ref=str(p.get("source_ref") or ""),
                )
                for p in (raw_policy_refs if isinstance(raw_policy_refs, list) else [])
                if isinstance(p, dict)
            ]

            raw_image_obs = data.get("image_observations")
            image_observations = [
                JudgeImageObservation(
                    evidence_id=str(o.get("evidence_id") or ""),
                    observation=str(o.get("observation") or ""),
                    supports_claim=o.get("supports_claim") if isinstance(o.get("supports_claim"), bool) else None,
                    confidence=o.get("confidence"),
                )
                for o in (raw_image_obs if isinstance(raw_image_obs, list) else [])
                if isinstance(o, dict)
            ]

            confidence = data.get("confidence")
            if confidence is not None:
                try:
                    confidence = float(confidence)
                except (TypeError, ValueError):
                    confidence = None

            raw_draft = data.get("draft_reasoning")
            if isinstance(raw_draft, list):
                draft_reasoning = "\n".join(str(x) for x in raw_draft if x is not None).strip()
            elif raw_draft is not None:
                draft_reasoning = str(raw_draft).strip()
            else:
                draft_reasoning = ""
            if not draft_reasoning:
                draft_reasoning = "Không có lý do từ VLM. Chuyên viên cần xem xét thủ công."

            raw_action = data.get("recommended_action")
            if isinstance(raw_action, list):
                raw_action = raw_action[0] if raw_action else None
            recommended_action = str(raw_action) if raw_action else "HUMAN_REVIEW"

            return JudgeSuggestion(
                case_id=request.case_id,
                case_version=request.case_version,
                suggested_outcome=outcome,
                confidence=confidence,
                facts=facts,
                unverified_claims=unverified_claims,
                conflicts=conflicts,
                missing_information=_as_refs(data.get("missing_information")),
                policy_refs=policy_refs,
                image_observations=image_observations,
                draft_reasoning=draft_reasoning,
                recommended_action=recommended_action,
                human_approval_required=True,
                mode="SYNTHETIC_HYBRID_JUDGE",
            )

        except Exception as exc:  # noqa: BLE001
            logger.exception("Failed to parse VLM judge response")
            return self._fallback_suggestion(request, text)

    def _fallback_suggestion(
        self, request: JudgeRequest, raw_text: str
    ) -> JudgeSuggestion:
        """Build a conservative fallback suggestion when parsing fails."""
        suggestion = JudgeSuggestion(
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
                "Không phân tích được phản hồi của VLM judge.",
                "Cần bằng chứng độc lập đã được hệ thống xác minh về việc đổi điểm đến/điểm đón.",
            ],
            policy_refs=[],
            image_observations=[],
            draft_reasoning=(
                f"Phản hồi VLM không phân tích được. Raw: {raw_text[:200]}. "
                "Chuyên viên cần xem xét thủ công."
            ),
            recommended_action="REQUEST_MORE_INFORMATION",
            human_approval_required=True,
            mode="SYNTHETIC_HYBRID_JUDGE",
        )
        object.__setattr__(suggestion, "_parse_failed", True)
        return suggestion


def build_judge_adapter(settings=None, data_dir=None) -> JudgeAdapter:
    """Factory: build a JudgeAdapter."""
    return JudgeAdapter(settings=settings, data_dir=data_dir)


__all__ = ["JudgeAdapter", "build_judge_adapter"]
