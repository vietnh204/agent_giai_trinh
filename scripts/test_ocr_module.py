"""Terminal script to test the OCR module on synthetic_100 data.

Usage:
    # Test ALL evidence images with one model
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/test_ocr_module.py synthetic_100 mock

    # Test ONE evidence image with one model
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/test_ocr_module.py synthetic_100 mock --image DEMO_E001

    # Test ONE image with TWO different models side-by-side
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/test_ocr_module.py synthetic_100 mock parse --image DEMO_E001

    # Test ALL images with TWO models and compare
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python \
        scripts/test_ocr_module.py synthetic_100 mock parse

Arguments:
    data_dir_name  "synthetic" or "synthetic_100" (default: synthetic_100)
    model_a        First OCR adapter kind: mock | parse | vlm (default: mock)
    model_b        Second OCR adapter kind for comparison (optional)
    --image EID    Process only this evidence_id or storage_ref (optional)

Examples:
    python scripts/test_ocr_module.py synthetic_100 mock
    python scripts/test_ocr_module.py synthetic_100 mock --image DEMO_E001
    python scripts/test_ocr_module.py synthetic_100 mock parse --image DEMO_E001
    python scripts/test_ocr_module.py synthetic_100 mock parse
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
from backend.ocr import MockOCRAdapter, build_adapter, OCRResult  # noqa: E402
from backend.loaders.common import read_jsonl  # noqa: E402


def fmt(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def resolve_image(evidence_dir: Path, manifest: list[dict], image_ref: str | None) -> dict | None:
    """Find a manifest entry by evidence_id or storage_ref."""
    if image_ref is None:
        return None
    for entry in manifest:
        if entry["evidence_id"] == image_ref or entry["storage_ref"] == image_ref:
            return entry
    return None


def process_one(
    adapter,
    entry: dict,
    evidence_dir: Path,
    expected: dict | None = None,
) -> dict:
    """Run OCR on a single evidence item and return a result dict."""
    eid = entry["evidence_id"]
    storage_ref = entry["storage_ref"]
    file_path = evidence_dir / storage_ref

    print(f"  file_exists : {file_path.is_file()}")
    print(f"  file_size   : {entry['size_bytes']} bytes")
    print(f"  mime_type   : {entry['mime_type']}")

    result: OCRResult = adapter.extract(eid, file_path)
    result_dict = result.to_dict()

    print(f"  status      : {result.status}")
    print(f"  quality_flags: {result.quality_flags}")
    if result.error_message:
        print(f"  error       : {result.error_message}")
    print(f"  source_ref  : {result.source_ref}")

    # Compare against expected_ocr.jsonl
    if expected is not None:
        exp = expected.get(eid)
        if exp is None:
            print(f"  EXPECTED    : NOT FOUND in expected_ocr.jsonl")
        else:
            exp_status = exp.get("status", "UNKNOWN")
            exp_fields = exp.get("fields", [])
            exp_flags = exp.get("quality_flags", [])
            status_match = result.status == exp_status
            fields_match = len(result.fields) == len(exp_fields)
            flags_match = result.quality_flags == exp_flags
            match_ok = status_match and fields_match and flags_match
            print(f"  EXPECTED status: {exp_status} {'✓' if status_match else '✗'}")
            print(f"  EXPECTED fields: {len(exp_fields)} {'✓' if fields_match else '✗'}")
            print(f"  EXPECTED flags : {exp_flags} {'✓' if flags_match else '✗'}")

    if result.fields:
        print(f"  FIELDS:")
        for f in result.fields:
            print(f"     - {f.field} = {f.value} (bbox={f.bbox}, page={f.page}, ref={f.source_ref})")

    return result_dict


def print_side_by_side(label_a: str, result_a: dict, label_b: str, result_b: dict) -> None:
    """Print a side-by-side comparison of two OCR results."""
    print("\n" + "-" * 60)
    print(f"SIDE-BY-SIDE: {label_a} vs {label_b}")
    print("-" * 60)
    print(f"  status      : {result_a['status']:<12} | {result_b['status']}")
    print(f"  quality_flags: {result_a['quality_flags']!s:<12} | {result_b['quality_flags']}")
    if result_a.get("error_message") or result_b.get("error_message"):
        print(f"  error_a     : {result_a.get('error_message')}")
        print(f"  error_b     : {result_b.get('error_message')}")
    fields_a = result_a.get("fields", [])
    fields_b = result_b.get("fields", [])
    print(f"  field_count : {len(fields_a):<12} | {len(fields_b)}")
    max_fields = max(len(fields_a), len(fields_b))
    for i in range(max_fields):
        fa = fields_a[i] if i < len(fields_a) else None
        fb = fields_b[i] if i < len(fields_b) else None
        fa_str = f"{fa['field']}={fa['value']}" if fa else "-"
        fb_str = f"{fb['field']}={fb['value']}" if fb else "-"
        match = "✓" if fa and fb and fa["field"] == fb["field"] and fa["value"] == fb["value"] else "✗"
        print(f"  field[{i}]  : {fa_str:<40} | {fb_str:<40} {match}")
    print("-" * 60)


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    data_dir_name = sys.argv[1]

    # Parse optional args: [model_a] [model_b] [--image EID]
    _SENTINEL = object()
    model_a: str | object = _SENTINEL
    model_b: str | object = _SENTINEL
    image_ref = None

    i = 2
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--image":
            if i + 1 < len(sys.argv):
                image_ref = sys.argv[i + 1]
                i += 2
            else:
                print("ERROR: --image requires an evidence_id or storage_ref value")
                sys.exit(1)
        elif model_a is _SENTINEL:
            model_a = arg
            i += 1
        elif model_b is _SENTINEL:
            model_b = arg
            i += 1
        else:
            print(f"ERROR: unexpected argument: {arg}")
            sys.exit(1)

    if model_a is _SENTINEL:
        model_a = "mock"
    if model_b is _SENTINEL:
        model_b = None

    data_dir = ROOT / "data" / data_dir_name
    evidence_dir = data_dir / "evidence"
    manifest_path = evidence_dir / "manifest.jsonl"
    expected_ocr_path = evidence_dir / "expected_ocr.jsonl"

    if not manifest_path.is_file():
        print(f"ERROR: manifest not found: {manifest_path}")
        sys.exit(1)
    if not expected_ocr_path.is_file():
        print(f"ERROR: expected_ocr not found: {expected_ocr_path}")
        sys.exit(1)

    settings = get_settings()
    print("=" * 70)
    print(f"OCR MODULE TEST — data: {data_dir_name}")
    print(f"  Model A: {model_a}" + (f"  |  Model B: {model_b}" if model_b else ""))
    print(f"  Image  : {image_ref or 'ALL'}")
    print("=" * 70)
    print(f"  NIM API key set : {bool(settings.nvidia_api_key)}")
    print()

    manifest = read_jsonl(manifest_path)
    expected = {row["evidence_id"]: row for row in read_jsonl(expected_ocr_path)}

    # Filter to single image if requested
    target_entry = resolve_image(evidence_dir, manifest, image_ref)
    if image_ref and target_entry is None:
        print(f"ERROR: image '{image_ref}' not found in manifest.")
        print(f"Available evidence_ids: {[e['evidence_id'] for e in manifest[:10]]}...")
        sys.exit(1)
    entries = [target_entry] if target_entry else manifest

    print(f"  Evidence to process: {len(entries)}")
    print()

    # Build adapters
    adapter_a = build_adapter(model_a, settings=settings, data_dir=data_dir)
    adapter_b = build_adapter(model_b, settings=settings, data_dir=data_dir) if model_b else None

    results_a: list[dict] = []
    results_b: list[dict] = [] if adapter_b else None
    status_counts_a: dict[str, int] = {}
    mismatch_count = 0
    field_total = 0

    for entry in entries:
        eid = entry["evidence_id"]
        storage_ref = entry["storage_ref"]
        print(f"\n{'=' * 70}")
        print(f"EVIDENCE: {eid} ({storage_ref})")
        print(f"{'=' * 70}")

        # Model A
        print(f"\n--- Model A: {model_a} ---")
        result_a = process_one(adapter_a, entry, evidence_dir, expected)
        results_a.append(result_a)
        status_counts_a[result_a["status"]] = status_counts_a.get(result_a["status"], 0) + 1
        field_total += len(result_a.get("fields", []))

        # Compare against expected
        exp = expected.get(eid)
        if exp:
            exp_status = exp.get("status", "UNKNOWN")
            exp_fields = exp.get("fields", [])
            exp_flags = exp.get("quality_flags", [])
            match_ok = (
                result_a["status"] == exp_status
                and len(result_a.get("fields", [])) == len(exp_fields)
                and result_a.get("quality_flags") == exp_flags
            )
            if not match_ok:
                mismatch_count += 1

        # Model B (side-by-side)
        if adapter_b:
            print(f"\n--- Model B: {model_b} ---")
            result_b = process_one(adapter_b, entry, evidence_dir, expected)
            if results_b is not None:
                results_b.append(result_b)
            print_side_by_side(model_a, result_a, model_b, result_b)

    # ── Summary ──
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Total evidence processed : {len(results_a)}")
    print(f"  Model A ({model_a}) status breakdown : {dict(sorted(status_counts_a.items()))}")
    print(f"  Model A total fields extracted : {field_total}")
    if expected:
        print(f"  Model A mismatches vs expected : {mismatch_count}")
        match_rate = ((len(results_a) - mismatch_count) / len(results_a) * 100) if results_a else 0
        print(f"  Model A match rate             : {match_rate:.1f}%")

    if results_b is not None:
        status_counts_b: dict[str, int] = {}
        for r in results_b:
            status_counts_b[r["status"]] = status_counts_b.get(r["status"], 0) + 1
        field_total_b = sum(len(r.get("fields", [])) for r in results_b)
        mismatch_b = 0
        for r, entry in zip(results_b, entries):
            exp = expected.get(entry["evidence_id"])
            if exp:
                exp_status = exp.get("status", "UNKNOWN")
                exp_fields = exp.get("fields", [])
                exp_flags = exp.get("quality_flags", [])
                match_ok = (
                    r["status"] == exp_status
                    and len(r.get("fields", [])) == len(exp_fields)
                    and r.get("quality_flags") == exp_flags
                )
                if not match_ok:
                    mismatch_b += 1
        print(f"  Model B ({model_b}) status breakdown : {dict(sorted(status_counts_b.items()))}")
        print(f"  Model B total fields extracted   : {field_total_b}")
        print(f"  Model B mismatches vs expected : {mismatch_b}")
        match_rate_b = ((len(results_b) - mismatch_b) / len(results_b) * 100) if results_b else 0
        print(f"  Model B match rate             : {match_rate_b:.1f}%")

    # Errors
    errors = [r for r in results_a if r["status"] == "ERROR"]
    if errors:
        print("\nERRORS (Model A):")
        for r in errors:
            print(f"  - {r['evidence_id']}: {r.get('error_message')}")

    # Unreadable
    unreadable = [r for r in results_a if r["status"] == "UNREADABLE"]
    if unreadable:
        print("\nUNREADABLE (Model A):")
        for r in unreadable:
            print(f"  - {r['evidence_id']}: flags={r.get('quality_flags')}")

    # OK items
    ok_items = [r for r in results_a if r["status"] == "OK"]
    print(f"\nOK items (Model A, {len(ok_items)}):")
    for r in ok_items:
        print(f"  - {r['evidence_id']}: {len(r.get('fields', []))} fields, flags={r.get('quality_flags')}")

    print("\nDone.")


if __name__ == "__main__":
    main()
