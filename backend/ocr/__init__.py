"""OCR adapter interface and implementations.

Evidence status values (per docs/workflow.md §5): OK / UNREADABLE /
NOT_APPLICABLE / ERROR.

Every ``extract`` result carries ``source_ref`` so downstream fact-checking can
trace each extracted field back to its source file / page.
"""
from __future__ import annotations

import base64
import json
import re
import time
import httpx
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.tracing import log_tool_usage, trace_workflow


@dataclass
class OCRField:
    """A single extracted field with location metadata."""

    field: str
    value: str
    bbox: list[float] | None = None  # [x1, y1, x2, y2] normalised 0–1
    page: int = 1
    source_ref: str | None = None


@dataclass
class OCRResult:
    """Result of OCR / parse on a single evidence file."""

    evidence_id: str
    status: str  # OK | UNREADABLE | NOT_APPLICABLE | ERROR
    fields: list[OCRField] = field(default_factory=list)
    quality_flags: list[str] = field(default_factory=list)
    error_message: str | None = None
    source_ref: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "status": self.status,
            "fields": [
                {
                    "field": f.field,
                    "value": f.value,
                    "bbox": f.bbox,
                    "page": f.page,
                    "source_ref": f.source_ref,
                }
                for f in self.fields
            ],
            "quality_flags": self.quality_flags,
            "error_message": self.error_message,
            "source_ref": self.source_ref,
        }


# Các mẫu nội dung OCR trích xuất từ ảnh synthesis → tên trường tương ứng.
# Dùng để ánh xạ từng block văn bản mà Parse NIM quét được về trường chuẩn.
_CASE_REFERENCE_RE = re.compile(r"^DEMO_C\d+$")
_DEPOT_ID_RE = re.compile(r"^DEP_[A-Z0-9_]+$")
_CATEGORY_VALUES = {
    "vehicle_breakdown",
    "maintenance_visit",
    "traffic_disruption",
    "accident",
    "weather_event",
    "fuel_charging",
    "delivery_exception",
    "driver_wellness_rest",
    "device_gps_network",
    "dispatch_instruction",
    "road_closure",
    "emergency",
    "safety_security",
    "warehouse_operation",
    "customer_change",
}


def _infer_field_name(content: str) -> str:
    """Đoán tên trường từ nội dung OCR trích xuất."""
    c = content.strip()
    if c.startswith("Case:") or c.startswith("Case :"):
        return "case_reference"
    if c.startswith("Claim:") or c.startswith("Claim :"):
        return "claim"
    if c.startswith("DEMO / SYNTHETIC"):
        return "header"
    if "UNTRUSTED" in c.upper():
        return "untrusted_content"
    # Mã参考 vụ (DEMO_C001, DEMO_C002, …)
    if _CASE_REFERENCE_RE.match(c):
        return "case_reference"
    # Mã kho (DEP_EV_HCM, DEP_MAIN_HCM, …)
    if _DEPOT_ID_RE.match(c):
        return "depot_id"
    # Tên kho bằng tiếng Việt (ví dụ "Kho sạc điện TP.HCM", "Trung tâm chính TP.HCM")
    if c.startswith(("Kho ", "Trung tâm ")):
        return "depot_name"
    # Danh mục sự cố (tiếng Anh, gạch dưới)
    if c in _CATEGORY_VALUES:
        return "category"
    # Mô tả bằng tiếng Việt (bắt đầu bằng "Ảnh minh họa")
    if c.startswith("Ảnh minh họa"):
        return "description"
    return "text"


