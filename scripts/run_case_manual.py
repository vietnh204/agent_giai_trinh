"""Manual case runner — full backend pipeline per docs/workflow.md.

Runs the complete ticket route end-to-end:
  1. Loaders (CaseAssembler): case → trip → GPS → events → explanation → evidence → policies
  2. OCR adapter (MockOCRAdapter): process each evidence image → OK/UNREADABLE/ERROR
  3. RAG retriever (PolicyRetriever): scope-filter + embed/rerank policy clauses
  4. Assessment (assess_case): facts, claims, conflicts, missing info → label
  5. Ticket workflow: PENDING → AI suggestion → human review → RESOLVED/PENDING

Usage:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/run_case_manual.py <case_id> [data_dir_name]

Example:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/run_case_manual.py DEMO_C001 synthetic_100
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.loaders import CaseAssembler  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402
from backend.ocr import MockOCRAdapter, build_adapter, OCRResult  # noqa: E402
from backend.rag import PolicyRetriever  # noqa: E402
from backend.baseline import assess_case  # noqa: E402


def _fmt(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _vi_tz_now():
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")


def run_case(case_id: str, data_dir_name: str = "synthetic", ocr_kind: str = "mock"):
    data_dir = ROOT / "data" / data_dir_name

    print("=" * 72)
    print(f"FULL BACKEND PIPELINE — case {case_id}  (data: {data_dir_name})")
    print("=" * 72)

    # ── STEP 0: Settings ──
    print("\n[STEP 0] Backend settings")
    settings = get_settings()
    print(f"  OCR adapter kind : {ocr_kind}")
    print(f"  RAG top_k        : {settings.rag_top_k}")
    print(f"  NIM API key set  : {bool(settings.nvidia_api_key)}")

    # ── STEP 1: Loaders (CaseAssembler) ──
    print("\n" + "=" * 72)
    print("[STEP 1] Loaders — CaseAssembler (case → trip → GPS → events → explanation → evidence → policies)")
    print("=" * 72)

    assembler = CaseAssembler(data_dir=data_dir)
    case = assembler.load_case(case_id)

    print(f"  OK: case loaded")
    print(f"    case_id      : {case['case_id']}")
    print(f"    trip_id      : {case['trip']['trip_id']}")
    print(f"    driver_ref   : {case['driver_ref']}")
    print(f"    occurred_at  : {case['occurred_at']}")
    print(f"    flag_reason  : {case['flag_reason']}")
    print(f"    gps_avail    : {case['gps_availability']}")
    print(f"    status       : {case['status']}")
    print(f"    depots_loaded: {len(case.get('depots', {}))} depot records")
    print(f"    events       : {len(case['events'])}")
    print(f"    explanation  : {case['explanation']['text'][:120]}...")
    print(f"    evidence_ids : {case['explanation']['evidence_ids']}")
    print(f"    policies     : {len(case.get('policies', []))} applicable clauses")

    print(f"\n  Trip:")
    print(_fmt(case["trip"]))

    print(f"\n  Events:")
    for e in case["events"]:
        print(f"   {e['event_id']} | {e['type']} | {e['verification']} | {e['source_ref']}")

    print(f"\n  Evidence (from manifest):")
    for ev in case["evidence"]:
        print(f"   {ev['evidence_id']} | {ev['storage_ref']} | {ev['mime_type']} | {ev['size_bytes']} bytes | exists={ev['exists']}")

    # ── STEP 2: OCR Adapter ──
    print("\n" + "=" * 72)
    print("[STEP 2] OCR Adapter — process each evidence image")
    print("=" * 72)

    adapter = build_adapter(ocr_kind, settings=settings, data_dir=data_dir)
    ocr_results = []
    for ev in case["evidence"]:
        file_path = Path(ev["file_path"])
        result: OCRResult = adapter.extract(ev["evidence_id"], file_path)
        ocr_results.append(result)
        print(f"\n  Evidence {result.evidence_id} ({ev['storage_ref']}):")
        print(f"    status        : {result.status}")
        print(f"    quality_flags : {result.quality_flags}")
        print(f"    source_ref    : {result.source_ref}")
        if result.fields:
            print(f"    fields        :")
            for f in result.fields:
                print(f"      - {f.field} = {f.value} (bbox={f.bbox}, page={f.page}, ref={f.source_ref})")
        if result.error_message:
            print(f"    error         : {result.error_message}")

    # ── STEP 3: RAG Retriever ──
    print("\n" + "=" * 72)
    print("[STEP 3] RAG Retriever — PolicyRetriever (scope filter + embed/rerank)")
    print("=" * 72)

    retriever = PolicyRetriever(settings=settings, data_dir=data_dir)
    query = case["explanation"]["text"]
    clauses = retriever.retrieve(case, query=query)
    print(f"  OK: retrieved {len(clauses)} applicable policy clauses")
    for c in clauses:
        print(f"   {c.source_ref} | score={c.score} | {c.text[:100]}...")

    # ── STEP 4: Assessment ──
    print("\n" + "=" * 72)
    print("[STEP 4] Assessment — assess_case (facts, claims, conflicts, missing info → label)")
    print("=" * 72)

    result = assess_case(ROOT, case_id, data_dir_name=data_dir_name)
    print(f"  OK: assessment complete")
    print(f"    assessment         : {result['assessment']}")
    print(f"    recommended_action : {result['recommended_action']}")
    print(f"    human_approval_required : {result['human_approval_required']}")
    print(f"    mode               : {result['mode']}")

    print(f"\n  Facts (dữ liệu khách quan, có source_ref):")
    for f in result["facts"]:
        print(f"   - {f['text']}  (refs: {f['source_refs']})")

    print(f"\n  Unverified claims (lời khai tài xế, chưa độc lập):")
    for uc in result["unverified_claims"]:
        print(f"   - {uc['text'][:130]}...  (refs: {uc['source_refs']})")

    print(f"\n  Conflicts (mâu thuẫn):")
    for c in result["conflicts"]:
        print(f"   - {c['text']}  (refs: {c['evidence_refs']})")

    print(f"\n  Missing information (thiếu căn cứ):")
    for m in result["missing_information"]:
        print(f"   - {m}")

    print(f"\n  Policy refs:")
    for pr in result["policy_refs"]:
        print(f"   - {pr['source_ref']}")

    # ── STEP 5: Ticket workflow ──
    print("\n" + "=" * 72)
    print("[STEP 5] Ticket workflow — PENDING → AI suggestion → human review → RESOLVED/PENDING")
    print("=" * 72)

    # Step 5a: Create ticket (PENDING)
    ticket = {
        "ticket_id": f"TICKET_{case_id}",
        "case_id": case["case_id"],
        "driver_ref": case["driver_ref"],
        "status": "PENDING",
        "created_at": _vi_tz_now(),
        "resolved_at": None,
        "decision": None,
        "reviewer_ref": None,
        "appeal_text": case["explanation"]["text"],
        "evidence_ids": list(case["explanation"]["evidence_ids"]),
        "ocr_results": [r.to_dict() for r in ocr_results],
        "retrieved_clauses": [c.source_ref for c in clauses],
    }
    print(f"\n  [5a] Ticket tạo thành công")
    print(f"       ticket_id  : {ticket['ticket_id']}")
    print(f"       status     : {ticket['status']}")

    # Step 5b: AI agent suggestion (not final decision)
    agent_suggestion = {
        "suggestion_id": f"SUGG_{ticket['ticket_id']}",
        "ticket_id": ticket["ticket_id"],
        "suggested_flag": result["assessment"],
        "recommended_action": result["recommended_action"],
        "facts": result["facts"],
        "conflicts": result["conflicts"],
        "missing_information": result["missing_information"],
        "policy_refs": result["policy_refs"],
        "human_approval_required": True,
        "created_at": _vi_tz_now(),
    }
    print(f"\n  [5b] AI agent gợi ý (KHÔNG tự quyết định)")
    print(f"       suggested_flag : {agent_suggestion['suggested_flag']}")
    print(f"       Ghi chú: AI chỉ gợi ý — chuyên viên có quyền quyết định cuối cùng.")

    # Step 5c: Human specialist review
    print(f"\n  [5c] Chuyên viên Review xem hồ sơ + gợi ý agent → quyết định cuối")
    human_decision = result["assessment"]
    human_reasons = []
    if result["assessment"] == "CONTRADICTED":
        human_reasons.append("Sự kiện hệ thống đã xác minh mâu thuẫn với lời khai tài xế.")
    elif result["assessment"] == "SUPPORTED":
        human_reasons.append("Sự kiện hệ thống đã xác minh phù hợp với lời khai tài xế.")
    else:
        human_reasons.append("Thiếu bằng chứng độc lập để quyết định chi tiết cốt lõi của lời khai.")
    print(f"       decision   : {human_decision}")
    print(f"       reasons    : {'; '.join(human_reasons)}")

    # Step 5d: Ticket RESOLVED or PENDING
    print(f"\n  [5d] Cập nhật trạng thái ticket")
    ticket["status"] = "RESOLVED"
    ticket["resolved_at"] = _vi_tz_now()
    ticket["decision"] = human_decision
    ticket["reviewer_ref"] = "DEMO_REVIEWER_01"
    ticket["human_reasons"] = human_reasons

    if result["recommended_action"] == "REQUEST_MORE_INFORMATION":
        ticket["status"] = "PENDING"
        ticket["decision"] = "NEEDS_MORE_INFORMATION"
        print(f"       → Trạng thái: PENDING (yêu cầu tài xế bổ sung thông tin)")
    else:
        print(f"       → Trạng thái: RESOLVED (chuyên viên đã duyệt quyết định)")
    print(f"       resolved_at : {ticket['resolved_at']}")
    print(f"       reviewer_ref: {ticket['reviewer_ref']}")

    # Step 5e: Return to driver
    print(f"\n  [5e] Trả kết quả về tài xế")
    print(f"       ticket_id   : {ticket['ticket_id']}")
    print(f"       status      : {ticket['status']}")
    print(f"       decision    : {ticket['decision']}")
    print(f"       lý do       : {'; '.join(human_reasons)}")
    if ticket["status"] == "PENDING":
        print(f"       → Tài xế có thể cập nhật form kháng nghị và nộp lại.")
    else:
        print(f"       → Ticket hoàn tất. Không được duyệt lại sau khi RESOLVED.")

    # ── Final summary ──
    print("\n" + "=" * 72)
    print("TÓM TẮT HỒ SƠ THAM KHẢO (assessment JSON, tuân thủ assessment.schema.json)")
    print("=" * 72)
    print(_fmt(result))

    print("\n" + "=" * 72)
    print("TÓM TẮT TICKET (luồng mới, cần schema ticket theo workflow.md mục 5)")
    print("=" * 72)
    print(_fmt(ticket))

    print("\n" + "=" * 72)
    print("TÓM TẮT KẾT QUẢ OCR (từng ảnh bằng chứng)")
    print("=" * 72)
    for r in ocr_results:
        print(f"  {r.evidence_id}: status={r.status}, flags={r.quality_flags}, fields={len(r.fields)}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/run_case_manual.py <case_id> [data_dir_name] [ocr_kind]")
        print("  ocr_kind: mock | parse | vlm  (default: mock)")
        print()
        print("Example:")
        print("  python scripts/run_case_manual.py DEMO_C001 synthetic_100 mock")
        sys.exit(1)
    case_id = sys.argv[1]
    data_dir_name = sys.argv[2] if len(sys.argv) > 2 else "synthetic"
    ocr_kind = sys.argv[3] if len(sys.argv) > 3 else "mock"
    run_case(case_id, data_dir_name, ocr_kind=ocr_kind)


if __name__ == "__main__":
    main()
