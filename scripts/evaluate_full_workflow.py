"""Full-workflow evaluation script: DB LOADER → OCR → RAG → Assessment → Metrics.

Runs the complete backend pipeline on every case in data/test/ and compares
predictions against gold_labels.jsonl. Computes accuracy, per-class precision/
recall/F1, macro-F1, weighted-F1, MCC, confusion matrix, citation coverage,
and explainability quality metrics.

All data is read from the SQLAlchemy database (populated by scripts/load_test_data.py)
instead of JSON fixture files.

Usage:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py [data_dir] [ocr_kind] [engine]

Examples:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py data/test mock baseline
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py data/test mock judge
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py data/test mock real
"""
from __future__ import annotations

import json
import math
import os
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.loaders import CaseAssembler  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402
from backend.ocr import build_adapter, OCRResult, NIMParseAdapter, FallbackOCRAdapter  # noqa: E402
from backend.rag import PolicyRetriever  # noqa: E402
from backend.baseline import assess_case  # noqa: E402
from backend.judge.adapter import build_judge_adapter  # noqa: E402
from backend.judge.mock_adapter import build_mock_judge_adapter  # noqa: E402
from backend.judge.converter import suggestion_to_assessment  # noqa: E402
from schemas.judge import JudgeRequest  # noqa: E402

LABELS = ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"]


def fmt_num(x: float, nd: int = 4) -> str:
    return f"{x:.{nd}f}"


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def compute_metrics(
    y_true: list[str],
    y_pred: list[str],
    labels: list[str],
) -> dict[str, Any]:
    """Compute classification metrics for multi-class evaluation."""
    n = len(y_true)
    cm = {t: {p: 0 for p in labels} for t in labels}
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1

    per_class = {}
    for label in labels:
        tp = cm[label][label]
        fp = sum(cm[other][label] for other in labels if other != label)
        fn = sum(cm[label][other] for other in labels if other != label)
        tn = n - tp - fp - fn
        precision = safe_div(tp, tp + fp)
        recall = safe_div(tp, tp + fn)
        f1 = safe_div(2 * precision * recall, precision + recall)
        support = tp + fn
        per_class[label] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": support,
        }

    correct = sum(cm[l][l] for l in labels)
    accuracy = safe_div(correct, n)

    macro_f1 = safe_div(sum(pc["f1"] for pc in per_class.values()), len(labels))

    total_support = sum(pc["support"] for pc in per_class.values())
    weighted_f1 = safe_div(
        sum(pc["f1"] * pc["support"] for pc in per_class.values()), total_support
    )

    macro_precision = safe_div(
        sum(pc["precision"] for pc in per_class.values()), len(labels)
    )
    macro_recall = safe_div(
        sum(pc["recall"] for pc in per_class.values()), len(labels)
    )

    mcc_per_class = {}
    for label in labels:
        tp = cm[label][label]
        fp = sum(cm[other][label] for other in labels if other != label)
        fn = sum(cm[label][other] for other in labels if other != label)
        tn = n - tp - fp - fn
        denom = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
        mcc_per_class[label] = safe_div(tp * tn - fp * fn, denom)
    macro_mcc = safe_div(sum(mcc_per_class.values()), len(labels))

    return {
        "n": n,
        "accuracy": round(accuracy, 4),
        "macro_precision": round(macro_precision, 4),
        "macro_recall": round(macro_recall, 4),
        "macro_f1": round(macro_f1, 4),
        "weighted_f1": round(weighted_f1, 4),
        "macro_mcc": round(macro_mcc, 4),
        "confusion_matrix": cm,
        "per_class": per_class,
    }


def _build_judge_request(case: dict, ocr_results: list[dict], retrieved_clauses: list[dict]) -> JudgeRequest:
    """Build a ``JudgeRequest`` from an assembled case + OCR + RAG results."""
    trip = case.get("trip", {})
    explanation = case.get("explanation", {})
    return JudgeRequest(
        case_id=case["case_id"],
        case_version=case.get("case_version", 1),
        explanation_text=explanation.get("text", ""),
        explanation_evidence_ids=explanation.get("evidence_ids", []),
        ocr_results=ocr_results,
        retrieved_clauses=retrieved_clauses,
        evidence_image_paths=[
            str(ev.get("file_path", "")) for ev in case.get("evidence", [])
        ],
        system_events=case.get("events", []),
        trip_planned_dropoff=trip.get("planned_dropoff"),
        trip_recorded_dropoff=trip.get("recorded_dropoff"),
    )


