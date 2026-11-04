"""OCR adapter interface and implementations.

Evidence status values (per docs/workflow.md §5): OK / UNREADABLE /
NOT_APPLICABLE / ERROR.

Every ``extract`` result carries ``source_ref`` so downstream fact-checking can
trace each extracted field back to its source file / page.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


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
        expected = self._expected.get(evidence_id)
        if expected is None:
            return OCRResult(
                evidence_id=evidence_id,
                status="UNREADABLE",
                quality_flags=["NO_MOCK_LABEL"],
                source_ref=f"evidence:{evidence_id}",
            )
        status = expected.get("status", "UNREADABLE")
        fields = []
        for f in expected.get("fields", []):
            fields.append(
                OCRField(
                    field=f.get("field", ""),
                    value=f.get("value", ""),
                    bbox=f.get("bbox"),
                    page=f.get("page", 1),
                    source_ref=f.get("source_ref", f"evidence:{evidence_id}:page{f.get('page', 1)}"),
                )
            )
        return OCRResult(
            evidence_id=evidence_id,
            status=status,
            fields=fields,
            quality_flags=list(expected.get("quality_flags", [])),
            source_ref=f"evidence:{evidence_id}",
        )


class NIMParseAdapter(OCRAdapter):
    """Real adapter calling NVIDIA NIM ``nemotron-3.5-parse``.

    Sends the image/document to the Parse NIM and converts the structured
    output into :class:`OCRResult`. Falls back gracefully when the API key is
    missing (returns ERROR so the pipeline can continue with other evidence).
    """

    def __init__(self, settings=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self._client = None
        if self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=self.settings.nvidia_base_url,
                )
            except ImportError:
                self._client = None

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        if not file_path.is_file():
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=f"File not found: {file_path}",
                source_ref=f"evidence:{evidence_id}",
            )
        if self._client is None:
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message="NVIDIA_API_KEY not configured; cannot call NIM Parse",
                source_ref=f"evidence:{evidence_id}",
            )

        try:
            # Read file as data URL for the Parse NIM.
            import base64

            mime = "application/pdf"
            suffix = file_path.suffix.lower()
            if suffix in (".jpg", ".jpeg"):
                mime = "image/jpeg"
            elif suffix == ".png":
                mime = "image/png"
            b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
            data_url = f"data:{mime};base64,{b64}"

            response = self._client.chat.completions.create(
                model=self.settings.nim_model_parse,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Extract all visible fields from this document. "
                                    "Return JSON with fields: field, value, bbox [x1,y1,x2,y2] 0-1, page. "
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
            # Best-effort JSON parse; if it fails, return the raw text as a single field.
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return OCRResult(
                    evidence_id=evidence_id,
                    status="OK",
                    fields=[
                        OCRField(
                            field="raw_text",
                            value=text,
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
                        bbox=item.get("bbox"),
                        page=item.get("page", 1),
                        source_ref=f"evidence:{evidence_id}:page{item.get('page', 1)}",
                    )
                )
            return OCRResult(
                evidence_id=evidence_id,
                status="OK" if fields else "UNREADABLE",
                fields=fields,
                source_ref=f"evidence:{evidence_id}",
            )
        except Exception as exc:  # noqa: BLE001 — network / API errors become ERROR status
            msg = str(exc)
            if "404" in msg:
                msg = (
                    f"Model '{self.settings.nim_model_parse}' không tồn tại trên NIM API "
                    f"({self.settings.nvidia_base_url}/v1/models). "
                    f"Kiểm tra lại NIM_MODEL_PARSE trong .env. Lỗi gốc: {msg}"
                )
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

    def __init__(self, settings=None) -> None:
        from backend.config import get_settings

        self.settings = settings or get_settings()
        self._client = None
        if self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=self.settings.nvidia_base_url,
                )
            except ImportError:
                self._client = None

    def extract(self, evidence_id: str, file_path: Path) -> OCRResult:
        if not file_path.is_file():
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message=f"File not found: {file_path}",
                source_ref=f"evidence:{evidence_id}",
            )
        if self._client is None:
            return OCRResult(
                evidence_id=evidence_id,
                status="ERROR",
                error_message="NVIDIA_API_KEY not configured; cannot call NIM VLM",
                source_ref=f"evidence:{evidence_id}",
            )

        try:
            import base64

            suffix = file_path.suffix.lower()
            mime = "image/png"
            if suffix in (".jpg", ".jpeg"):
                mime = "image/jpeg"
            b64 = base64.b64encode(file_path.read_bytes()).decode("ascii")
            data_url = f"data:{mime};base64,{b64}"

            response = self._client.chat.completions.create(
                model=self.settings.nim_model_vlm,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "Describe this image evidence in detail. Extract any text, "
                                    "case references, dates, and statuses visible. "
                                    "Return JSON with fields: field, value, bbox [0-1], page. "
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

            fields = []
            for item in parsed:
                fields.append(
                    OCRField(
                        field=item.get("field", ""),
                        value=str(item.get("value", "")),
                        bbox=item.get("bbox"),
                        page=item.get("page", 1),
                        source_ref=f"evidence:{evidence_id}:page{item.get('page', 1)}",
                    )
                )
            return OCRResult(
                evidence_id=evidence_id,
                status="OK" if fields else "UNREADABLE",
                fields=fields,
                source_ref=f"evidence:{evidence_id}",
            )
        except Exception as exc:  # noqa: BLE001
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


def build_adapter(kind: str = "mock", settings=None) -> OCRAdapter:
    """Factory: ``mock`` | ``parse`` | ``vlm``."""
    kind = kind.lower()
    if kind == "mock":
        return MockOCRAdapter()
    if kind == "parse":
        return NIMParseAdapter(settings=settings)
    if kind == "vlm":
        return NIMVLMAdapter(settings=settings)
    raise ValueError(f"Unknown OCR adapter kind: {kind}")


__all__ = [
    "OCRField",
    "OCRResult",
    "OCRAdapter",
    "MockOCRAdapter",
    "NIMParseAdapter",
    "NIMVLMAdapter",
    "build_adapter",
]
