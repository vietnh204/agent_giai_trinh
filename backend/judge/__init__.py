"""Judge module — Nemotron 3.5 VLM advisory assistant for case assessment.

Per docs/workflow.md §4.3:

> AI agent **không** tự flag gian lận / không gian lận; chỉ chuyên viên có quyền
> đưa ra quyết định cuối cùng.

The judge reviews evidence images, OCR results, driver explanations and
applicable policy clauses, then produces a *suggested* assessment
(``JudgeSuggestion``) for the human specialist to review, edit or reject.
``human_approval_required`` is always ``True``.
"""
from __future__ import annotations

from backend.judge.adapter import JudgeAdapter, build_judge_adapter
from backend.judge.converter import should_use_judge_suggestion, suggestion_to_assessment
from backend.judge.scan_registry import (
    SCAN_REGISTRY,
    ScanResult,
    ScanRule,
    ScanTarget,
    execute_scan_rule,
    get_scan_plan,
)
from schemas.judge import (
    JudgeConflict,
    JudgeFact,
    JudgeImageObservation,
    JudgeOutcome,
    JudgePolicyRef,
    JudgeRequest,
    JudgeResponse,
    JudgeSuggestion,
    JudgeUnverifiedClaim,
)

__all__ = [
    "JudgeAdapter",
    "build_judge_adapter",
    "should_use_judge_suggestion",
    "suggestion_to_assessment",
    "SCAN_REGISTRY",
    "ScanResult",
    "ScanRule",
    "ScanTarget",
    "execute_scan_rule",
    "get_scan_plan",
    "JudgeConflict",
    "JudgeFact",
    "JudgeImageObservation",
    "JudgeOutcome",
    "JudgePolicyRef",
    "JudgeRequest",
    "JudgeResponse",
    "JudgeSuggestion",
    "JudgeUnverifiedClaim",
]
