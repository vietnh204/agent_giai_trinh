"""Schemas for OCR evidence processing and validation."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class OCRStatus(str, Enum):
    OK = "OK"
    UNREADABLE = "UNREADABLE"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    ERROR = "ERROR"


class OCRFieldSchema(BaseModel):
    """An individual entity field extracted by OCR/VLM."""

    model_config = ConfigDict(extra="ignore")

    field: str = Field(..., description="Field name (e.g. customer_name, dropoff_address, timestamp)")
    value: str = Field(..., description="Extracted textual value")
    bbox: list[float] | None = Field(default=None, description="Normalised bounding box [x1, y1, x2, y2]")
    page: int = Field(default=1, ge=1, description="Page index (1-based)")
    source_ref: str | None = Field(default=None, description="Lineage source reference")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0, description="Extraction confidence")


class OCRResultSchema(BaseModel):
    """Comprehensive result of OCR extraction on an evidence image/document."""

    model_config = ConfigDict(extra="ignore")

    evidence_id: str = Field(..., min_length=1)
    status: OCRStatus
    fields: list[OCRFieldSchema] = Field(default_factory=list)
    quality_flags: list[str] = Field(default_factory=list)
    error_message: str | None = None
    source_ref: str | None = None


class EvidenceManifestItem(BaseModel):
    """Metadata record for an uploaded evidence artifact."""

    model_config = ConfigDict(extra="ignore")

    evidence_id: str = Field(..., min_length=1)
    case_id: str = Field(..., min_length=1)
    uploader_role: str = Field(..., min_length=1)
    mime_type: str = Field(..., min_length=1)
    size_bytes: int = Field(..., ge=0)
    sha256: str = Field(..., min_length=64, max_length=64)
    storage_ref: str = Field(..., min_length=1)
    uploaded_at: datetime
    claimed_captured_at: datetime | None = None


__all__ = [
    "OCRStatus",
    "OCRFieldSchema",
    "OCRResultSchema",
    "EvidenceManifestItem",
]