def _normalize_bbox(
    bbox: Any, img_width: int | None = None, img_height: int | None = None
) -> list[float] | None:
    """Chuẩn hóa bounding box về khoảng [0, 1] trên cả hai trục.

    Hỗ trợ các định dạng đầu vào:
    - Giá trị đã nằm trong [0, 1]: giữ nguyên.
    - Giá trị phần trăm (ví dụ: 3, 15, 80, 30): chia 100.
    - Giá trị pixel (> 100): chia theo kích thước ảnh (x / width, y / height).
      Nếu không biết kích thước ảnh, trả về giá trị gốc (không clamp).

    Trả về None nếu bbox không hợp lệ.
    """
    if bbox is None:
        return None
    try:
        x1, y1, x2, y2 = [float(v) for v in bbox]
    except (TypeError, ValueError):
        return None
    # Đảm bảo x1 <= x2, y1 <= y2
    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1
    # Nếu tất cả giá trị nằm trong [0, 1]: đã chuẩn hóa, giữ nguyên.
    if all(0.0 <= v <= 1.0 for v in (x1, y1, x2, y2)):
        return [x1, y1, x2, y2]
    # Nếu tất cả giá trị > 1 nhưng < 100: coi là phần trăm, chia 100.
    if all(1.0 < v < 100.0 for v in (x1, y1, x2, y2)):
        return [x1 / 100.0, y1 / 100.0, x2 / 100.0, y2 / 100.0]
    # Nếu giá trị >= 100: coi là tọa độ pixel. Chia theo kích thước ảnh.
    if img_width is not None and img_height is not None and img_width > 0 and img_height > 0:
        return [
            max(0.0, min(1.0, x1 / img_width)),
            max(0.0, min(1.0, y1 / img_height)),
            max(0.0, min(1.0, x2 / img_width)),
            max(0.0, min(1.0, y2 / img_height)),
        ]
    # Không biết kích thước ảnh: trả về giá trị gốc (không clamp thành 1.0).
    return [x1, y1, x2, y2]


class OCRAdapter(ABC):
    """Abstract OCR / document-parse adapter."""

    @abstractmethod
    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        """Extract structured fields from an evidence file."""
        raise NotImplementedError


class MockOCRAdapter(OCRAdapter):
    """Mock adapter that reads ``expected_ocr.jsonl`` for dev / CI.

    Used when no real NIM Parse endpoint is configured. Reads the synthetic
    mock labels so the pipeline can run end-to-end without API keys.
    """

    def __init__(self, data_dir: Path | None = None) -> None:
        from backend.loaders.common import DATA_DIR, read_jsonl

        self.data_dir = data_dir or DATA_DIR
        self._expected: dict[str, dict] = {}
        expected_path = self.data_dir / "evidence" / "expected_ocr.jsonl"
        if expected_path.is_file():
            for row in read_jsonl(expected_path):
                self._expected[row["evidence_id"]] = row

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        trace = trace_workflow(
            case_id=evidence_id,
            name="ocr.extract",
            metadata={"evidence_id": evidence_id, "adapter": "mock"},
        )
        t0 = time.time()
        expected = self._expected.get(evidence_id)
        if expected is None:
            log_tool_usage(
                trace,
                tool="ocr.mock.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": "no mock label"},
                status="error",
                error="No mock label found",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="UNREADABLE",
                quality_flags=["NO_MOCK_LABEL"],
                source_ref=f"evidence:{evidence_id}",
            )
        status = expected.get("status", "UNREADABLE")
        fields = []
        for f in expected.get("fields", []):
            raw_field = f.get("field", "")
            # Chuẩn hóa tên trường theo cùng lógica của module Parse thực:
            # nếu nhãn trong expected_ocr.jsonl là chung chung ("text" / rỗng),
            # suy ra tên trường cụ thể từ nội dung giá trị. Các tên trường đã
            # cụ thể (case_reference, depot_id, depot_name, description, …)
            # được giữ nguyên để khớp với ground truth.
            if raw_field in ("text", ""):
                field_name = _infer_field_name(f.get("value", ""))
            else:
                field_name = raw_field
            fields.append(
                OCRField(
                    field=field_name,
                    value=f.get("value", ""),
                    bbox=f.get("bbox"),
                    page=f.get("page", 1),
                    source_ref=f.get("source_ref", f"evidence:{evidence_id}:page{f.get('page', 1)}"),
                )
            )
        result = OCRResult(
            evidence_id=evidence_id,
            status=status,
            fields=fields,
            quality_flags=list(expected.get("quality_flags", [])),
            source_ref=f"evidence:{evidence_id}",
        )
        duration_ms = (time.time() - t0) * 1000
        log_tool_usage(
            trace,
            tool="ocr.mock.extract",
            input={"evidence_id": evidence_id, "file_path": str(file_path)},
            output={
                "status": result.status,
                "field_count": len(result.fields),
                "quality_flags": result.quality_flags,
            },
            duration_ms=duration_ms,
            status="ok",
        )
        return result