def run_full_workflow(
    data_dir: Path,
    settings: Any,
    engine: str = "baseline",
) -> dict[str, Any]:
    """Run DB LOADER → OCR → RAG → Assessment on every case.

    Args:
        data_dir: Path to the fixture folder (e.g. data/test).
        ocr_kind: OCR adapter kind ("mock", "parse", "vlm", "fallback").
        settings: Application settings.
        engine: ``"baseline"`` (deterministic rule assessor), ``"judge"``
            (mock VLM judge), or ``"real"`` (real NIM VLM judge).
    """
    gold_labels = read_jsonl(data_dir / "gold_labels.jsonl")
    gold_by_case = {g["case_id"]: g for g in gold_labels}
    case_ids = sorted(gold_by_case.keys())
    # EVAL_LIMIT=N: lấy mẫu N case, xen kẽ đều theo nhãn (round-robin) để chạy nhanh
    limit = int(os.environ.get("EVAL_LIMIT", "0"))
    if limit:
        by_label = defaultdict(list)
        for cid in case_ids:
            by_label[gold_by_case[cid]["label"]].append(cid)
        groups = [by_label[k] for k in sorted(by_label)]
        case_ids = sorted([g[i] for i in range(max(map(len, groups))) for g in groups if i < len(g)][:limit])

    assembler = CaseAssembler(data_dir=data_dir, use_db=True)
    ocr_parse = NIMParseAdapter(settings=settings)
    ocr_fallback = FallbackOCRAdapter(settings=settings, data_dir=data_dir)
    retriever = PolicyRetriever(settings=settings, data_dir=data_dir, use_db=True)

    judge_adapter = None
    if engine in ("judge", "real"):
        if engine == "judge":
            judge_adapter = build_mock_judge_adapter(settings=settings, data_dir=data_dir)
        else:
            judge_adapter = build_judge_adapter(settings=settings, data_dir=data_dir)

    cache_path = Path(os.environ["EVAL_OCR_CACHE"]) if os.environ.get("EVAL_OCR_CACHE") else None
    ocr_cache: dict[str, Any] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path and cache_path.exists() else {}
    ocr_cache_lock = threading.Lock()

    def _run_one(case_id: str) -> dict[str, Any]:
        case = assembler.load_case(case_id)

        # STEP 2: OCR on each evidence image (parse → fallback)
        ocr_results = []
        for ev in case.get("evidence", []):
            file_path = Path(ev.get("file_path", ""))
            if not file_path.exists():
                continue
            eid = ev["evidence_id"]
            # EVAL_OCR_CACHE=<file.json>: dùng lại kết quả OCR của lần chạy trước để khỏi gọi API lặp lại.
            with ocr_cache_lock:
                cached_ocr = ocr_cache.get(eid)
            if cached_ocr is not None:
                ocr_results.append(cached_ocr)
                continue
            # Try parse first, fall back to fallback adapter on error
            ocr_result: OCRResult = ocr_parse.extract(eid, file_path)
            if ocr_result.status == "ERROR":
                ocr_result = ocr_fallback.extract(eid, file_path)
            ocr_dict = ocr_result.to_dict()
            ocr_results.append(ocr_dict)
            if ocr_result.status != "ERROR":
                with ocr_cache_lock:
                    ocr_cache[eid] = ocr_dict

        # STEP 3: RAG retriever with reranking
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

        # STEP 4: Assessment
        if engine in ("judge", "real"):
            judge_request = _build_judge_request(case, ocr_results, retrieved_clauses)
            judge_request._flag_reason = case.get("flag_reason", "")
            judge_response = judge_adapter.evaluate(judge_request)
            assessment = suggestion_to_assessment(
                judge_response.suggestion,
                analysis_id=f"JUDGE_A_{case_id}_v{case.get('case_version', 1)}",
            )
            assessment["case_id"] = case_id
            assessment["case_version"] = case.get("case_version", 1)
        else:
            assessment = assess_case(
                ROOT,
                case_id,
                data_dir_name=str(data_dir.name),
                ocr_results=ocr_results,
                retrieved_clauses=retrieved_clauses,
            )

        return {
            "case_id": case_id,
            "ocr_results": ocr_results,
            "retrieved_clauses": retrieved_clauses,
            "assessment": assessment,
        }

    # EVAL_WORKERS=N: chạy song song N case (mỗi case chờ LLM ~20 s); map giữ nguyên thứ tự case.
    with ThreadPoolExecutor(max_workers=int(os.environ.get("EVAL_WORKERS", "1"))) as pool:
        results = list(pool.map(_run_one, case_ids))
    if cache_path:
        cache_path.write_text(json.dumps(ocr_cache, ensure_ascii=False), encoding="utf-8")

    return {
        "data_dir": str(data_dir),
        "ocr_kind": "parse→fallback",
        "engine": engine,
        "total_cases": len(results),
        "results": results,
    }


