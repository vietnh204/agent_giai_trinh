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
_JUDGE_SYSTEM_PROMPT = """Bạn là chuyên viên thẩm định giải trình tài xế cấp cao (senior compliance judge).
NHIỆM VỤ: Xem xét bằng chứng và ĐỀ XUẤT kết luận cho chuyên viên người review.
BẠN KHÔNG ĐƯỢC ra quyết định cuối cùng.

Dữ liệu đầu vào:
1. Driver explanation (văn bản giải trình của tài xế)
2. OCR results (trích xuất từ ảnh bằng chứng)
3. Policy clauses (điều khoản chính sách áp dụng)
4. Evidence images (ảnh bằng chứng dạng base64)
5. System events (sự kiện hệ thống đã xác minh SYSTEM_VERIFIED)
6. Trip planned vs recorded drop-off coordinates (tọa độ điểm trả kế hoạch vs thực tế)

QUYẾT ĐỊNH: Phải trả về MỘT đối tượng JSON duy nhất với các key:
- "suggested_outcome": "SUPPORTED" | "CONTRADICTED" | "INSUFFICIENT_EVIDENCE"
- "confidence": số 0-1 hoặc null
- "facts": [{"text": "...", "source_refs": [...] }]
- "unverified_claims": [{"text": "...", "source_refs": [...] }]
- "conflicts": [{"claim_ref": "...", "evidence_refs": [...], "text": "..." }]
- "missing_information": [...]
- "policy_refs": [{"policy_id": "...", "version": "...", "clause_id": "...", "source_ref": "..." }]
- "image_observations": [{"evidence_id": "...", "observation": "...", "supports_claim": true|false|null, "confidence": 0-1|null }]
- "draft_reasoning": "giải luận tiếng Việt cho chuyên viên"
- "recommended_action": "HUMAN_REVIEW" | "REQUEST_MORE_INFORMATION"

QUY TẬP QUYẾT ĐỊNH (ƯU TIÊN TỪ CAO ĐẾN THẤP):

QUY TẬP #1 (CAO NHẤT - KHÔNG THỂ BỊ GHI ĐÈ): Nếu điểm trả thực tế lệch quá 0.85km so với kế hoạch VÀ không có sự kiện hệ thống SYSTEM_VERIFIED nào giải thích tại sao → CONTRADICTED. QUY TẬP NÀY ƯU TIÊN CAO NHẤT, KHÔNG ĐƯỢC BỎ QUA KHÔNG GIỚI HẠN BẤT CỨ SỰ KIỆN NÀO KHÁC.

QUY TẬP #2: Nếu không có sự kiện hệ thống SYSTEM_VERIFIED nào liên quan và ảnh bằng chứng mờ/không đọc được → INSUFFICIENT_EVIDENCE.

QUY TẬP #3: Nếu có sự kiện hệ thống SYSTEM_VERIFIED khớp với lý do giải trình VÀ điểm trả không lệch >0.85km → SUPPORTED.

QUY TẬP #4: Nếu điểm trả lệch >0.85km NHƯNG có sự kiện hệ thống SYSTEM_VERIFIED giải thích tại sao điểm trả khác kế hoạch (ví dụ: WEATHER_EVENT_CONFIRMED giải thích dừng bên đường) → SUPPORTED.

CÁCH QUYẾT ĐỊNH BƯỚC BỞI BƯỚC:
   BƯỚC 1: Tính khoảng cách điểm trả thực tế so với kế hoạch. Nếu >0.85km → có dấu hiệu mâu thuẫn vị trí.
   BƯỚC 2: Kiểm tra có sự kiện hệ thống SYSTEM_VERIFIED nào giải thích sự lệch không?
      - CÓ giải thích → SUPPORTED (sự kiện giải thích tại sao điểm trả khác kế hoạch).
      - KHÔNG có giải thích → CONTRADICTED (điểm trả lệch không được giải thích).
   BƯỚC 3: Nếu điểm trả không lệch >0.85km → kiểm tra sự kiện SYSTEM_VERIFIED khớp với lý do giải trình → SUPPORTED.

VÍ DỤ CỤ THỂ:
- DEMO_C006: flag="đóng đường", ROAD_CLOSURE_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 2.33km, tài xế nói "đi đường khác" → CONTRADICTED (điểm trả lệch >0.85km, KHÔNG có sự kiện giải thích tại sao đi đường khác cách kế hoạch 2.33km).
- DEMO_C008: flag="biến đổi thời tiết", WEATHER_EVENT_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 6.12km, tài xế nói "dừng an toàn bên đường" → SUPPORTED (WEATHER_EVENT giải thích tại sao dừng bên đường, bất chấp khoảng cách).
- DEMO_C013: flag="nghỉ ngơi tài xế", DRIVER_REST_CONFIRMED SYSTEM_VERIFIED, điểm trả lệch 7.87km → SUPPORTED (DRIVER_REST_CONFIRMED giải thích tại sao dừng nghỉ, bất cập khoảng cách).

QUY TẬP ĐẦU RA:
- Chỉ trả về JSON thuần túy. KHÔNG dùng markdown code fences.
- Mọi fact/claim/conflict PHẢI có source_refs[] (evidence ID, policy clause ref, event source_ref).
- Nếu ảnh mờ/không đọc được NHƯNG có sự kiện hệ thống SYSTEM_VERIFIED hỗ trợ → vẫn SUPPORTED, ghi chú trong image_observations.
- Khi không chắc chắn nhưng có ít nhất 1 sự kiện hệ thống SYSTEM_VERIFIED liên quan → ưu tiên SUPPORTED, không phải INSUFFICIENT_EVIDENCE.
- Chỉ chọn INSUFFICIENT_EVIDENCE khi REAL LÀ KHÔNG CÓ bằng chứng hệ thống xác minh nào liên quan.
- Viết draft_reasoning bằng tiếng Việt.
QUY TẬP ĐẦU RA:
- Chỉ trả về JSON thuần túy. KHÔNG dùng markdown code fences.
- Mọi fact/claim/conflict PHẢI có source_refs[] (evidence ID, policy clause ref, event source_ref).
- Nếu ảnh mờ/không đọc được NHƯNG có sự kiện hệ thống SYSTEM_VERIFIED hỗ trợ → vẫn SUPPORTED, ghi chú trong image_observations.
- Khi không chắc chắn nhưng có ít nhất 1 sự kiện hệ thống SYSTEM_VERIFIED liên quan → ưu tiên SUPPORTED, không phải INSUFFICIENT_EVIDENCE.
- Chỉ chọn INSUFFICIENT_EVIDENCE khi REAL LÀ KHÔNG CÓ bằng chứng hệ thống xác minh nào liên quan.
- Viết draft_reasoning bằng tiếng Việt.
QUY TẬP ĐẦU RA:
- Chỉ trả về JSON thuần túy. KHÔNG dùng markdown code fences.
- Mọi fact/claim/conflict PHẢI có source_refs[] (evidence ID, policy clause ref, event source_ref).
- Nếu ảnh mờ/không đọc được NHƯNG có sự kiện hệ thống SYSTEM_VERIFIED hỗ trợ → vẫn SUPPORTED, ghi chú trong image_observations.
- Khi không chắc chắn nhưng có ít nhất 1 sự kiện hệ thống SYSTEM_VERIFIED liên quan → ưu tiên SUPPORTED, không phải INSUFFICIENT_EVIDENCE.
- Chỉ chọn INSUFFICIENT_EVIDENCE khi REAL LÀ KHÔNG CÓ bằng chứng hệ thống xác minh nào liên quan.
- Viết draft_reasoning bằng tiếng Việt.
"""


class JudgeAdapter:
    """Nemotron 3.5 VLM-based advisory judge for case assessment.

    Calls the NIM VLM API with evidence images + structured context and
    returns a JudgeSuggestion (advisory only - human approval required).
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

        try:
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
                temperature=self.settings.nim_temperature,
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
                    mode="SYNTHETIC_VLM_JUDGE",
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
