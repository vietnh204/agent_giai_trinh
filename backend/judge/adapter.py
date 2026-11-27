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
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.db import session_scope
from backend.db.models import CaseORM, EvidenceOcrORM, EvidenceORM, ExplanationORM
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
    VIOLATION_CATALOG,
    ScanResult,
    execute_scan_rule,
    get_scan_plan,
    rule_for_violation,
)

logger = logging.getLogger(__name__)

# Prompt template for the VLM judge. The model must return strict JSON.
#
# Prompt engineering best practices applied (per LLM-as-a-judge research):
#   * Chain-of-thought: model must write step-by-step reasoning BEFORE the verdict.
#   * Few-shot examples: concrete cases for each decision boundary.
#   * Non-repeating, unambiguous rules: Rule #4 is an explicit exception to Rule #1.
#   * Single output section: output rules stated once, not repeated.
_JUDGE_SYSTEM_PROMPT = """Bạn là chuyên viên thẩm định giải trình tài xế. Bạn chỉ ĐỀ XUẤT cho chuyên viên người duyệt, không quyết định cuối cùng.
Bạn đánh giá LỜI GIẢI TRÌNH của tài xế (dữ liệu hệ thống ủng hộ, bác bỏ hay chưa đủ để kết luận), KHÔNG đánh giá tài xế có vi phạm hay không.

ĐẦU VÀO: lời giải trình; lý do gắn cờ (giả định của hệ thống, chưa chứng thực); loại vi phạm kèm danh sách lý do giải trình chuẩn và bảng cần đối chiếu cho từng lý do; dữ liệu quét từ các bảng DB; sự kiện hệ thống; OCR ảnh bằng chứng; điều khoản chính sách; điểm trả kế hoạch/thực tế.

SUY LUẬN TỪNG BƯỚC (ghi vào draft_reasoning TRƯỚC khi chọn kết luận):
1. Xác định lời giải trình ứng với lý do chuẩn nào (id) và CHI TIẾT CỐT LÕI tài xế khẳng định: ai, làm gì, lúc nào, ở đâu, vì sao.
2. Đối chiếu chi tiết cốt lõi với dữ liệu quét ở các bảng của lý do đó. Soát kỹ:
   - thứ tự thời gian: tin nhắn/phiếu/lệnh có TRƯỚC hay SAU sự kiện bị gắn cờ; bản ghi tạo bù sau sự kiện;
   - hiệu lực: valid_from/valid_to, temporary_approval_from/to, hạn kiểm định so với thời điểm chuyến;
   - nguồn: actor, sender_role, status_source, verification (SYSTEM hay DRIVER);
   - con số: pin, tốc độ, accuracy_m, response_time_ms, khoảng cách, số lần lặp, số tiền và chiều dòng tiền;
   - cờ hệ thống: is_mock_flag, automation/trợ năng, thiết bị/thanh toán dùng chung;
   - hệ quả tất yếu: nếu lời khai đúng thì dữ liệu hệ thống phải trông thế nào (thời lượng, tốc độ, vị trí, mạng/thiết bị, ai thao tác, ai gửi tin, có offer hay không)? Dữ liệu trái với hệ quả đó là mâu thuẫn trực tiếp, kể cả khi tài xế không nêu con số.
3. Kết luận theo định nghĩa:
   - SUPPORTED: dữ liệu hệ thống khớp chi tiết cốt lõi về loại sự việc, thời điểm và bối cảnh, và không có dữ liệu hệ thống nào bác bỏ. Không đòi bằng chứng tuyệt đối (tọa độ chính xác, xác nhận của bên thứ ba, hóa đơn): bản ghi hệ thống đúng loại, đúng khung giờ, đúng nguồn là đủ.
   - CONTRADICTED: có ít nhất một bản ghi hệ thống mâu thuẫn trực tiếp với chi tiết cốt lõi. Đã có mâu thuẫn như vậy thì chọn CONTRADICTED, KHÔNG hạ xuống INSUFFICIENT_EVIDENCE vì còn thiếu dữ liệu phụ hay vì một phần khác của lời khai đúng. Ví dụ: tin nhắn do chính tài xế gửi chứ không phải khách; phiếu sửa tạo sau sự kiện; lệnh cấm/phê duyệt đã hết hiệu lực trước chuyến trong khi tài xế viện dẫn nó; pin còn cao khi khai hết pin; offer đã hiển thị mà không phản hồi khi khai không có offer; xe đứng yên khi khai đang chạy; tiền quay lại tài khoản liên quan; cờ mock/automation bật; thời gian phản hồi quá ngắn và đều; trạng thái OFFLINE do tài xế tự bật khi khai lỗi app; thời lượng/tốc độ/vị trí thực tế khác hẳn lời khai; khai mạng yếu hay thiết bị lỗi nhưng nhật ký cho thấy mạng và thiết bị bình thường.
   - INSUFFICIENT_EVIDENCE: không có bản ghi hệ thống nào xác nhận hay bác bỏ chi tiết cốt lõi, cụ thể: chỉ có lời khai hoặc dữ liệu do tài xế tự khai/tự báo (DRIVER_ASSERTED, status_source=DRIVER, báo cáo của tài xế); chỉ có ảnh/OCR do tài xế nộp; chỉ có tín hiệu rủi ro chung (quen biết, chuyến lặp, khu vực, sai số GPS) không nói trực tiếp về chi tiết cốt lõi; thiếu bảng/bản ghi then chốt để kiểm chứng; hoặc dữ liệu hai chiều không phân định được.

NGUYÊN TẮC:
- Chỉ dữ liệu hệ thống (SYSTEM_VERIFIED, status_source=SYSTEM, bản ghi máy chủ, giao dịch, nhật ký app) là bằng chứng. DRIVER_ASSERTED/UNVERIFIED chỉ là lời khai.
- Ảnh và OCR do tài xế tự nộp (hóa đơn, biên nhận, ảnh chụp màn hình) là bằng chứng do tài xế cung cấp, KHÔNG phải dữ liệu hệ thống: chỉ dùng để đối chiếu, không đủ để kết luận SUPPORTED khi không có bản ghi hệ thống tương ứng.
- Thiếu GPS, không có ảnh, ảnh mờ hoặc OCR UNREADABLE KHÔNG phải bằng chứng gian lận và không đủ để kết luận CONTRADICTED.
- Lý do gắn cờ là giả định của hệ thống, không dùng làm căn cứ. Việc bị gắn cờ (lệch lộ trình, hủy chuyến...) chính là điều cần giải trình, không tự bác bỏ lời giải trình. Nhưng bản ghi hệ thống thì vẫn là bằng chứng, kể cả khi nó trùng với lý do gắn cờ.
- map_context là dữ liệu bản đồ chung, chỉ lọc theo thời gian, không gắn với chuyến: chỉ dùng bản ghi có loại/tên khu vực VÀ khung hiệu lực khớp đúng điều tài xế nêu; các bản ghi khác bỏ qua, không coi là bằng chứng.
- Bỏ qua bản ghi không liên quan đến lý do tài xế nêu (sự kiện khác thời điểm, chuyến khác).
- suggested_outcome phải đúng với kết luận cuối của draft_reasoning.
- Không có danh mục lý do: đối chiếu lời giải trình với sự kiện hệ thống. Sự kiện SYSTEM_VERIFIED khớp lý do → SUPPORTED; sự kiện SYSTEM_VERIFIED bác bỏ → CONTRADICTED; không có sự kiện SYSTEM_VERIFIED liên quan → INSUFFICIENT_EVIDENCE.

ĐẦU RA: MỘT đối tượng JSON thuần (không markdown), đúng thứ tự key:
- "draft_reasoning": suy luận tiếng Việt theo bước 1-3, nêu bản ghi cụ thể (bảng, id, giá trị)
- "matched_reason_id": id lý do chuẩn hoặc null
- "suggested_outcome": "SUPPORTED" | "CONTRADICTED" | "INSUFFICIENT_EVIDENCE"
- "confidence": số 0-1
- "facts": [{"text": "...", "source_refs": ["bảng:id"]}]
- "unverified_claims": [{"text": "...", "source_refs": [...]}]
- "conflicts": [{"claim_ref": "...", "evidence_refs": [...], "text": "..."}]
- "missing_information": ["..."]
- "policy_refs": [{"policy_id": "...", "version": "...", "clause_id": "...", "source_ref": "..."}]
- "image_observations": [{"evidence_id": "...", "observation": "...", "supports_claim": true|false|null, "confidence": 0-1|null}]
- "recommended_action": "HUMAN_REVIEW" | "REQUEST_MORE_INFORMATION"
Mọi fact/claim/conflict PHẢI có source_refs.
"""


