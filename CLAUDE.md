# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

"Trợ lý AI kiểm chứng & thẩm định giải trình tài xế" — a driver gets a flagged case, asks a RAG chatbot why, submits an appeal (text + 1–3 images), an AI judge produces an **advisory** assessment, and a human reviewer decides. Pilot use case `DEMO_TRIP_ROUTE_REVIEW`. All data under `data/` is synthetic (`DEMO_*`). Most docs, prompts, UI strings and error messages are in Vietnamese — keep it that way.

`README.md` / `START_HERE.md` describe the original stdlib-only starter kit and are partly stale; the real stack is FastAPI + SQLAlchemy + LLM providers (below). `docs/workflow.md` is the target spec; `plan.md` has the KPIs and invariants.

## Commands

Python 3.11, venv in `.venv` (Windows: `.venv/Scripts/python`). Run everything from the repo root — modules import as `backend.*`, `schemas.*`, `scripts.*`.

```bash
pip install -r requirements.txt          # or: uv pip install -r requirements.txt
cp .env.example .env                     # fill keys; tests/mock paths work without them

python -m backend.api                    # backend on 127.0.0.1:8001 (uvicorn backend.api:app)
cd web/driver-app && npm install && npm run dev   # Next.js frontend on :3000
cd web/driver-app && npm run lint && npm run build

python -m pytest tests -v                                    # all tests (pytest also runs the unittest-style files)
python -m pytest tests/test_chatbot_rag.py::test_name -v     # single test
python -m pytest tests/test_full_module.py -v                # golden cases through the full pipeline

python scripts/evaluate_full_workflow.py synthetic_100 fallback   # accuracy/F1/citation metrics vs gold_labels
python scripts/chat_cli.py [--case DEMO_C001] [--query "..."]     # chatbot from the terminal
python scripts/verify_package.py                                   # data/package integrity
```

## Architecture

**Entrypoint:** `backend/api.py` is the live FastAPI app (`backend/main.py` just re-exports it). It wires everything at import time: `ChatbotRAGPipeline`, `CaseAssembler`, OCR adapter (`"mock"`), `PolicyRetriever`, `JudgeAdapter`, repos; on startup it creates DB tables and seeds cases/users from `settings.data_dir`. `backend/server.py` is an older standalone server for the `docs/openapi.json` contract — `api.py` also exposes those legacy routes, so change `api.py` unless told otherwise.

**Config:** `backend/config.py` `Settings` (pydantic-settings, reads `.env`), accessed via cached `get_settings()`. Defaults: `data_dir=./data/synthetic_100`, `DATABASE_URL=sqlite:///./data/app.db` (git-ignored, recreated on startup).

**Case assessment flow** (`_run_ai_assessment` in `api.py`): `backend/loaders/` read JSONL/CSV from the data dir → `CaseAssembler` joins case + trip + GPS + events + explanations + evidence → `backend/ocr` (factory `build_adapter`: `mock | parse | vlm | fallback`) → `backend/rag/PolicyRetriever` (policy clauses filtered by APPROVED status, tenant/market/use_case and effective dates) → `backend/judge/JudgeAdapter.evaluate()` → `judge/converter.suggestion_to_assessment` → `schemas.assessment.AssessmentSchema`. The judge first applies **deterministic rules** (`_deterministic_outcome`: SYSTEM_VERIFIED events matching/contradicting the flag reason, dropoff deviation ≥0.85 km) and only defers ambiguous cases to the VLM; with no API key it returns a conservative `INSUFFICIENT_EVIDENCE`. `backend/baseline.py` is the original rule-based baseline still used as a fallback.

**Chatbot** (`backend/chatbot_rag/pipeline.py`, streamed via SSE at `POST /api/chat/stream`): guardrail/greeting check → `QueryDecomposer` (multi-turn coreference rewrite, splits compound questions) → `ChatbotRetriever` hybrid search over `backend/db/vector_store.PolicyVectorRepository` (in-memory) → `deduplicator` → `ChatbotReranker` with confidence threshold (`RAG_NO_ANSWER_THRESHOLD`) → `ChatbotGenerator` with clause citations → session persisted via `ChatRepository`. `suggester.CaseFAQEngine` feeds `/api/chat/suggestions`.

**LLM calls:** all go through `backend/chatbot_rag/llm_common.py` (`call_chat_with_fallback` / `stream_chat_with_fallback`): provider priority from `LLM_PROVIDER` (DeepSeek ↔ NVIDIA NIM), immediate fallback on 429/5xx/4xx auth errors, optional Langfuse tracing. Tests mock HTTP with `respx` (`tests/test_llm_fallback.py`) — don't make real network calls in tests.

**Auth:** `backend/auth.py` cookie sessions; users seeded from synthetic data only if `DEMO_USER_PASSWORD` is set. Roles DRIVER / REVIEWER; drivers are scoped to their own `driver_ref` (`_scope_driver`, `_check_case_access`). Chat and login have in-memory rate limiters (`ChatRateLimiter` in `api.py`).

**Schemas:** `schemas/*.py` (pydantic) mirror `schemas/*.schema.json`; keep both in sync when changing a contract.

**Frontend:** `web/driver-app` is Next.js 14 App Router + Tailwind; a single `app/page.tsx` switches tabs between `components/*View.tsx`. `next.config.mjs` rewrites `/api`, `/cases`, `/analyses`, `/chatbot` to the backend on `127.0.0.1:8001`; `app/api/` has a Node route that proxies the SSE chat stream (rewrites buffer streams). `web/index.html` is the old static fixture viewer.

## Domain invariants (from plan.md / workflow.md — do not break)

- AI only drafts: `human_approval_required` is always `true`; never auto-penalize, lock accounts or decide fraud.
- Outcome labels `SUPPORTED` / `CONTRADICTED` / `INSUFFICIENT_EVIDENCE` judge the **explanation**, not the violation.
- Every fact/conflict/claim needs `source_refs`; missing evidence → abstain with `INSUFFICIENT_EVIDENCE`.
- Missing/sparse GPS, no photo, or `UNREADABLE` OCR is never evidence of fraud. `DRIVER_ASSERTED` events are claims, not independent evidence; only `SYSTEM_VERIFIED` counts.
- Explanations are versioned (append, never overwrite); evidence from another case is rejected.
- Never log API keys, Authorization headers, connection strings or tokenized URLs.