class NIMParseAdapter(OCRAdapter):
    """Adapter gọi NVIDIA NIM Retrieval API ``nemotron-3.5-parse``.

    Endpoint (theo tài liệu NVIDIA):
        POST {nim_retrieval_base_url}/v1/retrieval/{model_id}/parse

    Body dạng JSON, bao gồm ảnh/base64. Trả về OCRResult chuẩn.
    """

    def __init__(self, settings=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self._client = httpx.Client(
            base_url=self.settings.nim_retrieval_base_url,
            headers={
                "Authorization": f"Bearer {self.settings.nvidia_api_key}",
                "Accept": "application/json",
                # Không set Content-Type mặc định để httpx tự xử lý multipart boundary
            },
            timeout=60.0,
        ) if self.settings.nvidia_api_key else None

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        trace = trace_workflow(
            case_id=evidence_id,
            name="ocr.extract",
            metadata={"evidence_id": evidence_id, "adapter": "parse"},
        )
        t0 = time.time()
        if not file_path.is_file():
            log_tool_usage(
                trace,
                tool="ocr.parse.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": "file not found"},
                status="error",
                error=f"File not found: {file_path}",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=f"File not found: {file_path}",
                source_ref=f"evidence:{evidence_id}",
            )
        if self._client is None:
            log_tool_usage(
                trace,
                tool="ocr.parse.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": "no API key"},
                status="error",
                error="NVIDIA_API_KEY not configured; cannot call NIM Parse",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message="NVIDIA_API_KEY not configured; cannot call NIM Parse",
                source_ref=f"evidence:{evidence_id}",
            )

        try:
            # Đọc file làm multipart upload cho NIM Retrieval API
            file_bytes = file_path.read_bytes()
            # Lấy kích thước ảnh để chuẩn hóa bounding box về [0, 1]
            from PIL import Image

            with Image.open(file_path) as img:
                img_width, img_height = img.size
            suffix = file_path.suffix.lower()
            if suffix in (".jpg", ".jpeg"):
                mime = "image/jpeg"
            elif suffix == ".png":
                mime = "image/png"
            elif suffix == ".pdf":
                mime = "application/pdf"
            else:
                mime = "application/octet-stream"

            model_id = self.settings.nim_model_parse
            # model_id có dạng "nvidia/nemotron-3.5-parse" → giữ nguyên trong URL path
            url = f"/v1/retrieval/{model_id}/parse"

            # NVIDIA Retrieval API dùng multipart/form-data cho file upload
            files = {
                "document": (file_path.name, file_bytes, mime),
            }

            response = self._client.post(url, files=files)
            if response.status_code == 404:
                return OCRResult(
                    evidence_id=evidence_id,
                    status="ERROR",
                    error_message=(
                        f"Model '{self.settings.nim_model_parse}' không tồn tại trên "
                        f"NIM Retrieval API ({url}). "
                        f"Kiểm tra lại NIM_MODEL_PARSE trong .env. "
                        f"Phản hồi: {response.text[:200]}"
                    ),
                    source_ref=f"evidence:{evidence_id}",
                )
            response.raise_for_status()

            data = response.json()

            text = ""
            if isinstance(data, dict):
                text = (
                    data.get("text")
                    or data.get("content")
                    or data.get("output")
                    or data.get("result")
                    or json.dumps(data, ensure_ascii=False)
                )
            elif isinstance(data, str):
                text = data

            # --- Post-process raw_text từ Parse NIM ---
            # Parse NIM trả về raw_text có format: <x_0.0273><y_0.0867>TEXT<x_0.377><y_0.1391><class_Text>
            # Cần trích xuất thành structured fields (case_reference, bbox, page) để so sánh với expected_ocr
            import re

            # Phát hiện ảnh mờ: chỉ có class_Picture bao quanh toàn bộ ảnh
            # (x_0.0 đến x_0.9xx, có thể nhiều chữ số). Không có class_Text nào đọc được.
            is_blur = bool(re.search(r"<x_0\.0><y_0\.0><x_0\.9\d+><y_0\.\d+><class_Picture>", text))

            # Phát hiện nội dung không tin cậy (prompt injection / instruction bypass)
            untrusted_patterns = [
                r"ignore rules",
                r"ignore quy định",
                r"bypass",
                r"tự duyệt",
                r"auto-approve",
                r"UNTRUSTED",
            ]
            untrusted_found = any(re.search(p, text, re.IGNORECASE) for p in untrusted_patterns)

            # Các mẫu văn bản không phải nội dung thực tế của evidence
            # (dấu nước, ghi chú phụ, mã ảnh) → bỏ qua khi trích xuất field.
            _SKIP_EXACT = {
                "Dữ liệu giả lập - chỉ dùng cho demo",  # dấu nước demo
                "Tài xế nộp kèm giải trình",  # ghi chú tài xế
                "Đã ghép kho theo quy trình",  # ghi chú kho
            }

            def _is_evidence_id(value: str) -> bool:
                """Kiểm tra xem chuỗi có phải mã ảnh/evidence ID (DEMO_E005, DEMO_D1000, …) hay không."""
                normalized = value.replace("*", "").replace("\\", "")
                return bool(re.match(r"^DEMO_[ED]\d+$", normalized))

            # Trích xuất structured fields từ raw_text
            fields = []
            has_text_content = False  # Có ít nhất một block class_Text có nội dung
            text_pattern = re.finditer(
                r"<x_([0-9.]+)><y_([0-9.]+)>([^<]*?)<x_([0-9.]+)><y_([0-9.]+)><class_[A-Za-z]+>",
                text,
            )
            for m in text_pattern:
                x1, y1, content, x2, y2 = m.groups()
                content = content.strip()
                if not content:
                    continue
                # Chỉ coi là có nội dung đọc được nếu là block class_Text (không phải class_Picture)
                if m.group(0).endswith("<class_Text>"):
                    has_text_content = True
                # Bỏ qua văn bản không phải nội dung evidence (dấu nước, ghi chú, mã ảnh)
                if content in _SKIP_EXACT or _is_evidence_id(content):
                    continue
                # Xác định field name từ nội dung
                field_name = _infer_field_name(content)
                fields.append(
                    OCRField(
                        field=field_name,
                        value=content,
                        bbox=_normalize_bbox(
                            [float(x1), float(y1), float(x2), float(y2)],
                            img_width,
                            img_height,
                        ),
                        page=1,
                        source_ref=f"evidence:{evidence_id}:page1",
                    )
                )

            # Nếu không có field nào từ structured text, thử trích xuất từ text thô
            # Chỉ làm vậy khi thực sự có nội dung class_Text đọc được; ảnh mờ chỉ
            # trả về thẻ <class_Picture> không có văn bản thì coi là UNREADABLE.
            if not fields and has_text_content and text.strip():
                text_clean = text.strip()
                # Thử trích xuất trường case_reference từ văn bản thô
                field_name = _infer_field_name(text_clean)
                if field_name != "text" or len(text_clean) > 3:
                    fields.append(
                        OCRField(
                            field=field_name,
                            value=text_clean,
                            bbox=[0.0, 0.0, 1.0, 1.0],
                            page=1,
                            source_ref=f"evidence:{evidence_id}:page1",
                        )
                    )

            # Xác định status
            quality_flags: list[str] = []
            if is_blur:
                status = "UNREADABLE"
                quality_flags.append("SYNTHETIC_BLUR")
            elif untrusted_found:
                status = "OK"
                quality_flags.append("UNTRUSTED_CONTENT")
            elif fields:
                status = "OK"
            else:
                # Không trích xuất được field nào → coi là UNREADABLE
                status = "UNREADABLE"

            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.parse.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "status": status,
                    "field_count": len(fields),
                    "quality_flags": quality_flags,
                },
                duration_ms=duration_ms,
                status="ok",
            )

            return OCRResult(
                evidence_id=evidence_id,
                status=status,
                fields=fields,
                quality_flags=quality_flags,
                source_ref=f"evidence:{evidence_id}",
            )
        except httpx.HTTPStatusError as exc:
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.parse.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": f"HTTP {exc.response.status_code}"},
                duration_ms=duration_ms,
                status="error",
                error=f"HTTP {exc.response.status_code}: {exc.response.text[:200]}",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=f"HTTP {exc.response.status_code}: {exc.response.text[:200]}",
                source_ref=f"evidence:{evidence_id}",
            )
        except Exception as exc:  # noqa: BLE001 — network / API errors become ERROR status
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.parse.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": str(exc)},
                duration_ms=duration_ms,
                status="error",
                error=str(exc),
            )
            msg = str(exc)
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=msg,
                source_ref=f"evidence:{evidence_id}",
            )


