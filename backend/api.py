"""FastAPI Backend Server with Token Streaming and Case Adjudication for Driver Appeal Assistant.

Provides:
- POST /api/chat/stream           : Server-Sent Events (SSE) streaming token-by-token in real-time.
- POST /api/chat                  : Standard non-streaming JSON response.
- POST /chatbot/query             : Legacy/compatibility endpoint for non-streaming Q&A.
- GET  /api/chat/suggestions      : Top frequent questions and dynamic actions from benchmark cases.
- GET  /api/chat/sessions/{id}/history : Session chat message history.
- DELETE /api/chat/sessions/{id}  : Delete session.
- GET  /api/chat/drivers/{ref}/sessions : List driver chat sessions.
- GET  /api/cases                 : List driver cases/violations with AI pre-check summaries.
- GET  /api/cases/{id}            : Complete case details, events, evidence, and AI analysis.
- POST /api/cases/{id}/assess     : On-demand AI assessment (OCR + RAG + Judge).
- POST /api/cases/{id}/appeal     : Driver submits explanation + evidence, triggers AI evaluation.
- GET  /api/history               : Adjudicated / resolved cases history with AI audit trail.
- GET  /health                    : Service health check and loaded models information.
- Legacy openapi endpoints (/cases/{id}, /cases/{id}/evidence, /cases/{id}/analyses, etc.)
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
import hashlib
import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator, Literal

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Path as PathParam,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.auth import current_user, hash_password, make_session_token, optional_user, verify_password
from backend.baseline import assess_case
from backend.chatbot_rag.pipeline import ChatbotRAGPipeline
from backend.db import ChatRepository
from backend.tracing import flush as tracing_flush
from backend.tracing import init_langfuse
from backend.chatbot_rag.suggester import CaseFAQEngine
from backend.config import Settings, get_settings
from backend.db import ChatRepository, init_db, session_scope
from backend.db.models import (
    AnalysisORM,
    AnalysisResultORM,
    CaseORM,
    EvidenceORM,
    EvidenceOcrORM,
    ExplanationORM,
    ReviewORM,
    ReviewerDecisionORM,
    TicketORM,
    UserORM,
)
from backend.db.repository import CaseRepository
from backend.db import ticket_service, workflow
from backend.db.data_importer import import_synthetic_data
from backend.judge import build_judge_adapter, should_use_judge_suggestion, suggestion_to_assessment
from backend.judge.rule_evidence import collect_rule_evidence
from backend.judge.scan_registry import (
    evidence_requests, load_violation_catalog, resolve_reason, seed_violation_catalog, violation_entry, when_phrase,
)
from backend.loaders import CaseAssembler
from backend.loaders.common import DATA_DIR, read_jsonl
from backend.ocr import build_adapter
from backend.rag import PolicyRetriever
from backend.route_violations import ROUTE_VIOLATIONS
from schemas.assessment import AssessmentSchema
from schemas.case import CaseSchema, CaseStatus
from schemas.chatbot import (
    ChatMessage,
    ChatSessionHistoryResponse,
    ChatbotQueryRequest,
    ChatbotResponse,
    ChatbotStreamChunkType,
    MessageRole,
)
from schemas.judge import JudgeRequest

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
settings = get_settings()

app = FastAPI(
    title="Trợ lý AI Thẩm định & Giải trình Tài xế - Backend API",
    description="Backend API hỗ trợ tra cứu quy chế, giải đáp chính sách vi phạm với token streaming và AI thẩm định.",
    version="1.0.0",
)

# Enable CORS for local web interfaces and mobile app bridge
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize shared components
pipeline = ChatbotRAGPipeline(settings=settings)
chat_repo = ChatRepository()
case_repo = CaseRepository()
faq_engine = CaseFAQEngine()


@app.on_event("startup")
def _startup() -> None:
    init_langfuse()
    # Nạp sẵn index policy (embed qua NIM) để câu hỏi đầu tiên không chậm thêm ~6 s.
    if settings.chatbot_warm_index:
        pipeline.retriever.vector_repo._load_and_index_sync()


@app.on_event("shutdown")
def _shutdown() -> None:
    tracing_flush()


# ── Rate Limiter for Chat Endpoints ──────────────────────────────────────────

class ChatRateLimiter:
    """In-memory sliding window rate limiter for chat requests.

    Default: 15 requests per 60 seconds per client (tracked by client IP or session).
    """

    def __init__(self, requests_limit: int = 15, window_seconds: int = 60) -> None:
        self.requests_limit = requests_limit
        self.window_seconds = window_seconds
        self._history: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def get_client_identifier(self, request: Request, session_id: str | None = None) -> str:
        """Derive rate-limiting bucket key from request headers, client IP, or session."""
        sess = session_id or request.headers.get("x-session-id")
        if sess:
            return f"session:{sess}"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return f"ip:{forwarded.split(',')[0].strip()}"
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return f"ip:{real_ip.strip()}"
        if request.client and request.client.host:
            return f"ip:{request.client.host}"
        return "ip:127.0.0.1"

    def is_allowed(self, client_key: str) -> tuple[bool, int]:
        """Check if request is allowed under the sliding window limit.

        Returns (is_allowed, retry_after_seconds).
        """
        now = time.time()
        window_start = now - self.window_seconds
        with self._lock:
            timestamps = self._history[client_key]
            # Retain only timestamps within the active sliding window
            valid_timestamps = [t for t in timestamps if t > window_start]
            if len(valid_timestamps) >= self.requests_limit:
                oldest_timestamp = valid_timestamps[0]
                retry_after = max(1, int(self.window_seconds - (now - oldest_timestamp)))
                self._history[client_key] = valid_timestamps
                return False, retry_after

            valid_timestamps.append(now)
            self._history[client_key] = valid_timestamps
            return True, 0

    def check(self, request: Request, session_id: str | None = None) -> None:
        """Enforce rate limit, raising HTTP 429 if exceeded."""
        key = self.get_client_identifier(request, session_id=session_id)
        allowed, retry_after = self.is_allowed(key)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Đã vượt quá giới hạn {self.requests_limit} yêu cầu trong "
                    f"{self.window_seconds // 60} phút. Vui lòng thử lại sau."
                ),
                headers={"Retry-After": str(retry_after)},
            )

    def reset(self) -> None:
        """Reset rate limiter state (used in testing)."""
        with self._lock:
            self._history.clear()


chat_rate_limiter = ChatRateLimiter(requests_limit=15, window_seconds=60)
login_rate_limiter = ChatRateLimiter(requests_limit=5, window_seconds=60)

# Helpers
def _resolve_data_dir() -> Path:
    d = settings.data_dir
    if not d.is_absolute():
        d = ROOT / d
    return d

data_dir_resolved = _resolve_data_dir()
assembler = CaseAssembler(data_dir=data_dir_resolved, use_db=True)
# OCR_ADAPTER=auto -> fallback (Parse, then VLM) when NVIDIA_API_KEY is set, otherwise mock.
_ocr_kind = settings.ocr_adapter.lower()
if _ocr_kind == "auto":
    _ocr_kind = "fallback" if settings.nvidia_api_key else "mock"
ocr_adapter = build_adapter(_ocr_kind, settings=settings, data_dir=data_dir_resolved)
policy_retriever = PolicyRetriever(settings=settings, data_dir=data_dir_resolved, use_db=True)
judge_adapter = build_judge_adapter(settings=settings, data_dir=data_dir_resolved)

_jobs: dict[str, dict[str, Any]] = {}


def _seed_cases() -> None:
    """Idempotently seed fixture cases into DB so foreign keys resolve."""
    try:
        data_dir = _resolve_data_dir()
        cases = read_jsonl(data_dir / "cases.jsonl")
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
                    violation_type=c.get("violation_type"),
                    # Cửa sổ quét của judge; thiếu thì rơi về occurred_at..flagged_at và bỏ sót dữ liệu trước giờ phát sinh.
                    violation_from=datetime.fromisoformat(c["violation_from"]) if c.get("violation_from") else None,
                    violation_to=datetime.fromisoformat(c["violation_to"]) if c.get("violation_to") else None,
                )
            )


def _seed_users() -> None:
    """Idempotently create login accounts for the drivers and reviewers found in the dataset."""
    password = settings.demo_user_password
    if not password:
        logger.warning("DEMO_USER_PASSWORD is empty: no users seeded, nobody can log in.")
        return
    data_dir = _resolve_data_dir()
    try:
        drivers = {c["driver_ref"] for c in read_jsonl(data_dir / "cases.jsonl")}
    except (OSError, FileNotFoundError, KeyError):
        return
    try:
        reviewers = {g["annotator_ref"] for g in read_jsonl(data_dir / "gold_labels.jsonl") if g.get("annotator_ref")}
    except (OSError, FileNotFoundError, KeyError):
        reviewers = set()
    accounts = {ref: ("DRIVER", f"Tài xế {ref}") for ref in sorted(drivers)}
    accounts.update({ref: ("REVIEWER", f"Chuyên viên {ref}") for ref in sorted(reviewers)})
    try:  # optional users.jsonl: extra accounts and real display names (e.g. data/test)
        for u in read_jsonl(data_dir / "users.jsonl"):
            accounts[u["user_ref"]] = (u["role"], u["display_name"])
    except (OSError, FileNotFoundError, KeyError):
        pass
    accounts = [(ref, role, name) for ref, (role, name) in accounts.items()]
    with session_scope() as session:
        existing = {u.user_ref: u for u in session.query(UserORM).all()}
        for ref, role, name in accounts:
            user = existing.get(ref)
            if user is None:
                session.add(UserORM(user_ref=ref, role=role, display_name=name, password_hash=hash_password(password)))
            elif not verify_password(password, user.password_hash):
                # .env is the source of truth for seeded accounts: changing DEMO_USER_PASSWORD + restart applies it.
                user.password_hash = hash_password(password)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    _seed_cases()
    _seed_users()
    seed_violation_catalog()  # danh mục loại vi phạm: nạp từ JSON nếu DB chưa có (idempotent)
    try:  # fills explanations / evidence / tickets from the fixture files (idempotent)
        import_synthetic_data(str(_resolve_data_dir()))
    except Exception as exc:
        logger.warning("Could not import fixture data into DB: %s", exc)
    try:  # assembler đọc DB: thiếu trips/events/GPS thì case detail 404 (idempotent)
        from scripts.load_test_data import load_data
        load_data(str(_resolve_data_dir()))
    except Exception as exc:
        logger.warning("Could not load trips/events/GPS into DB: %s", exc)


def _case_or_404(case_id: str) -> CaseORM:
    with session_scope() as session:
        case = session.query(CaseORM).filter_by(case_id=case_id).first()
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
    return case


def _scope_driver(user: UserORM, driver_ref: str | None) -> str | None:
    """Drivers only ever see their own data; reviewers may filter by any driver."""
    return user.user_ref if user.role == "DRIVER" else driver_ref


def _check_case_access(user: UserORM, case_id: str) -> None:
    case = _case_or_404(case_id)
    if user.role == "DRIVER" and case.driver_ref != user.user_ref:
        # 404 rather than 403 so drivers cannot probe which case ids exist.
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found")


DECISION_STATUS = {
    "APPROVE": "REVIEW_COMPLETED",
    "CONFIRM_VIOLATION": "REVIEW_COMPLETED",
    "REQUEST_MORE_INFO": "NEEDS_MORE_INFORMATION",
}


def _require_reviewer(user: UserORM) -> None:
    if user.role != "REVIEWER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ chuyên viên thẩm định được thực hiện thao tác này")


def _with_db_status(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The DB is the live source of case status; the fixture's status is only the starting value."""
    with session_scope() as session:
        live = dict(session.query(CaseORM.case_id, CaseORM.status).all())
    return [{**c, "status": live.get(c["case_id"], c.get("status", "SUBMITTED"))} for c in cases]


