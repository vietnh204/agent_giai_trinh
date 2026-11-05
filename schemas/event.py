"""Event schemas matching schemas/event.schema.json."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class VerificationType(str, Enum):
    SYSTEM_VERIFIED = "SYSTEM_VERIFIED"
    DRIVER_ASSERTED = "DRIVER_ASSERTED"
    UNVERIFIED = "UNVERIFIED"


class EventSchema(BaseModel):
    """Pydantic model representing a trip or case event."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(..., min_length=1, description="Unique event identifier")
    case_id: str = Field(..., min_length=1, description="Associated case ID")
    trip_id: str = Field(..., min_length=1, description="Associated trip ID")
    type: str = Field(..., min_length=1, description="Event type code")
    occurred_at: datetime = Field(..., description="Timestamp of event occurrence")
    actor: str = Field(..., min_length=1, description="Actor initiating the event (e.g. PASSENGER, DRIVER, SYSTEM)")
    source: str = Field(..., min_length=1, description="Origin subsystem or source")
    verification: VerificationType = Field(..., description="Verification classification")
    source_ref: str = Field(..., min_length=1, description="Lineage source reference")


__all__ = ["VerificationType", "EventSchema"]
