"""Trip schemas matching schemas/trip.schema.json."""
from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class Coordinates(BaseModel):
    """Geo-coordinates with latitude [-90, 90] and longitude [-180, 180]."""

    model_config = ConfigDict(extra="forbid")

    lat: float = Field(..., ge=-90.0, le=90.0, description="Latitude")
    lon: float = Field(..., ge=-180.0, le=180.0, description="Longitude")


class TripSchema(BaseModel):
    """Pydantic model representing trip metadata."""

    model_config = ConfigDict(extra="forbid")

    trip_id: str = Field(..., min_length=1, description="Unique trip identifier")
    driver_ref: str = Field(..., min_length=1, description="Associated driver reference")
    started_at: datetime = Field(..., description="Trip start timestamp")
    ended_at: datetime | None = Field(default=None, description="Trip end timestamp if completed")
    planned_dropoff: Coordinates | None = Field(default=None, description="Original planned dropoff location")
    recorded_dropoff: Coordinates | None = Field(default=None, description="Actual recorded dropoff location")
    status: str = Field(..., min_length=1, description="Trip status (e.g. COMPLETED)")
    source_ref: str = Field(..., min_length=1, description="Lineage source reference")


__all__ = ["Coordinates", "TripSchema"]
