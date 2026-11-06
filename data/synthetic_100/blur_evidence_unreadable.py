"""Blur selected evidence images in synthetic_100 and promote their cases to UNREADABLE.

Mirrors data/synthetic (case DEMO_C007 / evidence DEMO_E007): a driver-submitted
image that is blurred (quality flag SYNTHETIC_BLUR, OCR status UNREADABLE) is
unusable, so the corresponding case label becomes UNREADABLE instead of one of
SUPPORTED / CONTRADICTED / INSUFFICIENT_EVIDENCE.

This introduces the UNREADABLE class into gold_labels so the model is no longer
trained/evaluated without ever seeing unreadable evidence (label bias).

Only image bytes, manifest sha256/size_bytes, expected_ocr status/flags and
gold_labels label/reasons are rewritten. All other manifest metadata is preserved.
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = Path(__file__).resolve().parent
EVID_DIR = DATA / "evidence"

BLUR_RADIUS = 12

# Cases whose driver evidence is blurred and therefore unusable.
# Every listed case has at least one evidence image and was previously
# INSUFFICIENT_EVIDENCE; unreadable evidence is a distinct, concrete reason
# for not being able to determine the case, hence the new UNREADABLE label.
UNREADABLE_CASES = [
    "DEMO_C007",
    "DEMO_C014",
    "DEMO_C019",
    "DEMO_C024",
    "DEMO_C030",
    "DEMO_C039",
    "DEMO_C067",
    "DEMO_C079",
    "DEMO_C090",
    "DEMO_C099",
]

UNREADABLE_REASON = (
    "Bằng chứng ảnh bị mờ/không đọc được (SYNTHETIC_BLUR), không thể xác minh độc lập "
    "phát biểu cốt lõi của giải trình."
)
UNREADABLE_MISSING = [
    "Bằng chứng ảnh rõ ràng, không bị mờ để xác minh phát biểu cốt lõi.",
]


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(p: Path, records):
    with p.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def blur_image(path: Path) -> bytes:
    img = Image.open(path).convert("RGB")
    blurred = img.filter(ImageFilter.GaussianBlur(radius=BLUR_RADIUS))
    buf = io.BytesIO()
    blurred.save(buf, format="PNG")
    return buf.getvalue()


def main():
    cases = load_jsonl(DATA / "cases.jsonl")
    case_by_id = {c["case_id"]: c for c in cases}
    manifest = load_jsonl(EVID_DIR / "manifest.jsonl")
    ocr = load_jsonl(EVID_DIR / "expected_ocr.jsonl")
    golds = load_jsonl(DATA / "gold_labels.jsonl")

    unknown = [cid for cid in UNREADABLE_CASES if cid not in case_by_id]
    if unknown:
        sys.exit(f"unknown case_id(s): {unknown}")

    evid_by_case = {}
    for m in manifest:
        evid_by_case.setdefault(m["case_id"], []).append(m)

    for cid in UNREADABLE_CASES:
        evids = evid_by_case.get(cid, [])
        if not evids:
            sys.exit(f"case {cid} has no evidence to blur")
        for m in evids:
            img_path = EVID_DIR / m["storage_ref"]
            if not img_path.is_file():
                sys.exit(f"evidence file missing: {img_path}")
            payload = blur_image(img_path)
            img_path.write_bytes(payload)
            m["size_bytes"] = len(payload)
            m["sha256"] = hashlib.sha256(payload).hexdigest()

    evid_ids_to_blur = {
        m["evidence_id"] for m in manifest if m["case_id"] in UNREADABLE_CASES
    }
    for o in ocr:
        if o["evidence_id"] in evid_ids_to_blur:
            o["status"] = "UNREADABLE"
            o["fields"] = []
            o["quality_flags"] = ["SYNTHETIC_BLUR"]

    for g in golds:
        if g["case_id"] in UNREADABLE_CASES:
            g["label"] = "UNREADABLE"
            g["reasons"] = [UNREADABLE_REASON]
            g["missing_information"] = list(UNREADABLE_MISSING)

    write_jsonl(EVID_DIR / "manifest.jsonl", manifest)
    write_jsonl(EVID_DIR / "expected_ocr.jsonl", ocr)
    write_jsonl(DATA / "gold_labels.jsonl", golds)

    blurred_evid = [m["evidence_id"] for m in manifest if m["case_id"] in UNREADABLE_CASES]
    print(
        f"blurred {len(blurred_evid)} evidence image(s) across {len(UNREADABLE_CASES)} case(s); "
        f"cases promoted to UNREADABLE: {', '.join(UNREADABLE_CASES)}"
    )


if __name__ == "__main__":
    main()