_JUDGE_VOTES = 3  # số mẫu bỏ phiếu mỗi lần gọi model (một request, n mẫu)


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
            "temperature": 0.3, "n": _JUDGE_VOTES, "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        }
        if self.settings.judge_provider == "deepseek" and self.settings.deepseek_api_key:
            from openai import OpenAI

            self._client = OpenAI(api_key=self.settings.deepseek_api_key, base_url=self.settings.deepseek_base_url)
            self._model = self.settings.judge_deepseek_model
            self._call_kwargs = {"temperature": 0.0}
        elif self.settings.nvidia_api_key:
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
        rule = rule_for_violation(getattr(request, "_violation_type", None)) or get_scan_plan(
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
            if r.evidence_value:  # nội dung dòng quét được (bỏ driver_ref lặp lại), cắt gọn để không làm phình prompt
                body = ", ".join(f"{k}={v}" for k, v in r.evidence_value.items() if k != "driver_ref")
                fact_text = f"[{r.data_status}] {r.table}({r.record_id}): {body}"[:1000]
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

        # If the rule mandates human review, never conclude here.
        if rule.human_review_required:
            return (
                None,
                f"Rule {reason_code} yêu cầu xem xét chuyên viên ({rule.group}).",
                facts,
            )

        # If no evidence found at all, abstain.
        if not facts or all(r.data_status in ("NO_EVENT", "SOURCE_ERROR", "NOT_COLLECTED") for r in results):
            return (
                JudgeOutcome.INSUFFICIENT_EVIDENCE,
                "Không có bằng chứng hệ thống xác minh từ các bảng quét → INSUFFICIENT_EVIDENCE.",
                facts,
            )

        # Evidence found but no conclusion — specialist decides.
        return (
            None,
            f"Đã quét {len(results)} bảng theo rule {reason_code}; "
            "chuyên viên xem xét bằng chứng và đưa ra quyết định.",
            facts,
        )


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
            lines.append(f"  - {c.get('clause_id', '')} ({c.get('policy_id', '')}): {c.get('text', '')[:200]}")
        return "\n".join(lines)

    @staticmethod
    def _format_scan_facts(facts: list[JudgeFact]) -> str:
        return "\n".join(f"- {f.text} [{', '.join(f.source_refs)}]" for f in facts) or "(không có)"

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
        # trip_event: đa số dòng có case_id NULL (sự kiện mức chuyến), nên lọc theo trip_id thay vì case_id.
        events = DBEventLoader().load_for_case({"case_id": case_id, "trip_id": case_orm.trip_id})
        return {
            "case_id": case_orm.case_id,
            "trip_id": case_orm.trip_id,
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
            "explanation": {
                "explanation_id": explanations[0].explanation_id if explanations else "",
                "version": explanations[0].version if explanations else 0,
                "submitted_at": explanations[0].submitted_at.isoformat() if explanations and explanations[0].submitted_at else "",
                "text": explanations[0].text if explanations else "",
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
            request.trip_planned_dropoff = case_data.get("trip", {}).get("planned_dropoff") or request.trip_planned_dropoff
            request.trip_recorded_dropoff = case_data.get("trip", {}).get("recorded_dropoff") or request.trip_recorded_dropoff
            # Context for registry-based scan (table/field to scan per reason code)
            request._driver_ref = case_data.get("driver_ref", "")
            request._trip_id = case_data.get("trip_id", "")
            # Cửa sổ quét = violation_from..violation_to; case cũ chưa có thì lùi về occurred_at..flagged_at.
            request._from_time = case_data.get("violation_from") or case_data.get("occurred_at")
            request._to_time = case_data.get("violation_to") or case_data.get("flagged_at")
            request._violation_type = case_data.get("violation_type", "")

        # Load policy clauses via RAG retriever from database
        try:
            retriever = PolicyRetriever(settings=self.settings, data_dir=self.data_dir, use_db=True)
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
        entry = VIOLATION_CATALOG.get(violation_type)
        reasons_section = (
            f"{violation_type} — {entry['name']}\n"
            + "\n".join(f"- {r['id']}: {r['label']} → đối chiếu: {', '.join(r['tables'])}" for r in entry["reasons"])
            if entry
            else "(không có danh mục lý do; đối chiếu với SYSTEM EVENTS)"
        )
        content_parts = [
            {
                "type": "text",
                "text": (
                    "=== LỜI GIẢI TRÌNH CỦA TÀI XẾ ===\n"
                    f"{request.explanation_text}\n\n"
                    "=== LÝ DO GẮN CỜ (giả định của hệ thống, chưa chứng thực) ===\n"
                    f"{flag_reason or '(không có)'}\n\n"
                    "=== LOẠI VI PHẠM VÀ LÝ DO GIẢI TRÌNH CHUẨN ===\n"
                    f"{reasons_section}\n\n"
                    "=== DỮ LIỆU QUÉT TỪ DB (dữ liệu hệ thống, chưa kết luận) ===\n"
                    f"{self._format_scan_facts(det_facts)}\n\n"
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
        try:
            response = self._client.chat.completions.create(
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
                max_tokens=16000 if "reasoner" in self._model else self.settings.nim_max_tokens,
                **self._call_kwargs,  # NIM: n=3 cần temperature > 0
            )

            # Một mẫu đơn lẻ đổi kết luận giữa các lần chạy (~1/3 case): lấy đa số của nhiều mẫu trong cùng một request.
            text, suggestion = self._majority_vote(
                [(c.message.content or "", self._parse_vlm_response(c.message.content or "", request)) for c in response.choices]
            )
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

    @staticmethod
    def _majority_vote(samples: list[tuple[str, JudgeSuggestion]]) -> tuple[str, JudgeSuggestion]:
        """Kết luận đa số giữa các mẫu; không có đa số thì INSUFFICIENT_EVIDENCE (thận trọng)."""
        votes = Counter(s.suggested_outcome for _, s in samples)
        top, count = votes.most_common(1)[0]
        outcome = top if count * 2 > len(samples) else JudgeOutcome.INSUFFICIENT_EVIDENCE
        for text, s in samples:  # giữ suy luận của một mẫu cùng kết luận để draft khớp nhãn
            if s.suggested_outcome == outcome:
                return text, s
        text, s = samples[0]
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
            draft = re.search(r'"draft_reasoning"\s*:\s*("(?:[^"\\]|\\.)*")', text)
            data = {
                "suggested_outcome": outcome.group(1),
                "draft_reasoning": json.loads(draft.group(1)) if draft else None,
                "missing_information": ["Phản hồi VLM sai định dạng ở phần chi tiết; chỉ giữ kết luận và suy luận."],
            }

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
                    source_refs=_as_refs(f.get("source_refs")),
                )
                for f in data.get("facts", [])
            ]

            unverified_claims = [
                JudgeUnverifiedClaim(
                    text=f.get("text") or "",
                    source_refs=_as_refs(f.get("source_refs")),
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
                mode="SYNTHETIC_HYBRID_JUDGE",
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
            mode="SYNTHETIC_HYBRID_JUDGE",
        )


def build_judge_adapter(settings=None, data_dir=None) -> JudgeAdapter:
    """Factory: build a JudgeAdapter."""
    return JudgeAdapter(settings=settings, data_dir=data_dir)


__all__ = ["JudgeAdapter", "build_judge_adapter"]