def evaluate_against_gold(
    workflow_results: dict[str, Any],
    gold_labels: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare workflow predictions against gold labels and compute metrics."""
    gold_by_case = {g["case_id"]: g for g in gold_labels}

    y_true = []
    y_pred = []
    case_details = []
    citation_coverage_total = 0
    citation_coverage_count = 0
    explainability_issues = []

    for wr in workflow_results["results"]:
        cid = wr["case_id"]
        gold = gold_by_case.get(cid)
        if not gold:
            continue
        pred_label = wr["assessment"]["assessment"]
        true_label = gold["label"]

        # Normalize enum values to strings
        if hasattr(pred_label, 'value'):
            pred_label = pred_label.value
        if hasattr(true_label, 'value'):
            true_label = true_label.value

        y_true.append(true_label)
        y_pred.append(pred_label)

        # Citation coverage: every fact/conflict must have source_refs
        facts = wr["assessment"].get("facts", [])
        conflicts = wr["assessment"].get("conflicts", [])
        total_assertions = len(facts) + len(conflicts)
        asserted_with_refs = sum(
            1 for f in facts if f.get("source_refs")
        ) + sum(1 for c in conflicts if c.get("evidence_refs"))
        if total_assertions > 0:
            citation_coverage_total += asserted_with_refs
            citation_coverage_count += total_assertions
        if total_assertions > 0 and asserted_with_refs < total_assertions:
            explainability_issues.append({
                "case_id": cid,
                "total_assertions": total_assertions,
                "with_refs": asserted_with_refs,
            })

        # human_approval_required must be true
        if wr["assessment"].get("human_approval_required") is not True:
            explainability_issues.append({
                "case_id": cid,
                "issue": "human_approval_required not true",
            })

        # mode must match the expected engine mode
        expected_mode = {
            "baseline": "SYNTHETIC_RULE_BASELINE",
            "judge": "SYNTHETIC_MOCK_VLM_JUDGE",
            "real": "SYNTHETIC_HYBRID_JUDGE",
        }.get(workflow_results.get("engine", "baseline"), "SYNTHETIC_RULE_BASELINE")
        if wr["assessment"].get("mode") != expected_mode:
            explainability_issues.append({
                "case_id": cid,
                "issue": f"mode is {wr['assessment'].get('mode')}, expected {expected_mode}",
            })

        case_details.append({
            "case_id": cid,
            "true_label": true_label,
            "pred_label": pred_label,
            "match": true_label == pred_label,
            "ocr_items": len(wr["ocr_results"]),
            "retrieved_clauses": len(wr["retrieved_clauses"]),
        })

    metrics = compute_metrics(y_true, y_pred, LABELS)
    metrics["case_details"] = case_details
    metrics["citation_coverage"] = {
        "asserted_with_refs": citation_coverage_total,
        "total_assertions": citation_coverage_count,
        "coverage_rate": round(
            safe_div(citation_coverage_total, citation_coverage_count), 4
        ),
    }
    metrics["explainability_issues"] = explainability_issues
    metrics["explainability_issue_count"] = len(explainability_issues)
    metrics["data_dir"] = workflow_results.get("data_dir", "")
    metrics["ocr_kind"] = workflow_results.get("ocr_kind", "")

    return metrics


def print_report(metrics: dict[str, Any]) -> None:
    """Print a human-readable evaluation report."""
    print("=" * 70)
    print("FULL WORKFLOW EVALUATION REPORT")
    print("=" * 70)
    print(f"Data dir      : {metrics.get('data_dir', 'N/A')}")
    print(f"OCR kind      : {metrics.get('ocr_kind', 'N/A')}")
    print(f"Total cases   : {metrics['n']}")
    print()

    # ---- Overall metrics ----
    print("-" * 70)
    print("OVERALL METRICS")
    print("-" * 70)
    print(f"Accuracy           : {fmt_num(metrics['accuracy'])}")
    print(f"Macro Precision    : {fmt_num(metrics['macro_precision'])}")
    print(f"Macro Recall       : {fmt_num(metrics['macro_recall'])}")
    print(f"Macro F1           : {fmt_num(metrics['macro_f1'])}")
    print(f"Weighted F1        : {fmt_num(metrics['weighted_f1'])}")
    print(f"Macro MCC          : {fmt_num(metrics['macro_mcc'])}")
    print()

    # ---- Confusion matrix ----
    print("-" * 70)
    print("CONFUSION MATRIX (rows=true, cols=pred)")
    print("-" * 70)
    labels = LABELS
    header = "true\\pred   " + "   ".join(f"{l:>22}" for l in labels)
    print(header)
    for t_label in labels:
        row = [f"{metrics['confusion_matrix'][t_label][p_label]}" for p_label in labels]
        print(f"{t_label:>12}   " + "   ".join(f"{v:>22}" for v in row))
    print()

    # ---- Per-class metrics ----
    print("-" * 70)
    print("PER-CLASS METRICS")
    print("-" * 70)
    print(f"{'Label':>24} {'Precision':>10} {'Recall':>10} {'F1':>10} {'Support':>10}")
    for label in labels:
        pc = metrics["per_class"][label]
        print(
            f"{label:>24} "
            f"{pc['precision']:>10.4f} "
            f"{pc['recall']:>10.4f} "
            f"{pc['f1']:>10.4f} "
            f"{pc['support']:>10}"
        )
    print()

    # ---- Citation coverage ----
    print("-" * 70)
    print("EXPLAINABILITY / CITATION COVERAGE")
    print("-" * 70)
    cc = metrics["citation_coverage"]
    print(f"Assertions with source_refs : {cc['asserted_with_refs']}")
    print(f"Total assertions            : {cc['total_assertions']}")
    print(f"Citation coverage rate      : {fmt_num(cc['coverage_rate'])}")
    print(f"Explainability issues       : {metrics['explainability_issue_count']}")
    for issue in metrics["explainability_issues"][:10]:
        print(f"  - {issue}")
    print()

    # ---- Mismatches ----
    print("-" * 70)
    print("MISMATCHES (true != pred)")
    print("-" * 70)
    mismatches = [d for d in metrics["case_details"] if not d["match"]]
    print(f"Total mismatches: {len(mismatches)}")
    for d in mismatches:
        print(f"  {d['case_id']}: true={d['true_label']}, pred={d['pred_label']}")
    print()

    # ---- Match rate by label ----
    print("-" * 70)
    print("MATCH RATE BY TRUE LABEL")
    print("-" * 70)
    for label in LABELS:
        label_cases = [d for d in metrics["case_details"] if d["true_label"] == label]
        if label_cases:
            match_rate = sum(1 for d in label_cases if d["match"]) / len(label_cases)
            print(f"  {label:>24}: {fmt_num(match_rate)} ({sum(1 for d in label_cases if d['match'])}/{len(label_cases)})")
    print()


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/evaluate_full_workflow.py [data_dir] [ocr_kind] [engine]")
        print("Example: python scripts/evaluate_full_workflow.py data/test mock baseline")
        print("Example: python scripts/evaluate_full_workflow.py data/test mock judge")
        print("Example: python scripts/evaluate_full_workflow.py data/test mock real")
        sys.exit(1)

    data_dir = Path(sys.argv[1])
    if not data_dir.is_absolute():
        data_dir = ROOT / data_dir
    engine = sys.argv[2] if len(sys.argv) > 2 else "baseline"

    if engine not in ("baseline", "judge", "real"):
        print(f"Unknown engine: {engine}. Use 'baseline', 'judge' (mock), or 'real' (NIM VLM).")
        sys.exit(1)

    sys.path.insert(0, str(ROOT))

    settings = get_settings()

    workflow_results = run_full_workflow(data_dir, settings, engine=engine)

    gold_labels = read_jsonl(data_dir / "gold_labels.jsonl")
    metrics = evaluate_against_gold(workflow_results, gold_labels)

    print_report(metrics)

    # Write JSON report
    report_path = ROOT / ("evaluation_report.json" if not os.environ.get("EVAL_LIMIT") else f"evaluation_report_{os.environ['EVAL_LIMIT']}.json")
    report = {
        "data_dir": str(data_dir),
        "ocr_kind": "parse→fallback",
        "engine": engine,
        "metrics": metrics,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nFull report written to: {report_path}", flush=True)
    sys.exit(0)


if __name__ == "__main__":
    main()
