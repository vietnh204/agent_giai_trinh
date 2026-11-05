"""Explanation schemas matching schemas/explanation.schema.json."""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class ExplanationSchema(BaseModel):
    """Pydantic model representing a driver explanation submission."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., min_length=1, description="Associated case ID")
    explanation_id: str = Field(..., min_length=1, description="Unique explanation identifier")
    version: int = Field(..., ge=1, description="Monotonically increasing explanation version")
    submitted_at: datetime = Field(..., description="Timestamp of submission")
    text: str = Field(..., min_length=1, max_length=10000, description="Driver explanation text")
    evidence_ids: list[str] = Field(
        default_factory=list,
        max_length=5,
        description="References to uploaded evidence artifacts (max 5)",
    )


class ExplanationCreateRequest(BaseModel):
    """Payload for submitting a new explanation."""

    text: str = Field(..., min_length=1, max_length=10000, description="Explanation narrative")
    evidence_ids: list[str] = Field(default_factory=list, max_length=5, description="Uploaded evidence IDs")


__all__ = ["ExplanationSchema", "ExplanationCreateRequest"]
