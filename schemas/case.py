"""Case schemas matching schemas/case.schema.json."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class GPSAvailability(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    MISSING = "MISSING"


class CaseStatus(str, Enum):
    AWAITING_EXPLANATION = "AWAITING_EXPLANATION"
    SUBMITTED = "SUBMITTED"
    ANALYZING = "ANALYZING"
    PENDING_REVIEW = "PENDING_REVIEW"
    NEEDS_MORE_INFORMATION = "NEEDS_MORE_INFORMATION"
    REVIEW_COMPLETED = "REVIEW_COMPLETED"


class CaseSchema(BaseModel):
    """Pydantic model representing a case header."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., min_length=1, description="Unique identifier for the case")
    trip_id: str = Field(..., min_length=1, description="Associated trip ID")
    driver_ref: str = Field(..., min_length=1, description="Driver identifier")
    tenant_id: str = Field(..., min_length=1, description="Tenant / organisation ID")
    market: str = Field(..., min_length=1, description="Market code (e.g. VN)")
    use_case_code: str = Field(..., min_length=1, description="Use case code (e.g. DEMO_TRIP_ROUTE_REVIEW)")
    occurred_at: datetime = Field(..., description="Timestamp when event occurred")
    flagged_at: datetime = Field(..., description="Timestamp when case was flagged")
    flag_reason: str = Field(..., min_length=1, description="Reason triggering review")
    flag_source: str = Field(..., min_length=1, description="Source generating flag")
    case_version: int = Field(default=1, ge=1, description="Monotonically increasing case version")
    explanation_version: int = Field(default=1, ge=1, description="Current explanation version")
    gps_availability: GPSAvailability = Field(..., description="GPS tracking availability")
    status: CaseStatus = Field(..., description="Current case status")


__all__ = ["GPSAvailability", "CaseStatus", "CaseSchema"]
