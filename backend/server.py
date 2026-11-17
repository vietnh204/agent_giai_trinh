"""Backend API server — ties LOADER → OCR → RAG → Assessment → Review together.

Implements the proposed contract in ``docs/openapi.json`` (backend only; the
frontend/WebView is owned by another team).

Endpoints:
    GET    /cases/{id}
    POST   /cases/{id}/evidence
    POST   /cases/{id}/explanations
    POST   /cases/{id}/analyses
    GET    /analyses/{analysis_id}
    POST   /cases/{id}/reviews
    GET    /cases/{id}/history
    POST   /chatbot/query

Run:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python -m backend.server
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import (
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Path as PathParam,
    UploadFile,
    Depends,
    status,
)
from fastapi.responses import JSONResponse

ROOT = Path(__file__).resolve().parents[1]

from backend.config import get_settings  # noqa: E402
from backend.db import init_db, session_scope  # noqa: E402
from backend.db.models import (
    AnalysisORM,
    CaseORM,
    EvidenceORM,
    EvidenceOcrORM,
    ExplanationORM,
    ReviewORM,
    TicketORM,
)  # noqa: E402
from backend.db.repository import CaseRepository  # noqa: E402
from backend.loaders import CaseAssembler  # noqa: E402
from backend.loaders.common import DATA_DIR, read_jsonl  # noqa: E402
from backend.ocr import build_adapter  # noqa: E402
from backend.rag import PolicyRetriever  # noqa: E402
from backend.chatbot_rag import ChatbotRAGPipeline  # noqa: E402
from backend.judge import build_judge_adapter, suggestion_to_assessment  # noqa: E402
from backend.baseline import assess_case  # noqa: E402
from backend.tracing import flush as tracing_flush  # noqa: E402
from backend.tracing import init_langfuse, observe  # noqa: E402

from schemas.assessment import AssessmentSchema  # noqa: E402
from schemas.case import CaseSchema, CaseStatus  # noqa: E402
from schemas.chatbot import ChatbotQueryRequest, ChatbotResponse  # noqa: E402
from schemas.judge import JudgeRequest  # noqa: E402
from schemas.ocr import OCRResultSchema  # noqa: E402


settings = get_settings()
app = FastAPI(
    title="Driver explanation review – backend API",
    version="0.1.0",
    description="Backend only. Implements docs/openapi.json contract.",
)

repo = CaseRepository()
assembler = CaseAssembler(data_dir=DATA_DIR)
adapter = build_adapter("mock", settings=settings, data_dir=DATA_DIR)
retriever = PolicyRetriever(settings=settings, data_dir=DATA_DIR)
chatbot_pipeline = ChatbotRAGPipeline(settings=settings)
judge_adapter = build_judge_adapter(settings=settings, data_dir=DATA_DIR)

# In-memory analysis job status (backend-only demo; no external job queue).
_jobs: dict[str, dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_data_dir() -> Path:
    """Resolve the configured data directory relative to the project root."""
    d = settings.data_dir
    if not d.is_absolute():
        d = ROOT / d
    return d


def _seed_cases() -> None:
    """Idempotently seed all fixture cases into the DB so foreign keys resolve."""
    try:
        cases = read_jsonl(_resolve_data_dir() / "cases.jsonl")
    except (OSError, FileNotFoundError):
        return
    with session_scope() as session:
        existing = {c.case_id for c in session.query(CaseORM).all()}
        for c in cases:
            if c["case_id"] in existing:
                continue
            session.add(
                CaseORM(
                    case_id=c["case_id"],
                    trip_id=c["trip_id"],
                    driver_ref=c["driver_ref"],
                    tenant_id=c["tenant_id"],
                    market=c["market"],
                    use_case_code=c["use_case_code"],
                    occurred_at=datetime.fromisoformat(c["occurred_at"]),
                    flagged_at=datetime.fromisoformat(c["flagged_at"]),
                    flag_reason=c["flag_reason"],
                    flag_source=c["flag_source"],
                    case_version=c.get("case_version", 1),
                    explanation_version=c.get("explanation_version", 1),
                    gps_availability=c["gps_availability"],
                    status=c["status"],
                )
            )


def _case_or_404(case_id: str) -> CaseORM:
    with session_scope() as session:
        case = session.query(CaseORM).filter_by(case_id=case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    return case


# ── Auth dependency (stub) ─────────────────────────────────────────────
# The openapi contract uses cookie-based SessionAuth. Bootstrap of credential
# values is agreed with the host team; in development the dependency is a
# no-op that simply records the caller role if present.
async def current_role(session: str | None = Header(default=None, alias="Cookie")) -> str:
    # Strip the cookie name prefix if present (e.g. "session=abc").
    if session and session.startswith("session="):
        session = session[len("session="):]
    return "REVIEWER" if session else "DEV"


# ── Helpers ────────────────────────────────────────────────────────────

def _case_to_dict(case: CaseORM) -> dict[str, Any]:
    return {
        "case_id": case.case_id,
        "trip_id": case.trip_id,
        "driver_ref": case.driver_ref,
        "tenant_id": case.tenant_id,
        "market": case.market,
        "use_case_code": case.use_case_code,
        "occurred_at": case.occurred_at.isoformat(),
        "flagged_at": case.flagged_at.isoformat(),
        "flag_reason": case.flag_reason,
        "flag_source": case.flag_source,
        "case_version": case.case_version,
        "explanation_version": case.explanation_version,
        "gps_availability": case.gps_availability,
        "status": case.status,
    }


@observe(name="agent.assess_case", as_type="span")
def _assessment_from_case(case_id: str, data_dir_name: str = "synthetic_100") -> dict[str, Any]:
    """Run the full assessment pipeline (OCR → RAG → baseline → judge fallback).

    The deterministic baseline produces the primary assessment. The Nemotron 3.5
    VLM judge runs as an advisory second opinion only when its confidence is
    high (>=0.8) AND it disagrees with the baseline.
    Per docs/workflow.md §4.3, ``human_approval_required`` is always ``True``.
    """
    data_dir = _resolve_data_dir()
    assembler_local = CaseAssembler(data_dir=data_dir)
    case = assembler_local.load_case(case_id)

    # OCR on each evidence image — results saved to DB (evidences_ocr table)
    ocr_results = []
    evidence_image_paths = []
    for ev in case.get("evidence", []):
        file_path = Path(ev["file_path"])
        ocr_result = adapter.extract(ev["evidence_id"], file_path)
        ocr_dict = ocr_result.to_dict()
        ocr_results.append(ocr_dict)
        evidence_image_paths.append(str(file_path))

        # Persist OCR result to database
        repo.create_ocr_result(
            {
                "evidence_id": ocr_result.evidence_id,
                "case_id": case_id,
                "status": ocr_result.status,
                "fields_json": json.dumps(
                    ocr_dict.get("fields", []), ensure_ascii=False
                ),
                "quality_flags_json": json.dumps(
                    ocr_dict.get("quality_flags", []), ensure_ascii=False
                ),
                "error_message": ocr_result.error_message,
                "source_ref": ocr_result.source_ref,
            }
        )

    # RAG retriever
    retriever_result = retriever.retrieve(case, query=case["explanation"]["text"])
    retrieved_clauses = [
        {
            "clause_id": c.clause_id,
            "policy_id": c.policy_id,
            "version": c.version,
            "text": c.text,
            "source_ref": c.source_ref,
            "score": c.score,
        }
        for c in retriever_result
    ]

    # System events
    system_events = case.get("events", [])

    # Trip drop-off coordinates
    trip = case.get("trip", {})
    planned_dropoff = trip.get("planned_dropoff")
    recorded_dropoff = trip.get("recorded_dropoff")

    # Step 1: deterministic baseline assessment (primary)
    baseline_assessment = assess_case(
        ROOT,
        case_id,
        data_dir_name=data_dir_name,
        ocr_results=ocr_results,
        retrieved_clauses=retrieved_clauses,
    )

    # Step 2: VLM judge as advisory second opinion (requires NVIDIA_API_KEY)
    judge_request = JudgeRequest(
        case_id=case_id,
        case_version=case.get("case_version", 1),
        explanation_text=case.get("explanation", {}).get("text", ""),
        explanation_evidence_ids=case.get("explanation", {}).get("evidence_ids", []),
        ocr_results=ocr_results,
        retrieved_clauses=retrieved_clauses,
        evidence_image_paths=evidence_image_paths,
        system_events=system_events,
        trip_planned_dropoff=planned_dropoff,
        trip_recorded_dropoff=recorded_dropoff,
    )

    judge_response = judge_adapter.evaluate(judge_request)

    # Step 3: Use baseline as primary; judge is advisory only.
    # Only override baseline when judge is highly confident (>=0.8) AND disagrees.
    judge_mode = "baseline"
    judge_raw = None
    if judge_response.suggestion and judge_response.suggestion.suggested_outcome:
        judge_outcome = judge_response.suggestion.suggested_outcome
        judge_conf = judge_response.suggestion.confidence or 0.0
        baseline_outcome = baseline_assessment.get("assessment", "")

        if judge_conf >= 0.8 and judge_outcome.value != baseline_outcome:
            analysis_id = f"DEMO_A_{case_id}_v{case.get('case_version', 1)}"
            assessment = suggestion_to_assessment(judge_response.suggestion, analysis_id)
            judge_raw = judge_response.raw_vlm_response
            judge_mode = "judge"
        else:
            assessment = baseline_assessment
    else:
        assessment = baseline_assessment

    return assessment, judge_mode, judge_raw


# ── Endpoints ──────────────────────────────────────────────────────────

@app.get("/cases/{case_id}", response_model=dict[str, Any])
async def get_case(case_id: str = PathParam(..., min_length=1), role: str = Depends(current_role)):  # type: ignore[name-defined]
    """Authorized case view (GET /cases/{id})."""
    data_dir = _resolve_data_dir()
    assembler_local = CaseAssembler(data_dir=data_dir)
    try:
        case = assembler_local.load_case(case_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    # Validate against schema.
    case_schema = CaseSchema(**{k: v for k, v in case.items() if k in CaseSchema.model_fields})
    return {
        "case": case_schema.model_dump(),
        "trip": case.get("trip", {}),
        "events": case.get("events", []),
        "explanation": case.get("explanation", {}),
        "evidence": case.get("evidence", []),
        "policies": case.get("policies", []),
        "gps_points": case.get("gps_points", []),
        "requested_by": role,
    }


@app.post("/cases/{case_id}/evidence", status_code=201)
async def upload_evidence(
    case_id: str = PathParam(..., min_length=1),
    file: UploadFile = File(...),
    uploader_role: str = Form(default="DRIVER"),
    role: str = Depends(current_role),
) -> dict[str, Any]:
    """Upload and validate an evidence file (POST /cases/{id}/evidence)."""
    _case_or_404(case_id)

    data = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail="File too large")

    mime = file.content_type or "application/octet-stream"
    allowed = [t.strip() for t in settings.allowed_upload_types.split(",")]
    if mime not in allowed:
        raise HTTPException(status_code=415, detail=f"Unsupported media type: {mime}")

    sha256 = hashlib.sha256(data).hexdigest()
    evidence_id = f"EV_{uuid.uuid4().hex[:12]}"
    storage_ref = f"{evidence_id}{Path(file.filename or '').suffix}"

    with session_scope() as session:
        case = session.query(CaseORM).filter_by(case_id=case_id).first()
        evidence = EvidenceORM(
            evidence_id=evidence_id,
            case_id=case_id,
            uploader_role=uploader_role,
            mime_type=mime,
            size_bytes=len(data),
            sha256=sha256,
            storage_ref=storage_ref,
            uploaded_at=datetime.now(timezone.utc),
        )
        session.add(evidence)
        session.flush()
        session.refresh(evidence)

    return {
        "evidence_id": evidence_id,
        "storage_ref": storage_ref,
        "sha256": sha256,
        "size_bytes": len(data),
        "mime_type": mime,
        "uploaded_by": role,
    }


@app.post("/cases/{case_id}/explanations", status_code=201)
async def submit_explanation(
    case_id: str = PathParam(..., min_length=1),
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1),
    text: str = Form(..., max_length=10000),
    evidence_ids: str = Form(default="[]"),
    expected_case_version: int = Form(default=1, ge=1),
    role: str = Depends(current_role),
) -> dict[str, Any]:
    """Submit a driver explanation with idempotency and version check."""
    case = _case_or_404(case_id)

    if case.case_version != expected_case_version:
        raise HTTPException(
            status_code=409,
            detail=f"Version conflict: expected {expected_case_version}, current {case.case_version}",
        )

    try:
        evidence_id_list = json.loads(evidence_ids)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="evidence_ids must be a JSON array")

    # Validate evidence ownership (cross-case rejection).
    data_dir = _resolve_data_dir()
    manifest = {x["evidence_id"]: x for x in read_jsonl(data_dir / "evidence" / "manifest.jsonl")}
    for eid in evidence_id_list:
        item = manifest.get(eid)
        if item is None or item.get("case_id") != case_id:
            raise HTTPException(status_code=409, detail=f"Evidence {eid} not owned by case {case_id}")

    explanation_id = f"EXP_{uuid.uuid4().hex[:12]}"
    with session_scope() as session:
        case_orm = session.query(CaseORM).filter_by(case_id=case_id).first()
        explanation = ExplanationORM(
            explanation_id=explanation_id,
            case_id=case_id,
            version=case.case_version + 1,
            submitted_at=datetime.now(timezone.utc),
            text=text,
        )
        session.add(explanation)
        # Bump case version.
        case_orm.case_version += 1
        case_orm.explanation_version = case.case_version + 1
        session.flush()
        session.refresh(explanation)
        session.refresh(case_orm)

    return {
        "explanation_id": explanation_id,
        "case_id": case_id,
        "version": case.case_version + 1,
        "status": CaseStatus.SUBMITTED.value,
        "idempotency_key": idempotency_key,
    }


@app.post("/cases/{case_id}/analyses", status_code=202)
async def start_analysis(
    case_id: str = PathParam(..., min_length=1),
    expected_case_version: int = Form(default=1, ge=1),
    role: str = Depends(current_role),
) -> dict[str, Any]:
    """Start an analysis job (QUEUED → RUNNING → SUCCEEDED). Runs assess_case."""
    case = _case_or_404(case_id)

    if case.case_version != expected_case_version:
        raise HTTPException(
            status_code=409,
            detail=f"Stale version: expected {expected_case_version}, current {case.case_version}",
        )

    analysis_id = f"DEMO_A_{case_id}_v{case.case_version}"

    # If an analysis already exists (in-memory or DB), return it (idempotent).
    existing = _jobs.get(analysis_id)
    if existing is not None:
        return {
            "analysis_id": analysis_id,
            "case_id": case_id,
            "status": existing["status"],
            "result": existing["result"],
            "error": existing["error"],
        }
    with session_scope() as session:
        existing_orm = session.query(AnalysisORM).filter_by(analysis_id=analysis_id).first()
    if existing_orm is not None:
        return {
            "analysis_id": analysis_id,
            "case_id": case_id,
            "status": existing_orm.status,
            "assessment": existing_orm.assessment,
            "mode": existing_orm.mode,
        }

    analysis_data = {
        "analysis_id": analysis_id,
        "case_id": case_id,
        "case_version": case.case_version,
        "assessment": "QUEUED",
        "mode": "SYNTHETIC_RULE_BASELINE",
        "status": "QUEUED",
    }
    repo.create_analysis(analysis_data)
    _jobs[analysis_id] = {"status": "QUEUED", "result": None, "error": None}

    # Run assessment synchronously (demo), then mark SUCCEEDED.
    _jobs[analysis_id]["status"] = "RUNNING"
    repo.update_analysis(analysis_id, status="RUNNING")
    try:
        assessment, judge_mode, judge_raw = _assessment_from_case(case_id)
        # Validate against schema (assessment dict has no extra fields).
        AssessmentSchema(**assessment)
        _jobs[analysis_id]["status"] = "SUCCEEDED"
        _jobs[analysis_id]["result"] = assessment
        _jobs[analysis_id]["judge_mode"] = judge_mode
        _jobs[analysis_id]["judge_raw"] = judge_raw
        repo.update_analysis(analysis_id, status="SUCCEEDED", assessment=assessment["assessment"])
    except Exception as exc:  # noqa: BLE001
        _jobs[analysis_id]["status"] = "FAILED"
        _jobs[analysis_id]["error"] = str(exc)
        repo.update_analysis(analysis_id, status="FAILED")
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}")

    return {
        "analysis_id": analysis_id,
        "case_id": case_id,
        "status": "SUCCEEDED",
    }


@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str = PathParam(..., min_length=1)) -> dict[str, Any]:
    """Get analysis status and result (GET /analyses/{analysis_id})."""
    job = _jobs.get(analysis_id)
    if job is not None:
        return {
            "analysis_id": analysis_id,
            "status": job["status"],
            "result": job["result"],
            "error": job["error"],
            "judge_mode": job.get("judge_mode"),
            "judge_raw": job.get("judge_raw"),
        }
    with session_scope() as session:
        analysis = session.query(AnalysisORM).filter_by(analysis_id=analysis_id).first()
    if analysis is None:
        raise HTTPException(status_code=404, detail=f"Analysis {analysis_id} not found")
    result = {"assessment": analysis.assessment} if analysis.assessment else None
    return {
        "analysis_id": analysis.analysis_id,
        "case_id": analysis.case_id,
        "status": analysis.status,
        "result": result,
        "mode": analysis.mode,
        "created_at": analysis.created_at.isoformat() if analysis.created_at else None,
    }


@app.post("/cases/{case_id}/reviews", status_code=201)
async def review_assessment(
    case_id: str = PathParam(..., min_length=1),
    analysis_id: str = Form(...),
    expected_case_version: int = Form(default=1, ge=1),
    decision: str = Form(...),
    reasons: str = Form(default="[]"),
    reviewer_ref: str = Form(...),
    role: str = Depends(current_role),
) -> dict[str, Any]:
    """Record a human specialist review decision (POST /cases/{id}/reviews)."""
    case = _case_or_404(case_id)

    if case.case_version != expected_case_version:
        raise HTTPException(status_code=409, detail="Stale case version")

    valid_decisions = {"ACCEPT_DRAFT", "EDIT_DRAFT", "REQUEST_MORE_INFORMATION"}
    if decision not in valid_decisions:
        raise HTTPException(status_code=400, detail=f"Invalid decision: {decision}")

    try:
        reasons_list = json.loads(reasons)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="reasons must be a JSON array")

    review_data = {
        "review_id": f"REV_{uuid.uuid4().hex[:12]}",
        "case_id": case_id,
        "analysis_id": analysis_id,
        "reviewer_ref": reviewer_ref,
        "decision": decision,
    }
    review = repo.create_review(review_data)

    # Update case status based on decision.
    new_status = CaseStatus.REVIEW_COMPLETED
    if decision == "REQUEST_MORE_INFORMATION":
        new_status = CaseStatus.NEEDS_MORE_INFORMATION
    with session_scope() as session:
        case_orm = session.query(CaseORM).filter_by(case_id=case_id).first()
        case_orm.status = new_status
        session.flush()
        session.refresh(case_orm)

    return {
        "review_id": review.review_id,
        "case_id": case_id,
        "analysis_id": analysis_id,
        "decision": decision,
        "reviewer_ref": reviewer_ref,
        "case_status": new_status.value,
    }


@app.get("/cases/{case_id}/history")
async def get_history(case_id: str = PathParam(..., min_length=1)) -> dict[str, Any]:
    """Role-appropriate case history (GET /cases/{id}/history)."""
    _case_or_404(case_id)

    with session_scope() as session:
        case = session.query(CaseORM).filter_by(case_id=case_id).first()
        explanations = (
            session.query(ExplanationORM)
            .filter_by(case_id=case_id)
            .order_by(ExplanationORM.submitted_at)
            .all()
        )
        analyses = (
            session.query(AnalysisORM)
            .filter_by(case_id=case_id)
            .order_by(AnalysisORM.created_at)
            .all()
        )
        reviews = (
            session.query(ReviewORM)
            .filter_by(case_id=case_id)
            .order_by(ReviewORM.decided_at)
            .all()
        )
        tickets = (
            session.query(TicketORM)
            .filter_by(case_id=case_id)
            .order_by(TicketORM.created_at)
            .all()
        )

    return {
        "case_id": case_id,
        "explanations": [
            {
                "explanation_id": e.explanation_id,
                "version": e.version,
                "submitted_at": e.submitted_at.isoformat(),
                "text": e.text,
            }
            for e in explanations
        ],
        "analyses": [
            {
                "analysis_id": a.analysis_id,
                "case_version": a.case_version,
                "assessment": a.assessment,
                "status": a.status,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in analyses
        ],
        "reviews": [
            {
                "review_id": r.review_id,
                "analysis_id": r.analysis_id,
                "reviewer_ref": r.reviewer_ref,
                "decision": r.decision,
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            }
            for r in reviews
        ],
        "tickets": [
            {
                "ticket_id": t.ticket_id,
                "status": t.status,
                "decision": t.decision,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
            }
            for t in tickets
        ],
    }


@app.post("/chatbot/query", response_model=ChatbotResponse)
async def chatbot_query(request: ChatbotQueryRequest) -> ChatbotResponse:
    """RAG chatbot for driver inquiries & appeals (POST /chatbot/query)."""
    return await chatbot_pipeline.answer_query(
        request, case_info=None
    )


@app.get("/chatbot/sessions/{session_id}/history")
async def get_chatbot_session_history(session_id: str) -> dict[str, Any]:
    """Retrieve chat session history for driver assistant."""
    from backend.db import ChatRepository
    repo = ChatRepository()
    sess = repo.get_session(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    messages = repo.get_session_messages(session_id, limit=100)
    return {
        "session_id": session_id,
        "driver_ref": sess.driver_ref,
        "case_id": sess.case_id,
        "messages": messages,
        "total_messages": len(messages),
    }


@app.delete("/chatbot/sessions/{session_id}")
async def delete_chatbot_session(session_id: str) -> dict[str, str]:
    """Delete a chat session from driver assistant."""
    from backend.db import ChatRepository
    repo = ChatRepository()
    deleted = repo.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return {"status": "deleted", "session_id": session_id}


@app.on_event("startup")
def _startup() -> None:
    init_db()
    _seed_cases()
    init_langfuse()


@app.on_event("shutdown")
def _shutdown() -> None:
    tracing_flush()


# Initialize tables eagerly so TestClient / direct imports have a schema.
init_db()
_seed_cases()


__all__ = ["app"]
