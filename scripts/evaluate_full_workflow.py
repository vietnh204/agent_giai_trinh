"""Full-workflow evaluation script: LOADER → OCR → RAG → Assessment → Metrics.

Runs the complete backend pipeline on every case in synthetic_100 and compares
predictions against gold_labels.jsonl. Computes accuracy, per-class precision/
recall/F1, macro-F1, weighted-F1, MCC, confusion matrix, citation coverage,
and explainability quality metrics.

Usage:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py [data_dir_name] [ocr_kind]

Examples:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/evaluate_full_workflow.py synthetic_100 fallback
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.loaders import CaseAssembler  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402
from backend.ocr import build_adapter, OCRResult  # noqa: E402
from backend.rag import PolicyRetriever  # noqa: E402
from backend.baseline import assess_case  # noqa: E402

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
    # Confusion matrix
    cm = {t: {p: 0 for p in labels} for t in labels}
    for t, p in zip(y_true, y_pred):
        cm[t][p] += 1

    # Per-class metrics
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

    # Accuracy
    correct = sum(cm[l][l] for l in labels)
    accuracy = safe_div(correct, n)

    # Macro-F1 (unweighted average of per-class F1)
    macro_f1 = safe_div(sum(pc["f1"] for pc in per_class.values()), len(labels))

    # Weighted-F1 (support-weighted)
    total_support = sum(pc["support"] for pc in per_class.values())
    weighted_f1 = safe_div(
        sum(pc["f1"] * pc["support"] for pc in per_class.values()), total_support
    )

    # Macro precision / recall
    macro_precision = safe_div(
        sum(pc["precision"] for pc in per_class.values()), len(labels)
    )
    macro_recall = safe_div(
        sum(pc["recall"] for pc in per_class.values()), len(labels)
    )

    # MCC per class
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


def run_full_workflow(
    root: Path,
    data_dir_name: str,
    ocr_kind: str,
    settings: Any,
) -> dict[str, Any]:
    """Run LOADER → OCR → RAG → Assessment on every case."""
    data_dir = root / "data" / data_dir_name
    gold_labels = read_jsonl(data_dir / "gold_labels.jsonl")
    gold_by_case = {g["case_id"]: g for g in gold_labels}
    case_ids = sorted(gold_by_case.keys())

    assembler = CaseAssembler(data_dir=data_dir)
    adapter = build_adapter(ocr_kind, settings=settings, data_dir=data_dir)
    retriever = PolicyRetriever(settings=settings, data_dir=data_dir)

    results = []
    for case_id in case_ids:
        case = assembler.load_case(case_id)

        # STEP 2: OCR on each evidence image
        ocr_results = []
        for ev in case.get("evidence", []):
            from pathlib import Path as _Path

            file_path = _Path(ev["file_path"])
            ocr_result: OCRResult = adapter.extract(ev["evidence_id"], file_path)
            ocr_results.append(ocr_result.to_dict())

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

        # STEP 4: Assessment using OCR + RAG results (deterministic baseline)
        assessment = assess_case(
            root,
            case_id,
            data_dir_name=data_dir_name,
            ocr_results=ocr_results,
            retrieved_clauses=retrieved_clauses,
        )

        results.append({
            "case_id": case_id,
            "ocr_results": ocr_results,
            "retrieved_clauses": retrieved_clauses,
            "assessment": assessment,
        })

    return {
        "data_dir": data_dir_name,
        "ocr_kind": ocr_kind,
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

        # mode must be SYNTHETIC_RULE_BASELINE
        if wr["assessment"].get("mode") != "SYNTHETIC_RULE_BASELINE":
            explainability_issues.append({
                "case_id": cid,
                "issue": f"mode is {wr['assessment'].get('mode')}",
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


workflow_results_global: dict[str, Any] = {}


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/evaluate_full_workflow.py [data_dir_name] [ocr_kind]")
        print("Example: python scripts/evaluate_full_workflow.py synthetic_100 fallback")
        sys.exit(1)

    data_dir_name = sys.argv[1]
    ocr_kind = sys.argv[2] if len(sys.argv) > 2 else "fallback"

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))

    settings = get_settings()

    workflow_results = run_full_workflow(root, data_dir_name, ocr_kind, settings)

    gold_labels = read_jsonl(root / "data" / data_dir_name / "gold_labels.jsonl")
    metrics = evaluate_against_gold(workflow_results, gold_labels)

    print_report(metrics)

    # Write JSON report
    report_path = root / "evaluation_report.json"
    report = {
        "data_dir": data_dir_name,
        "ocr_kind": ocr_kind,
        "metrics": metrics,
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nFull report written to: {report_path}", flush=True)
    sys.exit(0)


if __name__ == "__main__":
    main()