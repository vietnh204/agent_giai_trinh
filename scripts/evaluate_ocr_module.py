"""OCR Module Evaluation - Measures OCR accuracy across all test cases.

Evaluates the OCR module against expected_ocr.jsonl ground truth, measuring:
- Status accuracy (OK/UNREADABLE/ERROR match rate)
- Field extraction precision/recall/F1 per field type
- Bounding box accuracy (IoU)
- Quality flag accuracy
- Overall OCR quality score

Usage:
    python scripts/evaluate_ocr_module.py [data_dir_name] [ocr_kind]

Examples:
    python scripts/evaluate_ocr_module.py synthetic_100 mock
    python scripts/evaluate_ocr_module.py synthetic_100 parse
    python scripts/evaluate_ocr_module.py synthetic_100 vlm
    python scripts/evaluate_ocr_module.py synthetic_100 fallback
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402
from backend.ocr import build_adapter  # noqa: E402


def compute_iou(box1: list[float], box2: list[float]) -> float:
    """Compute Intersection over Union for two bounding boxes [x1, y1, x2, y2]."""
    if not box1 or not box2 or len(box1) != 4 or len(box2) != 4:
        return 0.0

    x1 = max(box1[0], box2[0])
    y1 = max(box1[1], box2[1])
    x2 = min(box1[2], box2[2])
    y2 = min(box1[3], box2[3])

    if x2 <= x1 or y2 <= y1:
        return 0.0

    intersection = (x2 - x1) * (y2 - y1)
    area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
    area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
    union = area1 + area2 - intersection

    if union <= 0:
        return 0.0

    return intersection / union


def safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def evaluate_ocr(
    data_dir_name: str = "synthetic_100",
    ocr_kind: str = "fallback",
) -> dict[str, Any]:
    """Evaluate OCR module against expected_ocr.jsonl ground truth."""

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))

    settings = get_settings()
    data_dir = root / "data" / data_dir_name
    evidence_dir = data_dir / "evidence"

    manifest = read_jsonl(data_dir / "evidence" / "manifest.jsonl")
    expected_ocr = {row["evidence_id"]: row for row in read_jsonl(data_dir / "evidence" / "expected_ocr.jsonl")}

    adapter = build_adapter(ocr_kind, settings=settings, data_dir=data_dir)

    total_cases = 0
    status_correct = 0
    status_errors = []

    field_tp = defaultdict(int)
    field_fp = defaultdict(int)
    field_fn = defaultdict(int)
    field_exact_match = defaultdict(int)

    iou_scores = []
    iou_count = 0

    quality_flags_correct = 0
    quality_flags_total = 0

    results = []

    # Fields that exist only in case metadata / json schemas, not as visible
    # text in the evidence images. OCR cannot extract them, so they are
    # excluded from field-level precision/recall/F1 to avoid penalizing the
    # parse model for values it cannot see (e.g. DEMO_C001, vehicle_breakdown).
    METADATA_ONLY_FIELDS = {"case_reference", "category"}

    for entry in manifest:
        eid = entry["evidence_id"]
        storage_ref = entry["storage_ref"]
        file_path = evidence_dir / storage_ref

        exp = expected_ocr.get(eid)
        if exp is None:
            continue

        total_cases += 1

        ocr_result = adapter.extract(eid, file_path)
        result_dict = ocr_result.to_dict() if hasattr(ocr_result, "to_dict") else ocr_result

        pred_status = result_dict.get("status", "")
        exp_status = exp.get("status", "")
        status_match = pred_status == exp_status
        if status_match:
            status_correct += 1
        else:
            status_errors.append({
                "evidence_id": eid,
                "expected": exp_status,
                "predicted": pred_status,
            })

        exp_fields = {f["field"]: f for f in exp.get("fields", [])}
        pred_fields = {f["field"]: f for f in result_dict.get("fields", [])}

        all_fields = set(exp_fields.keys()) | set(pred_fields.keys())

        for field_name in all_fields:
            # Skip metadata-only fields that are not visible in images.
            if field_name in METADATA_ONLY_FIELDS:
                continue

            exp_field = exp_fields.get(field_name)
            pred_field = pred_fields.get(field_name)

            if exp_field and pred_field:
                field_tp[field_name] += 1
                if exp_field.get("value", "") == pred_field.get("value", ""):
                    field_exact_match[field_name] += 1
                exp_bbox = exp_field.get("bbox")
                pred_bbox = pred_field.get("bbox")
                if exp_bbox and pred_bbox:
                    iou = compute_iou(exp_bbox, pred_bbox)
                    iou_scores.append(iou)
                    iou_count += 1
            elif pred_field and not exp_field:
                field_fp[field_name] += 1
            elif exp_field and not pred_field:
                field_fn[field_name] += 1

        exp_flags = set(exp.get("quality_flags", []))
        pred_flags = set(result_dict.get("quality_flags", []))
        quality_flags_total += 1
        if exp_flags == pred_flags:
            quality_flags_correct += 1

        results.append({
            "evidence_id": eid,
            "storage_ref": storage_ref,
            "pred_status": pred_status,
            "exp_status": exp_status,
            "status_match": status_match,
            "ocr_fields": len(pred_fields),
            "exp_fields": len(exp_fields),
            "iou": iou_scores[-1] if iou_scores else 0.0,
        })

    total_tp = sum(field_tp.values())
    total_fp = sum(field_fp.values())
    total_fn = sum(field_fn.values())

    overall_precision = safe_div(total_tp, total_tp + total_fp)
    overall_recall = safe_div(total_tp, total_tp + total_fn)
    overall_f1 = safe_div(2 * overall_precision * overall_recall, overall_precision + overall_recall)

    per_field = {}
    all_field_names = sorted(set(list(field_tp.keys()) + list(field_fp.keys()) + list(field_fn.keys())))
    for field_name in all_field_names:
        tp = field_tp.get(field_name, 0)
        fp = field_fp.get(field_name, 0)
        fn = field_fn.get(field_name, 0)
        exact = field_exact_match.get(field_name, 0)
        prec = safe_div(tp, tp + fp)
        rec = safe_div(tp, tp + fn)
        f1 = safe_div(2 * prec * rec, prec + rec)
        exact_rate = safe_div(exact, tp) if tp > 0 else 0.0
        per_field[field_name] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "exact_match_rate": round(exact_rate, 4),
        }

    avg_iou = safe_div(sum(iou_scores), iou_count) if iou_count > 0 else 0.0

    status_accuracy = safe_div(status_correct, total_cases)
    quality_flag_accuracy = safe_div(quality_flags_correct, quality_flags_total)

    return {
        "data_dir_name": data_dir_name,
        "ocr_kind": ocr_kind,
        "total_cases": total_cases,
        "status_accuracy": round(status_accuracy, 4),
        "quality_flag_accuracy": round(quality_flag_accuracy, 4),
        "overall_precision": round(overall_precision, 4),
        "overall_recall": round(overall_recall, 4),
        "overall_f1": round(overall_f1, 4),
        "avg_iou": round(avg_iou, 4),
        "iou_count": iou_count,
        "status_errors_count": len(status_errors),
        "status_errors": status_errors[:20],
        "per_field": per_field,
        "per_case": results,
    }


def print_report(metrics: dict[str, Any]) -> None:
    """Print human-readable OCR evaluation report."""
    print("=" * 70)
    print("OCR MODULE EVALUATION REPORT")
    print("=" * 70)
    print(f"Data dir      : {metrics['data_dir_name']}")
    print(f"OCR kind      : {metrics['ocr_kind']}")
    print(f"Total cases   : {metrics['total_cases']}")
    print()

    print("-" * 70)
    print("OVERALL ACCURACY METRICS")
    print("-" * 70)
    print(f"Status Accuracy           : {metrics['status_accuracy']:.4f}")
    print(f"Quality Flag Accuracy     : {metrics['quality_flag_accuracy']:.4f}")
    print(f"Overall Precision         : {metrics['overall_precision']:.4f}")
    print(f"Overall Recall            : {metrics['overall_recall']:.4f}")
    print(f"Overall F1 Score          : {metrics['overall_f1']:.4f}")
    print(f"Average IoU (bbox)        : {metrics['avg_iou']:.4f}")
    print(f"IoU count                 : {metrics['iou_count']}")
    print(f"Status Errors Count       : {metrics['status_errors_count']}")
    print()

    print("-" * 70)
    print("PER-FIELD METRICS")
    print("-" * 70)
    print(f"{'Field':>20} {'Precision':>10} {'Recall':>10} {'F1':>10} {'ExactMatch':>12} {'TP':>6} {'FP':>6} {'FN':>6}")
    for field_name, metrics_f in sorted(metrics["per_field"].items()):
        print(
            f"{field_name:>20} "
            f"{metrics_f['precision']:>10.4f} "
            f"{metrics_f['recall']:>10.4f} "
            f"{metrics_f['f1']:>10.4f} "
            f"{metrics_f['exact_match_rate']:>12.4f} "
            f"{metrics_f['tp']:>6} "
            f"{metrics_f['fp']:>6} "
            f"{metrics_f['fn']:>6}"
        )
    print()

    print("-" * 70)
    print("STATUS ERRORS (first 10)")
    print("-" * 70)
    for err in metrics["status_errors"][:10]:
        print(f"  {err['evidence_id']}: expected={err['expected']}, predicted={err['predicted']}")
    print()

    print("-" * 70)
    print("PER-CASE OCR RESULTS (first 20)")
    print("-" * 70)
    for r in metrics["per_case"][:20]:
        print(
            f"  {r['evidence_id']}: status={r['pred_status']} "
            f"(exp={r['exp_status']}, match={r['status_match']}), "
            f"fields={r['ocr_fields']} (exp={r['exp_fields']}), "
            f"IoU={r['iou']:.3f}"
        )
    print()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="OCR Module Evaluation")
    parser.add_argument("data_dir_name", nargs="?", default="synthetic_100", help="Data directory name")
    parser.add_argument("ocr_kind", nargs="?", default="fallback", help="OCR adapter kind (mock, parse, vlm, fallback)")
    args = parser.parse_args()

    metrics = evaluate_ocr(args.data_dir_name, args.ocr_kind)
    print_report(metrics)

    report_path = Path(__file__).resolve().parents[1] / "evaluation_ocr.json"
    report_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nFull report written to: {report_path}")


if __name__ == "__main__":
    main()