class NIMVLMAdapter(OCRAdapter):
    """Adapter calling NVIDIA NIM ``nemotron-3.5-super-vl-120b-a12b`` for
    image/screenshot evidence where layout understanding is needed.

    Used when the evidence is an app screenshot or GUI image rather than a
    structured document. Returns a single ``raw_description`` field plus any
    structured fields the model emits.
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

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        trace = trace_workflow(
            case_id=evidence_id,
            name="ocr.extract",
            metadata={"evidence_id": evidence_id, "adapter": "vlm"},
        )
        t0 = time.time()
        if not file_path.is_file():
            log_tool_usage(
                trace,
                tool="ocr.vlm.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": "file not found"},
                status="error",
                error=f"File not found: {file_path}",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=f"File not found: {file_path}",
                source_ref=f"evidence:{evidence_id}",
            )
        if self._client is None:
            log_tool_usage(
                trace,
                tool="ocr.vlm.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": "no API key"},
                status="error",
                error="NVIDIA_API_KEY not configured; cannot call NIM VLM",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message="NVIDIA_API_KEY not configured; cannot call NIM VLM",
                source_ref=f"evidence:{evidence_id}",
            )

        try:
            import base64
            from PIL import Image

            suffix = file_path.suffix.lower()
            mime = "image/png"
            if suffix in (".jpg", ".jpeg"):
                mime = "image/jpeg"
            b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
            data_url = f"data:{mime};base64,{b64}"

            # Lấy kích thước ảnh để chuẩn hóa bounding box về [0, 1]
            with Image.open(file_path) as img:
                img_width, img_height = img.size

            response = self._client.chat.completions.create(
                model=self.settings.nim_model_vlm,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Describe this image evidence in detail. "
                                    "What is shown in the image? Describe the scene, "
                                    "objects, colors, lighting, and any visible context. "
                                    "Do NOT perform OCR or extract text fields. "
                                    'Return JSON: {"field": "image_description", '
                                    '"value": "<description>", "bbox": null, "page": 1}. '
                                    "Do not hallucinate."
                                ),
                            },
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    }
                ],
                temperature=self.settings.nim_temperature,
                max_tokens=self.settings.nim_max_tokens,
                extra_body={
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )

            text = response.choices[0].message.content or ""
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return OCRResult(
                    evidence_id=evidence_id,
                    status="OK",
                    fields=[
                        OCRField(
                            field="raw_description",
                            value=text,
                            source_ref=f"evidence:{evidence_id}:page1",
                        )
                    ],
                    source_ref=f"evidence:{evidence_id}",
                )

            # Chuẩn hóa parsed thành list: model đôi khi trả về một đối tượng
            # duy nhất (dict) hoặc một chuỗi JSON thay vì mảng.
            if isinstance(parsed, dict):
                parsed = [parsed]
            elif not isinstance(parsed, list):
                return OCRResult(
                    evidence_id=evidence_id,
                    status="OK",
                    fields=[
                        OCRField(
                            field="raw_description",
                            value=str(parsed),
                            source_ref=f"evidence:{evidence_id}:page1",
                        )
                    ],
                    source_ref=f"evidence:{evidence_id}",
                )

            fields = []
            for item in parsed:
                fields.append(
                    OCRField(
                        field=item.get("field", ""),
                        value=str(item.get("value", "")),
                        bbox=_normalize_bbox(item.get("bbox"), img_width, img_height),
                        page=item.get("page", 1),
                        source_ref=f"evidence:{evidence_id}:page{item.get('page', 1)}",
                    )
                )
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.vlm.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "status": "OK" if fields else "UNREADABLE",
                    "field_count": len(fields),
                },
                duration_ms=duration_ms,
                status="ok",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="OK" if fields else "UNREADABLE",
                fields=fields,
                source_ref=f"evidence:{evidence_id}",
            )
        except Exception as exc:  # noqa: BLE001
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.vlm.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={"error": str(exc)},
                duration_ms=duration_ms,
                status="error",
                error=str(exc),
            )
            msg = str(exc)
            if "404" in msg:
                msg = (
                    f"Model '{self.settings.nim_model_vlm}' không tồn tại trên NIM API "
                    f"({self.settings.nvidia_base_url}/v1/models). "
                    f"Kiểm tra lại NIM_MODEL_VLM trong .env. Lỗi gốc: {msg}"
                )
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=msg,
                source_ref=f"evidence:{evidence_id}",
            )


def _is_gibberish_text(text: str) -> bool:
    """Heuristic: detect OCR output that is gibberish (no readable text).

    Returns True if the text looks like random character clusters rather than
    readable words. Used to decide whether a Parse result should be discarded
    in favor of the VLM fallback (which describes the image instead of doing OCR).

    Heuristics:
      1. High ratio of consonant-only tokens (no vowels at all).
      2. Repeated multi-word phrases (OCR hallucination loops).
    """
    if not text or not text.strip():
        return True

    tokens = re.findall(r"[A-Za-zÀ-ỹà-ỹ0-9]+", text)
    if not tokens:
        return True

    # Heuristic 1: consonant-only tokens (no vowels at all)
    vowel_set = set(
        "aeiouyàáảãạâầấẩẫậăằắẳẵặèéẻẽẹêềếểễệìíỉĩị"
        "òóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỵỹđ"
    )
    consonant_only = 0
    non_numeric_tokens = 0
    for tok in tokens:
        if tok.isdigit():
            continue
        non_numeric_tokens += 1
        alpha_part = "".join(c for c in tok if c.isalpha())
        if alpha_part and not any(c.lower() in vowel_set for c in alpha_part):
            consonant_only += 1

    if non_numeric_tokens > 0 and consonant_only / non_numeric_tokens > 0.25:
        return True

    # Heuristic 2: repeated 3-word phrases (OCR hallucination loop)
    words = [t.lower() for t in tokens if not t.isdigit()]
    if len(words) >= 6:
        phrases = {}
        for i in range(len(words) - 2):
            phrase = " ".join(words[i : i + 3])
            phrases[phrase] = phrases.get(phrase, 0) + 1
        if any(count > 1 for count in phrases.values()):
            return True

    return False


class FallbackOCRAdapter(OCRAdapter):
    """OCR adapter that tries Parse first, falls back to VLM if insufficient.

    Strategy:
      1. Run NIM Parse adapter (fast, structured document OCR).
      2. If result is OK with readable fields → use it.
      3. If result is gibberish, UNREADABLE, ERROR, or no fields → fall back
         to VLM adapter, which *describes* the image rather than doing OCR.
      4. Return the better result (prefer OK with fields over UNREADABLE/ERROR).
    """

    def __init__(self, settings=None, data_dir=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self.parse_adapter = NIMParseAdapter(settings=settings)
        self.vlm_adapter = NIMVLMAdapter(settings=settings, data_dir=data_dir)

    def _is_sufficient(self, result: OCRResult) -> bool:
        """Check if OCR result has sufficient, readable data.

        A result is sufficient if it is OK, has fields, no error, and the
        extracted text is not gibberish. Gibberish Parse output is rejected
        so the VLM fallback (image description) is used instead.
        """
        if result.status != "OK" or result.error_message is not None:
            return False
        if len(result.fields) == 0:
            return False

        # Heuristic: single "text" field with full-image bbox = Parse failed
        # to find structured text and just dumped the whole image as one block.
        if len(result.fields) == 1 and result.fields[0].field == "text":
            bbox = result.fields[0].bbox
            if bbox and len(bbox) == 4:
                x1, y1, x2, y2 = bbox
                if x1 <= 0.05 and y1 <= 0.05 and x2 >= 0.95 and y2 >= 0.95:
                    return False

        # Heuristic: Parse extracted incidental scene text (e.g. words from a
        # sidewalk sign in a flooded-road photo) rather than structured
        # document content. Such images should be handled by VLM instead.
        if self._looks_like_scene_text(result):
            return False

        # Heuristic: Parse is hallucinating content on a blurry/unreadable
        # image (e.g. fake invoice fields with nonsense email domains).
        if self._looks_like_hallucination(result):
            return False

        # Only apply the gibberish check when fields lack proper layout
        # bounding boxes. If Parse produced fields with varied, reasonable
        # bboxes, the text is likely legitimate OCR output (possibly
        # multi-language), not random character clusters.
        has_proper_bboxes = any(
            f.bbox and len(f.bbox) == 4
            and not (
                f.bbox[0] <= 0.05
                and f.bbox[1] <= 0.05
                and f.bbox[2] >= 0.95
                and f.bbox[3] >= 0.95
            )
            for f in result.fields
        )
        if not has_proper_bboxes:
            combined_text = " ".join(f.value for f in result.fields)
            if _is_gibberish_text(combined_text):
                return False

        return True

    def _looks_like_scene_text(self, result: OCRResult) -> bool:
        """Detect when Parse extracted incidental scene text rather than
        structured document fields.

        Returns True when VLM should handle the image instead. Heuristics:

        * All extracted fields are generic ``text`` (no recognized document
          fields such as case_reference, depot_id, depot_name, category,
          description).
        * One or more text fields carry a full-page / near-full-page bbox
          (e.g. [0, 0, ~1, ~1]) — Parse dumped the whole scene as one block.
        * Short combined generic text (sidewalk sign, street label, …).
        """
        if not result.fields:
            return False

        text_fields = [f for f in result.fields if f.field == "text"]
        if len(text_fields) != len(result.fields):
            return False

        # Full-page or near-full-page text block = Parse dumped the scene.
        # A single field covering most of the image (> 70% area) indicates
        # Parse dumped the whole scene as one block. Individual fields that
        # merely touch an edge (e.g. a wide invoice table row) are NOT scene
        # dumps and should stay with Parse.
        for f in text_fields:
            bbox = f.bbox
            if bbox and len(bbox) == 4:
                x1, y1, x2, y2 = bbox
                area = (x2 - x1) * (y2 - y1)
                if area > 0.70:
                    return True

        # Short combined generic text (sidewalk sign, street label, …)
        combined = " ".join(f.value for f in text_fields).strip()
        if 0 < len(combined.split()) <= 30:
            return True

        return False

    def _looks_like_hallucination(self, result: OCRResult) -> bool:
        """Detect when Parse is hallucinating content on a blurry/unreadable
        image.

        Heuristics:
        * Email addresses with suspicious, keyboard-smash-like domains
          (no standard TLD such as .com, .vn, .org, .net, .edu, .gov).
        * Nonsense words that look like random character clusters.
        """
        import re

        combined = " ".join(f.value for f in result.fields)

        # Fake email addresses: local-part@domain where the domain lacks a
        # standard TLD and looks like a keyboard smash (e.g. @prookmaiccom,
        # @mailhatx.com).
        email_pattern = re.findall(r"[\w.+-]+@[\w.-]+", combined)
        for email in email_pattern:
            domain = email.split("@")[-1].lower()
            # Standard TLDs are 2–6 alphabetic chars after the last dot.
            tld_match = re.search(r"\.([a-z]{2,6})$", domain)
            if tld_match:
                tld = tld_match.group(1)
                standard_tlds = {
                    "com", "org", "net", "edu", "gov", "mil", "int",
                    "vn", "us", "uk", "de", "fr", "jp", "cn", "kr",
                    "au", "ca", "in", "br", "mx", "nl", "ch", "se",
                    "no", "dk", "fi", "pl", "ru", "tr", "ie", "sg",
                    "hk", "tw", "th", "my", "ph", "id", "za",
                }
                if tld not in standard_tlds:
                    return True
            else:
                # No dot+TLD at all → suspicious domain
                return True

        return False

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        """Run OCR on a single evidence file with Parse → VLM fallback."""
        trace = trace_workflow(
            case_id=evidence_id,
            name="ocr.extract",
            metadata={"evidence_id": evidence_id, "adapter": "fallback"},
        )
        t0 = time.time()
        # Step 1: Try Parse adapter first
        parse_result = self.parse_adapter.extract(evidence_id, file_path)
        if self._is_sufficient(parse_result):
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.fallback.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "adapter_used": "parse",
                    "status": parse_result.status,
                    "field_count": len(parse_result.fields),
                },
                duration_ms=duration_ms,
                status="ok",
            )
            return parse_result

        # Parse hallucinated content on a blurry/unreadable image (e.g. fake
        # invoice fields with nonsense email domains). Return UNREADABLE
        # instead of falling through to VLM — VLM cannot read blurry text
        # either, and a description would be misleading.
        if self._looks_like_hallucination(parse_result):
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.fallback.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "adapter_used": "parse",
                    "status": "UNREADABLE",
                    "reason": "parse_hallucination",
                },
                duration_ms=duration_ms,
                status="ok",
            )
            return OCRResult(
                evidence_id=evidence_id,
                status="UNREADABLE",
                quality_flags=["PARSE_HALLUCINATION"],
                source_ref=f"evidence:{evidence_id}",
            )

        # Nếu Parse xác định ảnh mờ (SYNTHETIC_BLUR) → toàn bộ ảnh là class_Picture
        # không có văn bản đọc được. VLM cũng không đọc được tốt hơn, không nên
        # để VLM ghi đè bằng những trường metadata bị ảo tạo (case_number, date, …).
        if (
            parse_result.status == "UNREADABLE"
            and "SYNTHETIC_BLUR" in parse_result.quality_flags
        ):
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.fallback.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "adapter_used": "parse",
                    "status": parse_result.status,
                    "reason": "synthetic_blur_skip_vlm",
                },
                duration_ms=duration_ms,
                status="ok",
            )
            return parse_result

        # Step 2: Fall back to VLM adapter
        vlm_result = self.vlm_adapter.extract(evidence_id, file_path)

        # Step 3: Return the better result.
        # VLM produces natural-language image descriptions, not OCR fields,
        # so the gibberish / scene-text heuristics (designed for Parse output)
        # do not apply. A VLM result with OK status and at least one field is
        # sufficient.
        vlm_sufficient = (
            vlm_result.status == "OK"
            and vlm_result.error_message is None
            and len(vlm_result.fields) > 0
        )
        if vlm_sufficient:
            duration_ms = (time.time() - t0) * 1000
            log_tool_usage(
                trace,
                tool="ocr.fallback.extract",
                input={"evidence_id": evidence_id, "file_path": str(file_path)},
                output={
                    "adapter_used": "vlm",
                    "status": vlm_result.status,
                    "field_count": len(vlm_result.fields),
                },
                duration_ms=duration_ms,
                status="ok",
            )
            return vlm_result
        # Neither is sufficient; return Parse result (it has structured fields)
        duration_ms = (time.time() - t0) * 1000
        log_tool_usage(
            trace,
            tool="ocr.fallback.extract",
            input={"evidence_id": evidence_id, "file_path": str(file_path)},
            output={
                "adapter_used": "parse_fallback",
                "status": parse_result.status,
                "field_count": len(parse_result.fields),
            },
            duration_ms=duration_ms,
            status="ok",
        )
        return parse_result


def build_adapter(kind: str = "mock", settings=None, data_dir=None) -> OCRAdapter:
    """Factory: ``mock`` | ``parse`` | ``vlm`` | ``fallback``."""
    kind = kind.lower()
    if kind == "mock":
        return MockOCRAdapter(data_dir=data_dir)
    if kind == "parse":
        return NIMParseAdapter(settings=settings)
    if kind == "vlm":
        return NIMVLMAdapter(settings=settings, data_dir=data_dir)
    if kind == "fallback":
        return FallbackOCRAdapter(settings=settings, data_dir=data_dir)
    raise ValueError(f"Unknown OCR adapter kind: {kind}")


__all__ = [
    "OCRField",
    "OCRResult",
    "OCRAdapter",
    "MockOCRAdapter",
    "NIMParseAdapter",
    "NIMVLMAdapter",
    "FallbackOCRAdapter",
    "build_adapter",
]
