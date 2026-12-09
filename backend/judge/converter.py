"""Convert a ``JudgeSuggestion`` (VLM advisory output) into an
``AssessmentSchema``-compatible dict for the assessment pipeline.

Per docs/workflow.md §4.3, the judge is *advisory only* — the specialist must
review, edit or reject. ``human_approval_required`` is always ``True``.
"""
from __future__ import annotations

from typing import Any

from schemas.assessment import (
    AssessmentOutcome,
    AssessmentSchema,
    ConflictItem,
    FactItem,
    PolicyRef,
    RecommendedAction,
    UnverifiedClaim,
)
from schemas.judge import (
    JudgeConflict,
    JudgeFact,
    JudgeImageObservation,
    JudgeOutcome,
    JudgePolicyRef,
    JudgeResponse,
    JudgeSuggestion,
    JudgeUnverifiedClaim,
)


def _map_outcome(outcome: JudgeOutcome) -> AssessmentOutcome:
    """Map JudgeOutcome → AssessmentOutcome."""
    return {
        JudgeOutcome.SUPPORTED: AssessmentOutcome.SUPPORTED,
        JudgeOutcome.CONTRADICTED: AssessmentOutcome.CONTRADICTED,
        JudgeOutcome.INSUFFICIENT_EVIDENCE: AssessmentOutcome.INSUFFICIENT_EVIDENCE,
    }[outcome]


def _map_action(action: str | None) -> RecommendedAction:
    """Map judge recommended_action → RecommendedAction."""
    if action == "REQUEST_MORE_INFORMATION":
        return RecommendedAction.REQUEST_MORE_INFORMATION
    return RecommendedAction.HUMAN_REVIEW


def suggestion_to_assessment(
    suggestion: JudgeSuggestion,
    analysis_id: str,
) -> dict[str, Any]:
    """Convert a ``JudgeSuggestion`` into an ``AssessmentSchema``-compatible dict.

    Args:
        suggestion: The VLM judge's advisory output.
        analysis_id: Unique analysis ID for the output record.

    Returns:
        A dict that validates against ``schemas/assessment.schema.json``.
    """
    facts = [
        FactItem(
            text=f.text or "N/A",
            source_refs=list(f.source_refs) or ["N/A"],
            source_table=f.source_table,
            source_id=f.source_id,
            data_status=f.data_status,
            fields=f.fields,
        )
        for f in suggestion.facts
    ]

    unverified_claims = [
        UnverifiedClaim(
            text=c.text or "N/A",
            source_refs=list(c.source_refs) or ["N/A"],
        )
        for c in suggestion.unverified_claims
    ]

    conflicts = [
        ConflictItem(
            claim_ref=c.claim_ref or "N/A",
            evidence_refs=list(c.evidence_refs) or ["N/A"],
            text=c.text or "N/A",
        )
        for c in suggestion.conflicts
    ]

    policy_refs = [
        PolicyRef(
            policy_id=p.policy_id or "N/A",
            version=p.version or "N/A",
            clause_id=p.clause_id or "N/A",
            source_ref=p.source_ref or "N/A",
        )
        for p in suggestion.policy_refs
    ]

    # Build the draft narrative: VLM reasoning + image observations
    draft_parts = [suggestion.draft_reasoning]
    if suggestion.image_observations:
        draft_parts.append("\n--- Quan sát từ ảnh bằng chứng ---")
        for obs in suggestion.image_observations:
            supports = {
                True: "hỗ trợ",
                False: "mâu thuẫn",
                None: "trung lập/không xác định",
            }.get(obs.supports_claim, "trung lập/không xác định")
            conf = f" (độ tin cậy: {obs.confidence:.0%})" if obs.confidence is not None else ""
            draft_parts.append(
                f"- {obs.evidence_id}: {obs.observation} [{supports}{conf}]"
            )
    draft = "\n".join(draft_parts)

    missing = list(suggestion.missing_information)
    if not suggestion.facts and not suggestion.conflicts:
        missing.append("Không có sự kiện hệ thống xác minh độc lập.")

    assessment = AssessmentSchema(
        case_id=suggestion.case_id,
        case_version=suggestion.case_version,
        analysis_id=analysis_id,
        assessment=_map_outcome(suggestion.suggested_outcome),
        facts=facts,
        unverified_claims=unverified_claims,
        conflicts=conflicts,
        missing_information=missing,
        policy_refs=policy_refs,
        draft=draft,
        recommended_action=_map_action(suggestion.recommended_action),
        human_approval_required=True,
        mode=suggestion.mode,
    )

    return assessment.model_dump()


def assessment_from_suggestion(
    suggestion: JudgeSuggestion,
    analysis_id: str,
) -> dict[str, Any]:
    """Alias for ``suggestion_to_assessment`` (kept for readability)."""
    return suggestion_to_assessment(suggestion, analysis_id)


def should_use_judge_suggestion(
    response: JudgeResponse | None,
    min_confidence: float = 0.5,
) -> bool:
    """Return True when JudgeAdapter produced a usable suggestion to prefer over baseline."""
    if response is None or response.suggestion is None or not response.suggestion.suggested_outcome:
        return False
    sug = response.suggestion
    if getattr(sug, "_parse_failed", False):
        return False
    if sug.confidence is not None:
        return sug.confidence >= min_confidence
    return response.raw_vlm_response is not None


__all__ = [
    "should_use_judge_suggestion",
    "suggestion_to_assessment",
    "assessment_from_suggestion",
    "_map_outcome",
    "_map_action",
]
