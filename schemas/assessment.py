"""Assessment schemas matching schemas/assessment.schema.json."""
from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class AssessmentOutcome(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class RecommendedAction(str, Enum):
    REQUEST_MORE_INFORMATION = "REQUEST_MORE_INFORMATION"
    HUMAN_REVIEW = "HUMAN_REVIEW"


class FactItem(BaseModel):
    """A verified fact extracted from system data or verified evidence."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, description="Fact description")
    source_refs: list[str] = Field(..., min_length=1, description="Lineage source references")


class UnverifiedClaim(BaseModel):
    """An unverified claim made in driver explanation."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=1, description="Claim description")
    source_refs: list[str] = Field(..., min_length=1, description="Source references")


class ConflictItem(BaseModel):
    """A direct conflict between driver claim and verified evidence/facts."""

    model_config = ConfigDict(extra="forbid")

    claim_ref: str = Field(..., min_length=1, description="Reference to conflicting claim")
    evidence_refs: list[str] = Field(..., min_length=1, description="References to disproving evidence")
    text: str = Field(..., min_length=1, description="Conflict explanation")


class PolicyRef(BaseModel):
    """Reference to an applicable policy clause."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str = Field(..., min_length=1, description="Policy ID")
    version: str = Field(..., min_length=1, description="Policy version")
    clause_id: str = Field(..., min_length=1, description="Specific clause ID")
    source_ref: str = Field(..., min_length=1, description="Policy clause source reference")


class AssessmentSchema(BaseModel):
    """Complete assessment object produced by RAG audit / baseline."""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(..., min_length=1, description="Target case ID")
    case_version: int = Field(..., ge=1, description="Case version evaluated")
    analysis_id: str = Field(..., min_length=1, description="Unique analysis result ID")
    assessment: AssessmentOutcome = Field(..., description="Assessment verdict")
    facts: list[FactItem] = Field(default_factory=list, description="Verified facts")
    unverified_claims: list[UnverifiedClaim] = Field(default_factory=list, description="Unverified claims")
    conflicts: list[ConflictItem] = Field(default_factory=list, description="Identified conflicts")
    missing_information: list[str] = Field(default_factory=list, description="Missing required items")
    policy_refs: list[PolicyRef] = Field(default_factory=list, description="Referenced policy clauses")
    draft: str = Field(..., min_length=1, description="Draft assessment narrative for reviewer")
    recommended_action: RecommendedAction = Field(..., description="Action recommendation")
    human_approval_required: bool = Field(default=True, description="Strict requirement: must be reviewed by human")
    mode: str = Field(default="SYNTHETIC_RULE_BASELINE", description="Engine mode used to produce assessment")


__all__ = [
    "AssessmentOutcome",
    "RecommendedAction",
    "FactItem",
    "UnverifiedClaim",
    "ConflictItem",
    "PolicyRef",
    "AssessmentSchema",
]