def _latest_decisions() -> dict[str, dict[str, Any]]:
    """Latest reviewer decision per case (rows are append-only, later ids overwrite earlier)."""
    with session_scope() as session:
        rows = session.query(ReviewerDecisionORM).order_by(ReviewerDecisionORM.id).all()
        return {
            r.case_id: {
                "decision": r.decision,
                "comment": r.comment,
                "reviewer_ref": r.reviewer_ref,
                "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            }
            for r in rows
        }


def _pdf_first_page_png(pdf_path: Path) -> Path | None:
    """Render page 1 of a PDF to a cached PNG so the image OCR/VLM adapters can read it."""
    png = pdf_path.with_suffix(".page1.png")
    if png.exists():
        return png
    try:
        import pypdfium2
        pypdfium2.PdfDocument(str(pdf_path))[0].render(scale=2).to_pil().convert("RGB").save(png)
        return png
    except Exception as exc:
        logger.warning("Could not render PDF %s: %s", pdf_path.name, exc)
        return None


def _run_ai_assessment(case_id: str) -> dict[str, Any]:
    """Execute the full AI assessment pipeline on a case."""
    data_dir_name = settings.data_dir.name
    try:
        case = assembler.load_case(case_id)
    except Exception:
        # Fallback to direct baseline
        return assess_case(ROOT, case_id, data_dir_name=data_dir_name)

    # 1. OCR evidence images if present
    ocr_results = []
    evidence_image_paths = []
    for ev in case.get("evidence", []):
        file_path = Path(ev.get("file_path", ""))
        if file_path.exists() and ev.get("mime_type") == "application/pdf":
            file_path = _pdf_first_page_png(file_path) or file_path  # shortcut: only page 1 is read
        if file_path.exists() and file_path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            ocr_res = ocr_adapter.extract(ev.get("evidence_id", ""), file_path)
            ocr_dict = ocr_res.to_dict()
            ocr_results.append(ocr_dict)
            evidence_image_paths.append(str(file_path))
            try:  # lưu OCR chỉ để tra cứu sau; lỗi ghi DB không được làm hỏng thẩm định
                if not case_repo.get_ocr_result(ocr_res.evidence_id):  # chạy lại không nhân đôi dòng
                    case_repo.create_ocr_result(
                        {
                            "evidence_id": ocr_res.evidence_id,
                            "case_id": case_id,
                            "status": ocr_res.status,
                            "fields_json": json.dumps(ocr_dict.get("fields", []), ensure_ascii=False),
                            "quality_flags_json": json.dumps(ocr_dict.get("quality_flags", []), ensure_ascii=False),
                            "error_message": ocr_res.error_message,
                            "source_ref": ocr_res.source_ref,
                        }
                    )
            except Exception:
                logger.warning("Không lưu được OCR của %s", ocr_res.evidence_id, exc_info=True)

    # 2. Retrieve policy clauses via RAG
    explanation_text = case.get("explanation", {}).get("text", "")
    retriever_result = policy_retriever.retrieve(case, query=explanation_text)
    retrieved_clauses = [
        {
            "clause_id": c.clause_id,
            "policy_id": c.policy_id,
            "version": c.version,
            "text": c.text,
            "source_ref": c.source_ref,
            "score": c.score,
            "stance": c.stance,
        }
        for c in retriever_result
    ]

    # 3. Deterministic baseline assessment
    # Pass the DB-loaded case and the DB-retrieved clauses so assess_case does
    # not re-read case content or policies from JSON fixtures.
    baseline = assess_case(
        ROOT,
        case_id,
        data_dir_name=data_dir_name,
        ocr_results=ocr_results,
        retrieved_clauses=retrieved_clauses,
        case=case,
        policies=retrieved_clauses,
    )

    # 4. Optional VLM judge advisory
    judge_req = JudgeRequest(
        case_id=case_id,
        case_version=case.get("case_version", 1),
        explanation_text=explanation_text or "(Tài xế chưa nộp giải trình)",  # JudgeRequest rejects empty text
        explanation_evidence_ids=case.get("explanation", {}).get("evidence_ids", []),
        ocr_results=ocr_results,
        retrieved_clauses=retrieved_clauses,
        evidence_image_paths=evidence_image_paths,
        system_events=case.get("events", []),
        trip_planned_dropoff=case.get("trip", {}).get("planned_dropoff"),
        trip_recorded_dropoff=case.get("trip", {}).get("recorded_dropoff"),
    )
    judge_req._flag_reason = case.get("flag_reason", "")
    judge_resp = judge_adapter.evaluate(judge_req)

    sug = judge_resp.suggestion if judge_resp else None
    used_judge = should_use_judge_suggestion(judge_resp)
    if used_judge:
        logger.info(
            "Judge evaluated case=%s used_judge=True outcome=%s confidence=%s parse_failed=%s has_raw=%s mode=%s",
            case_id,
            sug.suggested_outcome.value if sug and sug.suggested_outcome else None,
            sug.confidence if sug else None,
            getattr(sug, "_parse_failed", False) if sug else None,
            bool(judge_resp and judge_resp.raw_vlm_response is not None),
            sug.mode if sug else None,
        )
    else:
        logger.warning(
            "Judge fallback to baseline case=%s used_judge=False outcome=%s confidence=%s parse_failed=%s has_raw=%s mode=%s draft_preview=%r",
            case_id,
            sug.suggested_outcome.value if sug and sug.suggested_outcome else None,
            sug.confidence if sug else None,
            getattr(sug, "_parse_failed", False) if sug else None,
            bool(judge_resp and judge_resp.raw_vlm_response is not None),
            sug.mode if sug else None,
            ((sug.draft_reasoning or "")[:300]) if sug else None,
        )

    result = baseline
    if used_judge:
        analysis_id = f"DEMO_A_{case_id}_v{case.get('case_version', 1)}"
        result = suggestion_to_assessment(judge_resp.suggestion, analysis_id)
    result = {**result, "notes": baseline.get("notes", [])}  # lưu ý tất định của baseline đúng với cả kết quả judge
    # LLM đã thật sự trả lời (có phản hồi thô, đọc được JSON): danh sách thiếu của nó là kết quả, kể cả khi rỗng.
    llm_answered = judge_resp.raw_vlm_response is not None and not getattr(judge_resp.suggestion, "_parse_failed", False)
    return _facts_from_scan(result, judge_resp.suggestion, judge_req.explanation_evidence_ids, case, llm_answered)


# Fact quét bảng của judge luôn mở đầu bằng "[<data_status>]" (xem JudgeAdapter._deterministic_outcome).
_SCAN_FACT = re.compile(r"\[(FOUND|NO_EVENT|SOURCE_ERROR)\]")
# Câu chung chung cũ (trước khi catalog có `evidence`): kết quả đã lưu còn câu này thì tính lại danh sách thiếu khi đọc.
_GENERIC_MISSING = "Bổ sung: ảnh, biên nhận hoặc tài liệu độc lập (không do chính tài xế tạo ra) chứng minh lời giải trình."
_GENERIC_PREFIXES = ("Bổ sung: chứng từ độc lập (không do tài xế tự tạo)",)  # câu chung cũ/mới: không hiển thị, để trống thay thế


def _is_generic(m: str) -> bool:
    return m == _GENERIC_MISSING or m.startswith(_GENERIC_PREFIXES)


# DEMO_D104, CUST_09570619, MER_DEMO_59, SHIFT_B, PICKED_UP… và mã trạng thái một từ (DELIVERED, TIMEOUT…)
_INTERNAL_CODE = re.compile(r"(?<![\w-])(?:[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+|DELIVERED|REFUNDED|TIMEOUT|ACCEPT|REJECT|PICKUP|COMPLETE)(?![\w-])")
_COORDS = re.compile(r"-?\d{1,3}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}")


def _clean_missing(item: str) -> str:
    """Bỏ mã nội bộ và toạ độ thô khỏi mục thiếu (chuyên viên không cần, tốn chữ); dọn ngoặc/dấu câu thừa sau khi bỏ."""
    t = _COORDS.sub("", _INTERNAL_CODE.sub("", item))
    t = re.sub(r"\(\s*[,;/]*\s*\)", "", t)  # ngoặc rỗng
    t = re.sub(r"\s+([,;)])", r"\1", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"(?:,\s*){2,}", ", ", t)
    t = re.sub(r"\s{2,}", " ", t)
    return t.strip(" ,;")


def _missing_for(outcome: Any, judge_items: list[str], facts: list[Any], case: dict[str, Any] | None,
                 matched_reason_id: str | None = None, llm_answered: bool = False) -> list[str]:
    """Chứng từ tài xế còn thiếu (chỉ khi INSUFFICIENT_EVIDENCE). Ưu tiên danh sách LLM judge nêu (đã loại mã nội bộ, tối đa 3 mục).
    LLM trả rỗng, không chạy được (luật tất định, lỗi, thiếu key, sai định dạng) thì dự phòng bằng catalog: chứng từ của lý do khớp
    cho các bảng đã quét mà không có bản ghi, hoặc chứng từ của chính lý do nếu mọi bảng đều có dữ liệu (scan_registry.evidence_requests).
    Kết luận IE mà không có gì để xin thì để trống."""
    if str(getattr(outcome, "value", outcome)) != "INSUFFICIENT_EVIDENCE":
        return []
    items = [c for m in judge_items if not _is_generic(m) and (c := _clean_missing(m)).startswith("Bổ sung")]
    if items:
        return items[:3]
    case = case or {}
    explanation = case.get("explanation") or {}
    entry = violation_entry(case.get("violation_type"))
    reason = resolve_reason(entry, explanation.get("reason_code"), matched_reason_id, text=explanation.get("text") or "")
    when = when_phrase(case.get("violation_from") or case.get("occurred_at"), case.get("violation_to") or case.get("flagged_at"))
    items = evidence_requests(entry, reason, facts, when)
    # Case cũ không có loại vi phạm trong catalog: vẫn phải nói tài xế cần nộp gì.
    return items  # không có chứng từ cụ thể nào → để trống


def _refresh_missing(case_id: str, assessment: dict[str, Any]) -> dict[str, Any]:
    """Kết quả đã lưu từ trước còn câu thiếu chung chung → tính lại từ facts đã lưu (không phải chạy lại judge)."""
    if not any(_is_generic(m) for m in (assessment.get("missing_information") or [])):
        return assessment
    try:
        case = assembler.load_case(case_id)
    except Exception:
        return assessment
    missing = _missing_for(assessment.get("assessment"), assessment["missing_information"], assessment.get("facts", []), case)
    return {**assessment, "missing_information": missing}


def _facts_from_scan(assessment: dict[str, Any], suggestion: Any, evidence_ids: list[str],
                     case: dict[str, Any] | None = None, llm_answered: bool = False) -> dict[str, Any]:
    """Facts hiển thị cho chuyên viên: bỏ fact rút từ OCR/ảnh (ảnh đã nằm ở mục Tài liệu đính kèm), thêm dữ liệu quét bảng.

    Dữ liệu quét có trong ``suggestion.facts`` dù kết quả cuối là baseline (judge dưới ngưỡng tin cậy), nên phải ghép lại ở đây.
    """
    def from_image(f: dict[str, Any]) -> bool:  # ref kiểu "image_1", "OCR_EV_x", "evidence:EV_x:page1" hoặc "EV_x"
        return any(r.startswith("image_") or any(i in r for i in evidence_ids) for r in f.get("source_refs", []) if r)

    kept = [f for f in assessment.get("facts", []) if not from_image(f)]
    have = {f["text"] for f in kept}
    scan = [
        f.model_dump()
        for f in (suggestion.facts if suggestion else [])
        if _SCAN_FACT.match(f.text) and f.text not in have
    ]
    # "Thông tin còn thiếu" gửi tài xế = chứng từ tài xế có thể nộp thêm: mục judge nêu (mở đầu "Bổ sung") + chứng từ theo catalog
    # thay cho bảng hệ thống không có bản ghi. Chỉ khi chưa đủ bằng chứng.
    judge_items = [m for m in (suggestion.missing_information if suggestion else []) if m and m.startswith("Bổ sung")]
    facts = scan + kept
    missing = _missing_for(assessment.get("assessment"), judge_items, facts, case, getattr(suggestion, "matched_reason_id", None),
                           llm_answered)
    return {**assessment, "facts": facts, "missing_information": missing}


# ── Core Endpoints ───────────────────────────────────────────────────────────

@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint providing runtime provider info."""
    return {
        "status": "healthy",
        "llm_provider": settings.llm_provider,
        "deepseek_model": settings.deepseek_model,
        "nim_model": settings.nim_model_agent,
    }


# ── Auth & Users ─────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    user_ref: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


def _user_public(user: UserORM) -> dict[str, str]:
    return {"user_ref": user.user_ref, "role": user.role, "display_name": user.display_name}


@app.post("/api/auth/login")
async def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, str]:
    # Keyed on the socket IP only: client-supplied session/forwarded headers would let attackers dodge the limit.
    allowed, retry_after = login_rate_limiter.is_allowed(f"login:{request.client.host if request.client else 'unknown'}")
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Đăng nhập sai quá nhiều lần. Vui lòng thử lại sau.",
            headers={"Retry-After": str(retry_after)},
        )
    with session_scope() as session:
        user = session.query(UserORM).filter_by(user_ref=payload.user_ref.strip()).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sai mã hoặc mật khẩu")
    response.set_cookie(
        settings.session_cookie_name,
        make_session_token(user.user_ref),
        max_age=settings.session_max_age_seconds,
        httponly=True,
        samesite="lax",
    )
    return _user_public(user)


@app.post("/api/auth/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie(settings.session_cookie_name)
    return {"status": "logged_out"}


@app.get("/api/auth/me")
async def me(user: UserORM = Depends(current_user)) -> dict[str, str]:
    return _user_public(user)


@app.get("/api/users")
async def list_users(user: UserORM = Depends(current_user)) -> list[dict[str, str]]:
    if user.role != "REVIEWER":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Chỉ chuyên viên kiểm định được xem danh sách user")
    with session_scope() as session:
        return [_user_public(u) for u in session.query(UserORM).order_by(UserORM.role, UserORM.user_ref).all()]


# ── Chatbot RAG Endpoints ───────────────────────────────────────────────────

@app.get("/api/chat/suggestions")
async def get_chat_suggestions() -> dict[str, Any]:
    """Return dynamically recommended frequent questions and thematic action guides."""
    top_questions = faq_engine.get_top_frequent_questions(top_k=5)
    if hasattr(faq_engine, "get_recommended_actions"):
        themes = faq_engine.get_recommended_actions()
    else:
        themes = []
    return {
        "frequent_questions": top_questions,
        "themes": themes,
    }


def _chat_case_info(user: UserORM | None, request: ChatbotQueryRequest) -> dict[str, Any] | None:
    """Facts about the case the driver is chatting about, so the bot can answer 'lỗi này là gì?'.

    Only the driver's own case is used; anything else is dropped (and the case binding cleared).
    """
    if not request.case_id:
        return None
    target_id = "DEMO_C001" if request.case_id == "VIO-2026-001" else request.case_id
    try:
        if user is not None:
            _check_case_access(user, target_id)
        case = assembler.load_case(target_id)
    except Exception:
        request.case_id = None
        return None
    return {
        "case_id": target_id,
        "trip_id": case.get("trip_id"),
        "thoi_gian_bat_dau_chuyen": case.get("trip", {}).get("started_at"),
        "thoi_gian_ket_thuc_chuyen": case.get("trip", {}).get("ended_at"),
        "flag_reason": case.get("flag_reason"),
        "flag_source": case.get("flag_source"),
        "thoi_diem_xay_ra_su_viec": case.get("occurred_at"),
        "thoi_diem_he_thong_gan_co": case.get("flagged_at"),
        "gps_availability": case.get("gps_availability"),
        "status": _with_db_status([case])[0]["status"],
        "driver_explanation": case.get("explanation", {}).get("text") or "(chưa nộp giải trình)",
        "system_events": [
            {"type": e.get("type"), "verification": e.get("verification")} for e in case.get("events", [])
        ],
    }


@app.post("/api/chat/stream")
async def chat_stream_endpoint(
    request: ChatbotQueryRequest,
    http_request: Request,
    user: UserORM | None = Depends(optional_user),
) -> StreamingResponse:
    """Stream response tokens token-by-token in real-time via Server-Sent Events (SSE)."""
    chat_rate_limiter.check(http_request, session_id=request.session_id)
    if user is not None and user.role == "DRIVER":
        request.driver_ref = user.user_ref
    case_info = _chat_case_info(user, request)

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            async for chunk in pipeline.answer_query_stream(request, case_info=case_info):
                if chunk.type == ChatbotStreamChunkType.TOKEN:
                    payload = json.dumps(
                        {"type": "token", "token": chunk.token},
                        ensure_ascii=False,
                    )
                    yield f"data: {payload}\n\n"
                elif chunk.type == ChatbotStreamChunkType.DONE:
                    resp_dict = (
                        chunk.response.model_dump(mode="json")
                        if chunk.response
                        else {}
                    )
                    payload = json.dumps(
                        {"type": "done", "response": resp_dict},
                        ensure_ascii=False,
                    )
                    yield f"data: {payload}\n\n"

            yield "data: [DONE]\n\n"

        except Exception as exc:
            logger.error("Error in streaming chat endpoint: %s", exc, exc_info=True)
            err_payload = json.dumps(
                {"type": "error", "error": "Trợ lý AI đang gặp sự cố, vui lòng thử lại sau."},
                ensure_ascii=False,
            )
            yield f"data: {err_payload}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Type": "text/event-stream; charset=utf-8",
        },
    )


@app.post("/api/chat", response_model=ChatbotResponse)
@app.post("/chatbot/query", response_model=ChatbotResponse)
async def chat_endpoint(
    request: ChatbotQueryRequest,
    http_request: Request,
    user: UserORM | None = Depends(optional_user),
) -> ChatbotResponse:
    """Non-streaming Q&A endpoint returning the complete grounded response."""
    chat_rate_limiter.check(http_request, session_id=request.session_id)
    if user is not None and user.role == "DRIVER":
        request.driver_ref = user.user_ref
    try:
        response = await pipeline.answer_query(request, case_info=_chat_case_info(user, request))
        return response
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error in chat endpoint: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Trợ lý AI đang gặp sự cố, vui lòng thử lại sau.")


@app.get("/api/chat/sessions/{session_id}/history", response_model=ChatSessionHistoryResponse)
@app.get("/chatbot/sessions/{session_id}/history", response_model=ChatSessionHistoryResponse)
async def get_session_history(session_id: str, user: UserORM = Depends(current_user)) -> ChatSessionHistoryResponse:
    """Retrieve full conversation history for a given chat session (a driver only sees their own)."""
    sess = chat_repo.get_session(session_id)
    if not sess or (user.role == "DRIVER" and sess.driver_ref != user.user_ref):
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    messages = chat_repo.get_session_messages(session_id, limit=100)
    chat_messages = [
        ChatMessage(
            role=MessageRole(m["role"]),
            content=m["content"],
        )
        for m in messages
    ]
    return ChatSessionHistoryResponse(
        session_id=session_id,
        driver_ref=sess.driver_ref,
        case_id=sess.case_id,
        messages=chat_messages,
        total_messages=len(chat_messages),
    )


@app.delete("/api/chat/sessions/{session_id}")
@app.delete("/chatbot/sessions/{session_id}")
async def delete_session(session_id: str, user: UserORM = Depends(current_user)) -> dict[str, str]:
    """Delete a chat session and its complete message history (a driver only their own)."""
    sess = chat_repo.get_session(session_id)
    if sess and user.role == "DRIVER" and sess.driver_ref != user.user_ref:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    deleted = chat_repo.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return {"status": "deleted", "session_id": session_id}


@app.get("/api/chat/drivers/{driver_ref}/sessions", response_model=list[dict[str, Any]])
async def list_driver_sessions(driver_ref: str, user: UserORM = Depends(current_user)) -> list[dict[str, Any]]:
    """List recent chat sessions for a specific driver."""
    driver_ref = _scope_driver(user, driver_ref) or driver_ref
    return chat_repo.list_driver_sessions(driver_ref)


# ── Case Adjudication & Driver UI Endpoints ─────────────────────────────────

@app.get("/api/cases")
async def list_cases(
    driver_ref: str | None = None,
    status: str | None = None,
    limit: int = 100,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """List cases with pre-computed AI assessment summaries directly from synthetic_100."""
    driver_ref = _scope_driver(user, driver_ref)
    if not isinstance(limit, int):
        limit = 100
    data_dir = _resolve_data_dir()
    try:
        cases = read_jsonl(data_dir / "cases.jsonl")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read cases: {exc}")

    # Preload gold labels and explanations for fast AI pre-check summaries
    gold_map: dict[str, Any] = {}
    try:
        for g in read_jsonl(data_dir / "gold_labels.jsonl"):
            gold_map[g["case_id"]] = g
    except Exception:
        pass

    expl_map: dict[str, Any] = {}
    try:
        for e in read_jsonl(data_dir / "explanations.jsonl"):
            expl_map[e["case_id"]] = e
    except Exception:
        pass

    results: list[dict[str, Any]] = []
    decisions = _latest_decisions()
    with session_scope() as session:  # đã quét = có kết quả đã lưu, hoặc có bản ghi `analyses` (các lần quét trước khi có analysis_results)
        saved = {r.case_id: r.result_json for r in session.query(AnalysisResultORM).all()}
        scanned = set(saved)
        scanned |= {r[0] for r in session.query(AnalysisORM.case_id).filter_by(status="SUCCEEDED").all()}

    for c in _with_db_status(cases):
        cid = c["case_id"]
        c_driver = c.get("driver_ref", "")
        decision = decisions.get(cid)
        c_status = c["status"]

        if driver_ref and c_driver != driver_ref:
            continue
        if status and c_status != status:
            continue

        gold = gold_map.get(cid)
        if gold:
            ai_verdict = gold.get("label", "INSUFFICIENT_EVIDENCE")
            reasons = gold.get("reasons", [])
            ai_draft = reasons[0] if reasons else "Nhận định phù hợp quy chế."
            policy_ids = gold.get("applicable_clause_ids", [])
        else:
            ai_verdict = "INSUFFICIENT_EVIDENCE"
            ai_draft = "Chưa có nhận định AI"
            policy_ids = []

        flag_reason = c.get("flag_reason", "")
        # Thông tin còn thiếu của lần thẩm định gần nhất, đúng như chuyên viên thấy. Chưa nộp (AWAITING_EXPLANATION) thì không hiện.
        evidence_needed = _refresh_missing(cid, json.loads(saved[cid])).get("missing_information", []) if cid in saved and c_status != "AWAITING_EXPLANATION" else []

        expl = expl_map.get(cid)
        explanation_text = expl.get("text", "") if expl else ""

        summary_item = {
            "case_id": cid,
            "trip_id": c.get("trip_id", ""),
            "driver_ref": c_driver,
            "tenant_id": c.get("tenant_id", "DEMO_TENANT"),
            "market": c.get("market", "VN"),
            "use_case_code": c.get("use_case_code", ""),
            "occurred_at": c.get("occurred_at", ""),
            "flagged_at": c.get("flagged_at", ""),
            "submitted_at": expl.get("submitted_at", "") if expl else "",
            "flag_reason": flag_reason,
            "flag_source": c.get("flag_source", ""),
            "case_version": c.get("case_version", 1),
            "gps_availability": c.get("gps_availability", "AVAILABLE"),
            "status": c_status,
            "reviewer_decision": decision,
            "ai_scanned": cid in scanned,
            "evidence_needed": evidence_needed,
            "explanation": explanation_text,
            "ai_pre_check": {
                "verdict": ai_verdict,
                "policy": f"Chính sách GSM: {', '.join(sorted(set(policy_ids))[:3]) or 'Quy chế Vận hành'}",
                "summary": ai_draft,
                "recommended_action": "SUBMIT_APPEAL" if c_status in ("AWAITING_EXPLANATION", "PENDING_REVIEW") else ("APPROVE" if ai_verdict == "SUPPORTED" else "REQUEST_MORE_INFORMATION"),
            },
        }
        results.append(summary_item)

    # Open cases first, resolved last; newest flag first within each group.
    results.sort(key=lambda r: r["flagged_at"], reverse=True)
    results.sort(key=lambda r: r["status"] == "REVIEW_COMPLETED")
    return {
        "cases": results[:limit],
        "total": len(results),
    }


@app.get("/api/cases/{case_id}")
async def get_case_detail(
    case_id: str = PathParam(..., min_length=1),
    assess: bool = True,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Retrieve detailed case information with telematics, events, and AI assessment.

    ``assess=false`` skips the (slow, LLM-backed) assessment for read-only detail views.
    """
    if case_id == "VIO-2026-001":
        # Map to flagship case DEMO_C001 with enriched data
        target_id = "DEMO_C001"
    else:
        target_id = case_id
    _check_case_access(user, target_id)

    try:
        case = assembler.load_case(target_id)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Case {case_id} not found: {exc}")

    assessment = await asyncio.to_thread(_run_ai_assessment, target_id) if assess else None
    decision = _latest_decisions().get(target_id)
    try:
        rule_evidence = collect_rule_evidence(case)
    except Exception as exc:
        logger.warning("Failed to collect rule_evidence for %s: %s", target_id, exc)
        rule_evidence = None
    case_public = {k: v for k, v in case.items() if k not in ["trip", "events", "explanation", "evidence", "policies", "gps_points"]}
    case_public["status"] = _with_db_status([case_public])[0]["status"]

    return {
        "case_id": case_id,
        "internal_case_id": target_id,
        "case": case_public,
        "reviewer_decision": decision,
        "trip": case.get("trip", {}),
        "events": case.get("events", []),
        "explanation": case.get("explanation", {}),
        # file_path is a server-side location: never send it to the browser (see evidence file route).
        "evidence": [{k: v for k, v in e.items() if k != "file_path"} for e in case.get("evidence", [])],
        "policies": case.get("policies", []),
        "rule_evidence": rule_evidence,
        "gps_points_count": len(case.get("gps_points", [])),
        "gps_points": case.get("gps_points", []),
        "ai_assessment": assessment,
    }


@app.get("/api/cases/{case_id}/evidence/{evidence_id}/file")
async def get_evidence_file(
    case_id: str = PathParam(..., min_length=1),
    evidence_id: str = PathParam(..., min_length=1),
    user: UserORM = Depends(current_user),
) -> FileResponse:
    """Serve an evidence image to the case's driver or any reviewer."""
    _check_case_access(user, case_id)
    try:
        item = assembler.evidence_loader.validate_case_ownership(evidence_id, case_id, data_dir=assembler.data_dir)
    except ValueError:  # unknown id or evidence of another case
        raise HTTPException(status_code=404, detail="Không tìm thấy bằng chứng")
    if not item["exists"]:
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp bằng chứng")
    return FileResponse(item["file_path"], media_type=item.get("mime_type") or "application/octet-stream")


class ReviewerDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REQUEST_MORE_INFO", "CONFIRM_VIOLATION"]
    comment: str = Field(..., min_length=10, max_length=2000)
    # Chỉ dùng với REQUEST_MORE_INFO: tài xế thấy cụ thể cần bổ sung gì và hạn nộp.
    requested_items: list[str] = Field(default_factory=list, max_length=10)
    due_at: datetime | None = None


@app.post("/api/cases/{case_id}/decision")
async def record_reviewer_decision(
    case_id: str = PathParam(..., min_length=1),
    payload: ReviewerDecisionRequest = ...,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Record the reviewer's call. It only sets the case status; no penalty is applied automatically."""
    _require_reviewer(user)
    _case_or_404(case_id)
    detail = {}
    if payload.decision == "REQUEST_MORE_INFO":
        detail = {"requested_items": [i.strip() for i in payload.requested_items if i.strip()],
                  "due_at": payload.due_at.isoformat() if payload.due_at else None}
    try:
        with session_scope() as session:
            case_row = session.query(CaseORM).filter_by(case_id=case_id).one()
            workflow.transition(session, case_row, DECISION_STATUS[payload.decision], user.user_ref,
                                note=payload.decision, detail={**detail, "comment": payload.comment.strip()})
            session.add(ReviewerDecisionORM(
                case_id=case_id,
                reviewer_ref=user.user_ref,
                decision=payload.decision,
                comment=payload.comment.strip(),
            ))
    except workflow.InvalidTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    _record_ticket_review(case_id, user.user_ref, payload.decision, payload.comment.strip())
    return {"case_id": case_id, "decision": payload.decision, "status": DECISION_STATUS[payload.decision]}


@app.get("/api/cases/{case_id}/history")
async def case_history(
    case_id: str = PathParam(..., min_length=1),
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Lịch sử trạng thái (case_events) và các phiên bản giải trình của hồ sơ; tài xế chỉ xem hồ sơ của mình."""
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    _check_case_access(user, target_id)
    with session_scope() as session:
        events = session.query(workflow.CaseEventORM).filter_by(case_id=target_id).order_by(workflow.CaseEventORM.id).all()
        versions = session.query(ExplanationORM).filter_by(case_id=target_id).order_by(ExplanationORM.version).all()
        return {
            "case_id": target_id,
            "events": [
                {"from": e.from_status, "to": e.to_status, "actor": e.actor_ref, "note": e.note,
                 "detail": json.loads(e.detail or "{}"), "at": e.at.isoformat()}
                for e in events
            ],
            "explanations": [
                {"explanation_id": x.explanation_id, "version": x.version, "text": x.text, "submitted_at": x.submitted_at.isoformat()}
                for x in versions
            ],
        }


def _notification(e: workflow.CaseEventORM, driver_ref: str) -> dict[str, Any]:
    d = json.loads(e.detail or "{}")
    if e.to_status == "SUBMITTED":
        kind, title = "NEW_APPEAL", f"Giải trình mới từ tài xế {driver_ref}"
        body = f"Hồ sơ {e.case_id} · phiên bản {d.get('version', 1)} đang chờ thẩm định"
    elif e.to_status == "NEEDS_MORE_INFORMATION":
        kind, title = "MORE_INFO", f"Hồ sơ {e.case_id}: chuyên viên yêu cầu bổ sung"
        body = "; ".join(d.get("requested_items") or []) or d.get("comment", "")
        if d.get("due_at"):
            body += f" (hạn {d['due_at'][:10]})"
    else:
        kind = "COMPLETED"
        title = f"Hồ sơ {e.case_id}: " + ("giải trình được chấp nhận" if e.note == "APPROVE" else "đã có kết luận")
        body = d.get("comment", "")
    at = e.at if e.at.tzinfo else e.at.replace(tzinfo=timezone.utc)  # SQLite trả về datetime không múi giờ; giá trị luôn lưu UTC
    return {"id": e.id, "case_id": e.case_id, "kind": kind, "title": title, "body": body, "at": at.isoformat()}


@app.get("/api/notifications")
async def notifications(user: UserORM = Depends(current_user)) -> dict[str, Any]:
    """Thông báo suy ra từ nhật ký case_events (không có bảng riêng): tài xế nhận yêu cầu bổ sung / kết luận của hồ sơ mình,
    chuyên viên nhận giải trình mới nộp. Trạng thái đã đọc do trình duyệt giữ."""
    ev = workflow.CaseEventORM
    with session_scope() as session:
        q = session.query(ev, CaseORM.driver_ref).join(CaseORM, CaseORM.case_id == ev.case_id)
        if user.role == "DRIVER":
            q = q.filter(CaseORM.driver_ref == user.user_ref, ev.to_status.in_(("NEEDS_MORE_INFORMATION", "REVIEW_COMPLETED")))
        else:
            q = q.filter(ev.to_status == "SUBMITTED", ev.note == "APPEAL")
        return {"notifications": [_notification(e, driver_ref) for e, driver_ref in q.order_by(ev.id.desc()).limit(30).all()]}


@app.post("/api/cases/{case_id}/assess")
async def assess_case_endpoint(
    case_id: str = PathParam(..., min_length=1),
    retry: bool = False,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """AI assessment status for a case: returns the cached result at once, or starts a background run.

    ``status`` is RUNNING (poll again), SUCCEEDED (``assessment`` is set) or FAILED (POST with retry=true to rerun).
    """
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    _check_case_access(user, target_id)
    state = _ensure_assessment(target_id, force=retry)
    return {"case_id": case_id, "status": state["status"], "assessment": state["assessment"]}


EVIDENCE_TYPES = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "application/pdf": ".pdf",
}
EVIDENCE_MAX_BYTES = 10 * 1024 * 1024
EVIDENCE_MAX_FILES = 5
_MAGIC = {"image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff", "image/webp": b"RIFF", "application/pdf": b"%PDF"}
_evidence_lock = threading.Lock()  # shortcut: chỉ an toàn trong 1 process; nhiều worker thì dùng unique constraint DB


@app.post("/api/cases/{case_id}/evidence", status_code=201)
async def upload_case_evidence(
    response: Response,
    case_id: str = PathParam(..., min_length=1),
    file: UploadFile = File(...),
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Attach an image/PDF to a case that is not finished yet (stored next to the synthetic evidence)."""
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    _check_case_access(user, target_id)
    case = _case_or_404(target_id)
    if case.status == "REVIEW_COMPLETED":
        raise HTTPException(status_code=409, detail="Hồ sơ đã hoàn thành, không thể bổ sung bằng chứng")
    ext = EVIDENCE_TYPES.get(file.content_type or "")
    if ext is None:
        raise HTTPException(status_code=415, detail="Chỉ hỗ trợ ảnh PNG/JPG/WEBP hoặc PDF")
    chunks, total = [], 0
    while chunk := await file.read(256 * 1024):  # dừng đọc ngay khi vượt giới hạn, không nạp cả tệp lớn vào RAM
        total += len(chunk)
        if total > EVIDENCE_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Tệp vượt quá 10 MB")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(_MAGIC[file.content_type]) :
        raise HTTPException(status_code=415, detail="Nội dung tệp không khớp định dạng khai báo")
    sha = hashlib.sha256(data).hexdigest()
    with _evidence_lock:
        # Gửi lại sau timeout/mất mạng: cùng hồ sơ + cùng nội dung → trả bản đã lưu, không tạo bản ghi mới.
        ev_dir = assembler.evidence_loader.evidence_dir
        for old in read_jsonl(ev_dir / "manifest.jsonl") if (ev_dir / "manifest.jsonl").exists() else []:
            if old.get("case_id") == target_id and old.get("sha256") == sha:
                response.status_code = 200
                return old
        return _store_evidence(target_id, user, file.content_type, ext, data, sha)


def _store_evidence(target_id: str, user: UserORM, mime: str, ext: str, data: bytes, sha: str) -> dict[str, Any]:
    evidence_id = f"EV_{uuid.uuid4().hex[:12]}"
    item = {
        "evidence_id": evidence_id,
        "case_id": target_id,
        "uploader_role": user.role,
        "mime_type": mime,
        "size_bytes": len(data),
        "sha256": sha,
        "storage_ref": f"{evidence_id}{ext}",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "claimed_captured_at": None,
        "synthetic": False,
    }
    ev_dir = assembler.evidence_loader.evidence_dir
    ev_dir.mkdir(parents=True, exist_ok=True)
    (ev_dir / item["storage_ref"]).write_bytes(data)
    with open(ev_dir / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")
    try:
        with session_scope() as session:
            session.add(EvidenceORM(
                evidence_id=evidence_id, case_id=target_id, uploader_role=user.role,
                mime_type=item["mime_type"], size_bytes=item["size_bytes"], sha256=item["sha256"],
                storage_ref=item["storage_ref"], uploaded_at=datetime.now(timezone.utc),
            ))
    except Exception as exc:
        logger.warning("Could not persist evidence to DB: %s", exc)
    return item


@app.delete("/api/cases/{case_id}/evidence/{evidence_id}")
async def delete_case_evidence(
    case_id: str = PathParam(..., min_length=1),
    evidence_id: str = PathParam(..., min_length=1),
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Driver removes an attachment uploaded by mistake. Refused once an explanation or ticket already cites it."""
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    _check_case_access(user, target_id)
    if _case_or_404(target_id).status == "REVIEW_COMPLETED":
        raise HTTPException(status_code=409, detail="Hồ sơ đã hoàn thành, không thể xóa bằng chứng")
    with _evidence_lock:
        with session_scope() as session:
            row = session.query(EvidenceORM).filter_by(evidence_id=evidence_id, case_id=target_id).first()
            if row is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy bằng chứng trong hồ sơ này")
            cited = any(evidence_id in e.evidence_ids for e in session.query(ExplanationORM).filter_by(case_id=target_id)) or any(
                evidence_id in json.loads(t.evidence_ids or "[]") for t in session.query(TicketORM).filter_by(case_id=target_id)
            )
            if cited:
                raise HTTPException(status_code=409, detail="Bằng chứng đã nằm trong giải trình đã nộp, không thể xóa")
            session.query(EvidenceOcrORM).filter_by(evidence_id=evidence_id).delete()
            storage_ref = row.storage_ref
            session.delete(row)
        # Bỏ dòng khỏi manifest trước khi xóa tệp, nếu không lần khởi động sau sẽ nạp lại bản ghi này từ manifest.
        ev_dir = assembler.evidence_loader.evidence_dir
        manifest = ev_dir / "manifest.jsonl"
        if manifest.exists():
            kept = [x for x in read_jsonl(manifest) if x.get("evidence_id") != evidence_id]
            manifest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in kept), encoding="utf-8")
        (ev_dir / storage_ref).unlink(missing_ok=True)
    return {"success": True, "evidence_id": evidence_id}


# The ticket table speaks FRAUD/NOT_FRAUD; the judge speaks about the explanation. Advisory only.
_SUGGESTED_FLAG = {"SUPPORTED": "NOT_FRAUD", "CONTRADICTED": "FRAUD", "INSUFFICIENT_EVIDENCE": "INSUFFICIENT_EVIDENCE"}
_REVIEW_FLAG = {"APPROVE": "NOT_FRAUD", "CONFIRM_VIOLATION": "FRAUD"}


def _save_analysis(assessment: dict[str, Any]) -> None:
    """Upsert the run into `analyses`. analysis_id is per case+case_version, so a re-run overwrites the row."""
    try:
        with session_scope() as session:
            row = session.query(AnalysisORM).filter_by(analysis_id=assessment["analysis_id"]).first()
            if row is None:
                row = AnalysisORM(analysis_id=assessment["analysis_id"], case_id=assessment["case_id"])
                session.add(row)
            row.case_version = assessment.get("case_version", 1)
            row.assessment = assessment["assessment"]
            row.mode = assessment.get("mode", "")
            row.status = "SUCCEEDED"
            row.created_at = datetime.now(timezone.utc)
    except Exception as exc:
        logger.warning("Could not persist analysis: %s", exc)


def _create_appeal_ticket(case_id: str, driver_ref: str, version: int, payload: Any) -> str | None:
    """Mirror an appeal into `tickets` right away. Bookkeeping must not fail the appeal."""
    ticket_id = f"TKT_{case_id}_v{version}"
    try:
        # Ticket có thể đã có sẵn (importer lúc khởi động đọc từ explanations.jsonl, hoặc client gửi lại sau timeout).
        if ticket_service.get_ticket(ticket_id) is None:
            ticket_service.create_ticket(case_id, driver_ref, payload.explanation, payload.evidence_ids, ticket_id=ticket_id)
        return ticket_id
    except Exception as exc:
        logger.warning("Could not record ticket for %s: %s", case_id, exc)
        return None


def _save_ticket_suggestion(ticket_id: str, assessment: dict[str, Any]) -> None:
    refs = sorted({r for k in ("facts", "unverified_claims") for i in assessment.get(k, []) for r in i.get("source_refs", [])})
    ticket_service.save_agent_suggestion(
        ticket_id, _SUGGESTED_FLAG.get(assessment.get("assessment"), "INSUFFICIENT_EVIDENCE"),
        assessment.get("policy_refs", []), refs,
    )


# Thẩm định AI (OCR + VLM + judge) chạy nền; JSON kết quả lưu DB (analysis_results) để chuyên viên mở ra là có ngay.
# _assessments chỉ là trạng thái đang chạy + bản cache trong bộ nhớ.
_assessments: dict[str, dict[str, Any]] = {}
_assess_lock = threading.Lock()
_assess_gen = 0


def _saved_assessment(case_id: str) -> dict[str, Any] | None:
    try:
        with session_scope() as session:
            row = session.get(AnalysisResultORM, case_id)
            return json.loads(row.result_json) if row else None
    except Exception as exc:
        logger.warning("Could not read saved assessment for %s: %s", case_id, exc)
        return None


def _store_assessment(case_id: str, assessment: dict[str, Any] | None) -> None:
    """Upsert the full result JSON; ``None`` deletes it (a new appeal makes the old result stale)."""
    try:
        with session_scope() as session:
            row = session.get(AnalysisResultORM, case_id)
            if assessment is None:
                if row:
                    session.delete(row)
            elif row:
                row.result_json = json.dumps(assessment, ensure_ascii=False)
                row.updated_at = datetime.now(timezone.utc)
            else:
                session.add(AnalysisResultORM(case_id=case_id, result_json=json.dumps(assessment, ensure_ascii=False)))
    except Exception as exc:
        logger.warning("Could not persist assessment for %s: %s", case_id, exc)


def _assessment_job(case_id: str, gen: int, ticket_id: str | None) -> None:
    result: dict[str, Any] = {"status": "FAILED", "assessment": None}
    try:
        assessment = _run_ai_assessment(case_id)
        _save_analysis(assessment)
        if ticket_id:
            try:
                _save_ticket_suggestion(ticket_id, assessment)
            except Exception as exc:
                logger.warning("Could not save agent suggestion for %s: %s", ticket_id, exc)
        result = {"status": "SUCCEEDED", "assessment": assessment}
    except Exception:
        logger.error("Background AI assessment failed for %s", case_id, exc_info=True)
    with _assess_lock:
        if _assessments.get(case_id, {}).get("gen") == gen:  # bỏ kết quả cũ nếu đã có lần gửi mới hơn
            _assessments[case_id] = {**result, "gen": gen}
            if result["assessment"]:
                _store_assessment(case_id, result["assessment"])


def _ensure_assessment(case_id: str, ticket_id: str | None = None, force: bool = False) -> dict[str, Any]:
    """Return the cached assessment state; start a background run when there is none, it failed, or force=True."""
    global _assess_gen
    with _assess_lock:
        cur = _assessments.get(case_id)
        if cur and not force:  # FAILED cũng giữ nguyên để client thấy lỗi; thử lại phải truyền force
            return cur
        if not cur and not force:
            saved = _saved_assessment(case_id)  # kết quả của lần chạy nền trước (kể cả trước khi restart)
            if saved:
                saved = _refresh_missing(case_id, saved)
                _assessments[case_id] = {"status": "SUCCEEDED", "assessment": saved, "gen": 0}
                return _assessments[case_id]
        if force:
            _store_assessment(case_id, None)  # giải trình mới: kết quả đã lưu không còn đúng
        _assess_gen += 1
        gen = _assess_gen
        state = {"status": "RUNNING", "assessment": None, "gen": gen}
        _assessments[case_id] = state
    threading.Thread(target=_assessment_job, args=(case_id, gen, ticket_id), daemon=True).start()
    return state


def _record_ticket_review(case_id: str, reviewer_ref: str, decision: str, comment: str) -> None:
    """Mirror the reviewer's call into ticket_reviews (RESOLVED) or send the ticket back to the driver."""
    try:
        ticket = ticket_service.get_ticket_by_case(case_id)
        if ticket is None or ticket["status"] == "RESOLVED":
            return
        if decision in _REVIEW_FLAG:
            ticket_service.record_review_decision(ticket["ticket_id"], reviewer_ref, _REVIEW_FLAG[decision], [comment])
        elif ticket["status"] == "HUMAN_REVIEW":
            ticket_service.update_ticket_status(ticket["ticket_id"], "PENDING")
    except Exception as exc:
        logger.warning("Could not record ticket review for %s: %s", case_id, exc)


class AppealSubmitRequest(BaseModel):
    explanation: str = Field(..., min_length=10, max_length=10000)
    evidence_ids: list[str] = Field(default_factory=list)
    reason_type: str = Field(default="tunnel")


@app.post("/api/cases/{case_id}/appeal")
async def submit_case_appeal(
    case_id: str = PathParam(..., min_length=1),
    payload: AppealSubmitRequest = ...,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Driver submits an appeal with explanation; triggers immediate AI adjudication."""
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    _check_case_access(user, target_id)

    if len(payload.evidence_ids) > 5:
        raise HTTPException(status_code=422, detail="Tối đa 5 tệp bằng chứng")
    for evidence_id in payload.evidence_ids:
        try:  # rejects unknown ids and evidence that belongs to another case
            assembler.evidence_loader.validate_case_ownership(evidence_id, target_id, data_dir=assembler.data_dir)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Bằng chứng {evidence_id} không hợp lệ cho hồ sơ này")

    # Append a NEW explanation version to explanations.jsonl first, so OCR + judge assess what the driver just sent.
    # shortcut: no file lock, fine for a single-process demo server; use the DB when this goes multi-worker.
    case_status = _case_or_404(target_id).status
    if case_status == "REVIEW_COMPLETED":
        raise HTTPException(status_code=409, detail="Hồ sơ đã hoàn thành, không thể nộp thêm giải trình")
    mine =[e for e in read_jsonl(assembler.data_dir / "explanations.jsonl") if e["case_id"] == target_id]
    last = max(mine, key=lambda e: e["version"], default=None)
    if case_status == "SUBMITTED" and last and last["text"] == payload.explanation and sorted(last.get("evidence_ids", [])) == sorted(payload.evidence_ids):
        # Bấm nộp lại / client retry sau timeout: trả kết quả lần nộp trước, không tạo version mới.
        return {
            "success": True, "case_id": case_id, "explanation_id": last["explanation_id"], "status": "SUBMITTED",
            "duplicate": True, "message": "Giải trình này đã được tiếp nhận trước đó.",
        }
    version = max((e["version"] for e in mine), default=0) + 1
    explanation_id = f"EXP_{uuid.uuid4().hex[:10]}"
    with open(assembler.data_dir / "explanations.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "case_id": target_id,
            "explanation_id": explanation_id,
            "version": version,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
            "text": payload.explanation,
            "evidence_ids": payload.evidence_ids,
        }, ensure_ascii=False) + "\n")

    # Mirror into SQLite
    try:
        with session_scope() as session:
            case_orm = session.query(CaseORM).filter_by(case_id=target_id).first()
            if case_orm:
                workflow.transition(session, case_orm, "SUBMITTED", user.user_ref, note="APPEAL", detail={"version": version})
                case_orm.explanation_version = version
                exp = ExplanationORM(
                    explanation_id=explanation_id,
                    case_id=target_id,
                    version=version,
                    text=payload.explanation,
                    submitted_at=datetime.now(timezone.utc),
                    evidence_ids_json=json.dumps(payload.evidence_ids),
                )
                session.add(exp)
    except Exception as exc:
        logger.warning("Could not persist explanation to DB: %s", exc)

    ticket_id = _create_appeal_ticket(target_id, user.user_ref, version, payload)
    _ensure_assessment(target_id, ticket_id, force=True)  # OCR + VLM + judge chạy nền, không chặn phản hồi

    return {
        "success": True,
        "case_id": case_id,
        "explanation_id": explanation_id,
        "status": "SUBMITTED",
        "message": "Hồ sơ giải trình đã được tiếp nhận. AI Manucian sẽ đối soát ở chế độ nền để chuyên viên thẩm định.",
    }


@app.get("/api/violation-catalog")
async def violation_catalog(user: UserORM = Depends(current_user)) -> dict[str, Any]:
    """20 loại vi phạm và các lý do giải trình tương ứng (sinh từ 20_case_vi_pham_ly_do_bang_can_quet.md)."""
    return load_violation_catalog()


class TestCaseSpec(BaseModel):
    flag_reason: str = Field(min_length=1, max_length=500)
    flag_source: str = Field(default="dispatch_desk", min_length=1, max_length=64)
    violation_type: str | None = Field(default=None, max_length=64)  # mã trong violation_catalog.json


def _read_report(path: Path) -> dict[str, Any] | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@app.get("/api/benchmarks")
async def get_benchmarks(user: UserORM = Depends(current_user)) -> dict[str, Any]:
    """Kết quả benchmark mới nhất chạy offline: agent judge (evaluate_full_workflow) và chatbot RAG (evaluate_ragas)."""
    _require_reviewer(user)
    return {
        "judge": _read_report(ROOT / "evaluation_report.json"),
        "chatbot": _read_report(ROOT / "data" / "ragas_report.json"),
    }


class TestCasesRequest(BaseModel):
    driver_ref: str = Field(min_length=1)
    cases: list[TestCaseSpec] = Field(min_length=1, max_length=20)
    template_case_id: str = "DEMO_C001"


@app.post("/api/test-cases", status_code=201)
async def create_test_cases(payload: TestCasesRequest, user: UserORM = Depends(current_user)) -> dict[str, Any]:
    """Reviewer creates test violations for a driver; every new case copies the template's trip, GPS and events (same coordinates)."""
    _require_reviewer(user)
    import csv

    with session_scope() as session:
        driver = session.query(UserORM).filter_by(user_ref=payload.driver_ref, role="DRIVER").first()
    if driver is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tài xế {payload.driver_ref}")

    dd = assembler.data_dir
    all_cases = read_jsonl(dd / "cases.jsonl")
    # Another DATA_DIR (e.g. data/test) may not contain the default template: use its first non-generated case.
    tpl_case = next((c for c in all_cases if c["case_id"] == payload.template_case_id), None) or next(
        (c for c in all_cases if not c["case_id"].startswith("TEST_")), None)
    if tpl_case is None:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy case mẫu {payload.template_case_id}")
    tpl_trip = next(t for t in read_jsonl(dd / "trips.jsonl") if t["trip_id"] == tpl_case["trip_id"])
    tpl_events = [e for e in read_jsonl(dd / "events.jsonl") if e.get("trip_id") == tpl_case["trip_id"]]
    with (dd / "gps.csv").open(encoding="utf-8", newline="") as stream:
        gps_fields = csv.DictReader(stream).fieldnames
        stream.seek(0)
        tpl_gps = [r for r in csv.DictReader(stream) if r["trip_id"] == tpl_case["trip_id"]]

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%y%m%d%H%M%S")
    # The loader needs an explanation row per case: seed from the template's latest one (no evidence, other-case evidence is rejected).
    tpl_exp = max((e for e in read_jsonl(dd / "explanations.jsonl") if e["case_id"] == tpl_case["case_id"]),
                  key=lambda e: e["version"], default=None)
    if tpl_exp is None:
        raise HTTPException(status_code=404, detail=f"Case mẫu {tpl_case['case_id']} chưa có giải trình để sao chép")
    cases, trips, events, gps, exps = [], [], [], [], []
    for i, spec in enumerate(payload.cases, 1):
        suffix = f"{stamp}{i:02d}"
        case_id, trip_id = f"TEST_C{suffix}", f"TEST_T{suffix}"
        # Quỹ đạo của chuyến mẫu chỉ hợp với loại vi phạm về lộ trình; loại khác (vd xe đứng yên) không được thừa hưởng nó,
        # nếu không GPS di chuyển sẽ lẫn với dữ liệu kịch bản. Thiếu GPS không phải bằng chứng vi phạm.
        keep_gps = spec.violation_type is None or spec.violation_type in ROUTE_VIOLATIONS
        cases.append({**tpl_case, "case_id": case_id, "trip_id": trip_id, "driver_ref": payload.driver_ref,
                      "flag_reason": spec.flag_reason.strip(), "flag_source": spec.flag_source,
                      "flagged_at": now.isoformat(), "status": "PENDING_REVIEW",
                      **({"violation_type": spec.violation_type} if spec.violation_type else {}),
                      **({} if keep_gps else {"gps_availability": "MISSING"})})
        exps.append({**tpl_exp, "case_id": case_id, "explanation_id": f"TEST_EXP{suffix}",
                     "version": cases[-1]["explanation_version"], "evidence_ids": []})
        trips.append({**tpl_trip, "trip_id": trip_id, "driver_ref": payload.driver_ref, "source_ref": f"test_trip:{trip_id}"})
        events += [{**e, "event_id": f"TEST_EV{suffix}_{n}", "case_id": case_id, "trip_id": trip_id,
                    "source_ref": f"test_event:{suffix}_{n}"} for n, e in enumerate(tpl_events, 1)]
        if keep_gps:
            gps += [{**r, "point_id": f"TG{suffix}_{n}", "trip_id": trip_id, "source_ref": f"test_gps:{suffix}_{n}"}
                    for n, r in enumerate(tpl_gps, 1)]

    # shortcut: appends to the fixture files without a lock, fine for a single-process demo server.
    for name, rows in (("cases.jsonl", cases), ("trips.jsonl", trips), ("events.jsonl", events), ("explanations.jsonl", exps)):
        with open(dd / name, "a", encoding="utf-8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    with (dd / "gps.csv").open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=gps_fields).writerows(gps)

    _seed_cases()
    try:
        import_synthetic_data(str(dd))
        from scripts.load_test_data import load_data  # assembler đọc DB (use_db=True): cần cả trips/events/GPS

        load_data(str(dd))
    except Exception as exc:
        logger.warning("Could not import test cases into DB: %s", exc)
    return {"created": [c["case_id"] for c in cases], "driver_ref": payload.driver_ref}


# Statuses where the driver still has to act (matches the "Cần giải trình" filter in the driver app).
ACTION_STATUSES = {"AWAITING_EXPLANATION", "PENDING_REVIEW", "NEEDS_MORE_INFORMATION"}


def _gold_label_map(data_dir: Path) -> dict[str, Any]:
    try:
        return {g["case_id"]: g for g in read_jsonl(data_dir / "gold_labels.jsonl")}
    except (OSError, KeyError):
        return {}


@app.get("/api/history")
async def get_appeal_history(
    driver_ref: str | None = None,
    limit: int = 50,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Cases finished by a reviewer (REVIEW_COMPLETED) with the reviewer's own verdict."""
    driver_ref = _scope_driver(user, driver_ref)
    # Lịch sử đọc thẳng từ reviewer_decisions (dòng mới nhất mỗi hồ sơ) nối với bảng cases.
    decisions = _latest_decisions()
    with session_scope() as session:
        q = session.query(CaseORM).filter(CaseORM.case_id.in_(list(decisions)))
        if driver_ref:
            q = q.filter(CaseORM.driver_ref == driver_ref)
        rows = {c.case_id: c for c in q.all()}
    final = sorted(
        (
            (cid, d) for cid, d in decisions.items()
            if cid in rows and d["decision"] in ("APPROVE", "CONFIRM_VIOLATION")
        ),
        key=lambda x: x[1]["decided_at"] or "",
        reverse=True,
    )[:limit]
    history_items: list[dict[str, Any]] = []
    for cid, real in final:
        c = rows[cid]
        ok = real["decision"] == "APPROVE"
        history_items.append({
            "case_id": cid,
            "trip_id": c.trip_id,
            "driver_ref": c.driver_ref,
            "occurred_at": c.occurred_at.isoformat(),
            "flagged_at": c.flagged_at.isoformat(),
            "flag_reason": c.flag_reason,
            "verdict": "SUPPORTED" if ok else "CONTRADICTED",
            "verdict_label": "Không vi phạm" if ok else "Có vi phạm",
            "decision": real.get("comment") or "Chuyên viên không để lại ý kiến.",
        })

    approved_count = sum(1 for item in history_items if item["verdict"] == "SUPPORTED")
    return {
        "history": history_items,
        "total": len(history_items),
        "approved_count": approved_count,
        "approved_rate": f"{round(approved_count / len(history_items) * 100)}%" if history_items else None,
    }


@app.get("/api/overview")
@app.get("/api/driver")
async def get_driver_overview(
    driver_ref: str | None = None,
    user: UserORM = Depends(current_user),
) -> dict[str, Any]:
    """Driver KPIs, per-day activity and the top case needing an explanation, all from synthetic_100."""
    driver_ref = _scope_driver(user, driver_ref) or user.user_ref
    data_dir = _resolve_data_dir()
    try:
        cases = [c for c in read_jsonl(data_dir / "cases.jsonl") if c.get("driver_ref") == driver_ref]
        trips = [t for t in read_jsonl(data_dir / "trips.jsonl") if t.get("driver_ref") == driver_ref]
    except Exception as exc:
        logger.error("Could not read cases/trips: %s", exc)
        raise HTTPException(status_code=500, detail="Không đọc được dữ liệu hồ sơ")
    cases = _with_db_status(cases)

    daily: dict[str, dict[str, Any]] = {}

    def _day(iso: str) -> dict[str, Any]:
        return daily.setdefault(iso[:10], {"date": iso[:10], "trips": 0, "hours": 0.0, "cases": 0})

    total_hours = 0.0
    for t in trips:
        hours = 0.0
        if t.get("started_at") and t.get("ended_at"):
            hours = (datetime.fromisoformat(t["ended_at"]) - datetime.fromisoformat(t["started_at"])).total_seconds() / 3600
        total_hours += hours
        day = _day(t["started_at"])
        day["trips"] += 1
        day["hours"] += hours
    for c in cases:
        _day(c["occurred_at"])["cases"] += 1

    # Cùng tiêu chí với /api/history: chỉ tính hồ sơ có kết luận thật của chuyên viên.
    decisions = _latest_decisions()
    final = lambda c: (decisions.get(c["case_id"]) or {}).get("decision")  # noqa: E731
    completed = [c for c in cases if c.get("status") == "REVIEW_COMPLETED" and final(c) in ("APPROVE", "CONFIRM_VIOLATION")]
    action_cases = [c for c in cases if c.get("status") in ACTION_STATUSES]
    approved_count = sum(1 for c in completed if final(c) == "APPROVE")
    top = action_cases[0] if action_cases else None

    return {
        "driver": {"user_ref": driver_ref, "display_name": user.display_name if user.user_ref == driver_ref else driver_ref},
        "kpi": {
            "total_trips": len(trips),
            "total_hours": round(total_hours, 1),
            "total_cases": len(cases),
            "action_count": len(action_cases),
            "completed_count": len(completed),
            "approved_count": approved_count,
            "approved_rate": f"{round(approved_count / len(completed) * 100)}%" if completed else None,
        },
        "daily": [{**d, "hours": round(d["hours"], 1)} for _, d in sorted(daily.items())],
        "top_pending_case": {
            "case_id": top["case_id"],
            "trip_id": top.get("trip_id", ""),
            "flag_reason": top.get("flag_reason", ""),
            "flagged_at": top.get("flagged_at", ""),
            "status": top.get("status", ""),
        } if top else None,
    }


# ── OpenAPI Contract Compatibility Endpoints (/cases/{id}) ──────────────────

async def current_role(session: str | None = Header(default=None, alias="Cookie")) -> str:
    if session and session.startswith("session="):
        session = session[len("session="):]
    return "REVIEWER" if session else "DEV"


@app.get("/cases/{case_id}", response_model=dict[str, Any])
async def get_case(case_id: str = PathParam(..., min_length=1), role: str = Depends(current_role)) -> dict[str, Any]:
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    case = assembler.load_case(target_id)
    return {
        "case": {k: v for k, v in case.items() if k not in ["trip", "events", "explanation", "evidence", "policies", "gps_points"]},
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
    data = await file.read()
    evidence_id = f"EV_{uuid.uuid4().hex[:12]}"
    storage_ref = f"{evidence_id}{Path(file.filename or '').suffix}"
    sha256 = hashlib.sha256(data).hexdigest()
    return {
        "evidence_id": evidence_id,
        "storage_ref": storage_ref,
        "sha256": sha256,
        "size_bytes": len(data),
        "mime_type": file.content_type or "application/octet-stream",
        "uploaded_by": role,
    }


@app.post("/cases/{case_id}/analyses", status_code=202)
async def start_analysis(
    case_id: str = PathParam(..., min_length=1),
    expected_case_version: int = Form(default=1, ge=1),
    role: str = Depends(current_role),
) -> dict[str, Any]:
    target_id = "DEMO_C001" if case_id == "VIO-2026-001" else case_id
    analysis_id = f"DEMO_A_{target_id}_v{expected_case_version}"
    assessment = await asyncio.to_thread(_run_ai_assessment, target_id)
    _save_analysis(assessment)
    _jobs[analysis_id] = {
        "status": "SUCCEEDED",
        "result": assessment,
        "error": None,
    }
    return {
        "analysis_id": analysis_id,
        "case_id": case_id,
        "status": "SUCCEEDED",
        "assessment": assessment,
    }


@app.get("/analyses/{analysis_id}")
async def get_analysis(analysis_id: str = PathParam(..., min_length=1)) -> dict[str, Any]:
    job = _jobs.get(analysis_id)
    if job:
        return {
            "analysis_id": analysis_id,
            "status": job["status"],
            "result": job["result"],
            "error": job["error"],
        }
    with session_scope() as session:  # jobs are lost on restart; the DB still knows the run
        row = session.query(AnalysisORM).filter_by(analysis_id=analysis_id).first()
        status = row.status if row else "SUCCEEDED"
    return {
        "analysis_id": analysis_id,
        "status": status,
        "result": None,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.api:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=False,
    )
