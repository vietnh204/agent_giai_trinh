"""Schemas for the Nemotron 3.5 VLM judge module.

The judge is an AI assistant that reviews evidence images, OCR results,
driver explanations and applicable policy clauses, then produces a *suggested*
assessment for the human specialist. Per docs/workflow.md §4.3:

> AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền
> đưa ra quyết định cuối cùng. ``human_approval_required`` const ``true`` theo
> ``schemas/assessment.schema.json``.

The judge never makes the final decision — it only suggests an outcome and
drafts a narrative for the specialist to review, edit or reject.
"""
from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class JudgeOutcome(str, Enum):
    """Suggested outcome — mirrors AssessmentOutcome but is explicitly advisory."""

    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class JudgeFact(BaseModel):
    """A verified fact extracted from system data or verified evidence,
    with lineage source references."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(default="", description="Fact description")
    source_refs: list[str] = Field(default_factory=list, description="Lineage source references")
    # Có khi fact đến từ quét bảng: UI dựng thẻ theo bảng thay vì in chuỗi text.
    source_table: str | None = Field(default=None, description="Scanned table name")
    source_id: str | None = Field(default=None, description="Record key in source_table")
    data_status: str | None = Field(default=None, description="FOUND | NO_EVENT | SOURCE_ERROR")
    fields: dict[str, Any] | None = Field(default=None, description="Non-null columns of the scanned row")


class JudgeUnverifiedClaim(BaseModel):
    """An unverified claim made in the driver's explanation."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(default="", description="Claim description")
    source_refs: list[str] = Field(default_factory=list, description="Source references")


class JudgeConflict(BaseModel):
    """A direct conflict between driver claim and verified evidence/facts."""

    model_config = ConfigDict(extra="forbid")

    claim_ref: str = Field(default="", description="Reference to conflicting claim")
    evidence_refs: list[str] = Field(default_factory=list, description="References to disproving evidence")
    text: str = Field(default="", description="Conflict explanation")


class JudgePolicyRef(BaseModel):
    """Reference to an applicable policy clause."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str = Field(default="", description="Policy ID")
    version: str = Field(default="", description="Policy version")
    clause_id: str = Field(default="", description="Specific clause ID")
    source_ref: str = Field(default="", description="Policy clause source reference")


class JudgeImageObservation(BaseModel):
    """A single observation made by the VLM from an evidence image."""

    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(default="", description="Evidence file id observed")
    observation: str = Field(default="", description="What the VLM sees in the image")
    supports_claim: bool | None = Field(
        default=None,
        description="True if the observation supports the driver claim, "
        "False if it contradicts, None if neutral / unable to determine",
    )
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0, description="VLM confidence in the observation"
    )


class JudgeSuggestion(BaseModel):
    """Complete advisory assessment produced by the VLM judge.

    This is *not* a final decision. The specialist must review, edit or reject.
    ``human_approval_required`` is always ``True``.
    """

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., min_length=1, description="Target case ID")
    case_version: int = Field(..., ge=1, description="Case version evaluated")
    suggested_outcome: JudgeOutcome = Field(..., description="Advisory verdict")
    confidence: float | None = Field(
        default=None, ge=0.0, le=1.0, description="Judge confidence in the suggestion"
    )
    facts: list[JudgeFact] = Field(default_factory=list, description="Verified facts")
    unverified_claims: list[JudgeUnverifiedClaim] = Field(
        default_factory=list, description="Unverified driver claims"
    )
    conflicts: list[JudgeConflict] = Field(
        default_factory=list, description="Identified conflicts"
    )
    missing_information: list[str] = Field(
        default_factory=list, description="Missing required items"
    )
    matched_reason_id: str | None = Field(
        default=None, description="Catalog reason the judge matched the explanation to (e.g. ROUTE_DEVIATION.1)"
    )
    policy_refs: list[JudgePolicyRef] = Field(
        default_factory=list, description="Referenced policy clauses"
    )
    image_observations: list[JudgeImageObservation] = Field(
        default_factory=list, description="VLM observations from evidence images"
    )
    draft_reasoning: str = Field(
        ...,
        min_length=1,
        description="Draft narrative explaining the suggestion for the specialist",
    )
    recommended_action: str = Field(
        default="HUMAN_REVIEW",
        description="Action recommendation (REQUEST_MORE_INFORMATION | HUMAN_REVIEW)",
    )
    human_approval_required: bool = Field(
        default=True,
        description="Strict requirement: must be reviewed by a human specialist",
    )
    mode: str = Field(
        default="SYNTHETIC_VLM_JUDGE",
        description="Engine mode used to produce the suggestion",
    )


class JudgeRequest(BaseModel):
    """Input to the judge: case data plus OCR, RAG and evidence image paths."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., min_length=1)
    case_version: int = Field(..., ge=1)
    explanation_text: str = Field(default="")
    explanation_evidence_ids: list[str] = Field(default_factory=list)
    ocr_results: list[dict[str, Any]] = Field(default_factory=list)
    retrieved_clauses: list[dict[str, Any]] = Field(default_factory=list)
    evidence_image_paths: list[str] = Field(
        default_factory=list, description="Local paths to evidence image files"
    )
    system_events: list[dict[str, Any]] = Field(
        default_factory=list, description="Verified system events"
    )
    trip_planned_dropoff: dict[str, Any] | None = Field(
        default=None, description="Planned drop-off coordinates"
    )
    trip_recorded_dropoff: dict[str, Any] | None = Field(
        default=None, description="Recorded drop-off coordinates"
    )


class JudgeResponse(BaseModel):
    """Wrapper returned by the judge adapter."""

    model_config = ConfigDict(extra="forbid")

    suggestion: JudgeSuggestion
    raw_vlm_response: str | None = Field(
        default=None, description="Raw VLM text output (for debugging / audit)"
    )


__all__ = [
    "JudgeOutcome",
    "JudgeFact",
    "JudgeUnverifiedClaim",
    "JudgeConflict",
    "JudgePolicyRef",
    "JudgeImageObservation",
    "JudgeSuggestion",
    "JudgeRequest",
    "JudgeResponse",
]
