#!/usr/bin/env python3
"""Generate policies and evidence for synthetic_100 dataset."""

import hashlib
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[0]
OUT = ROOT / "data" / "synthetic_100"

# ── Policies metadata ─────────────────────────────────────────────────────
POLICIES_METADATA = [
    {
        "policy_id": "DEMO_POLICY_01",
        "version": "1.0",
        "title": "Quy định DEMO thẩm định giải trình",
        "status": "APPROVED",
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_codes": ["DEMO_TRIP_ROUTE_REVIEW"],
        "effective_from": "2026-01-01T00:00:00+07:00",
        "effective_to": None,
        "clause_id": "DEMO_R1",
        "section": "DEMO_R1",
        "text": "Cờ nghi vấn chỉ tạo hồ sơ rà soát; kết luận cần có căn cứ và người có thẩm quyền duyệt.",
        "source_ref": "policy:DEMO_POLICY_01:v1.0:DEMO_R1",
        "document_ref": "documents/DEMO_POLICY_01_v1.md",
        "approved_by_ref": "DEMO_MENTOR",
        "synthetic": True,
    },
    {
        "policy_id": "DEMO_POLICY_01",
        "version": "1.0",
        "title": "Quy định DEMO thẩm định giải trình",
        "status": "APPROVED",
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_codes": ["DEMO_TRIP_ROUTE_REVIEW"],
        "effective_from": "2026-01-01T00:00:00+07:00",
        "effective_to": None,
        "clause_id": "DEMO_R2",
        "section": "DEMO_R2",
        "text": "Nếu chưa đủ bằng chứng giải quyết chi tiết cốt lõi của giải trình, trả trạng thái chưa đủ bằng chứng và nêu thông tin cần bổ sung.",
        "source_ref": "policy:DEMO_POLICY_01:v1.0:DEMO_R2",
        "document_ref": "documents/DEMO_POLICY_01_v1.md",
        "approved_by_ref": "DEMO_MENTOR",
        "synthetic": True,
    },
    {
        "policy_id": "DEMO_POLICY_01",
        "version": "1.0",
        "title": "Quy định DEMO thẩm định giải trình",
        "status": "APPROVED",
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_codes": ["DEMO_TRIP_ROUTE_REVIEW"],
        "effective_from": "2026-01-01T00:00:00+07:00",
        "effective_to": None,
        "clause_id": "DEMO_R3",
        "section": "DEMO_R3",
        "text": "Khoảng trống GPS hoặc thiếu sự kiện được cung cấp không tự chứng minh một hành vi không xảy ra.",
        "source_ref": "policy:DEMO_POLICY_01:v1.0:DEMO_R3",
        "document_ref": "documents/DEMO_POLICY_01_v1.md",
        "approved_by_ref": "DEMO_MENTOR",
        "synthetic": True,
    },
    {
        "policy_id": "DEMO_POLICY_01",
        "version": "0.9",
        "title": "Quy định DEMO thẩm định giải trình",
        "status": "APPROVED",
        "tenant_id": "DEMO_TENANT",
        "market": "VN",
        "use_case_codes": ["DEMO_TRIP_ROUTE_REVIEW"],
        "effective_from": "2025-01-01T00:00:00+07:00",
        "effective_to": "2026-01-01T00:00:00+07:00",
        "clause_id": "DEMO_OLD",
        "section": "DEMO_R1",
        "text": "Bản cũ giả lập; không áp dụng cho hồ sơ tháng 10/2026.",
        "source_ref": "policy:DEMO_POLICY_01:v0.9:DEMO_OLD",
        "document_ref": "documents/DEMO_POLICY_01_v09.md",
        "approved_by_ref": "DEMO_MENTOR",
        "synthetic": True,
    },
    {
        "policy_id": "DEMO_OTHER_TENANT",
        "version": "1.0",
        "title": "Quy định DEMO thẩm định giải trình",
        "status": "APPROVED",
        "tenant_id": "DEMO_OTHER_TENANT",
        "market": "VN",
        "use_case_codes": ["DEMO_TRIP_ROUTE_REVIEW"],
        "effective_from": "2026-01-01T00:00:00+07:00",
        "effective_to": None,
        "clause_id": "DEMO_OTHER",
        "section": "DEMO_R1",
        "text": "Policy khác tenant, không được truy xuất cho hồ sơ DEMO_TENANT.",
        "source_ref": "policy:DEMO_OTHER_TENANT:v1.0:DEMO_OTHER",
        "document_ref": "documents/DEMO_OTHER_TENANT.md",
        "approved_by_ref": "DEMO_MENTOR",
        "synthetic": True,
    },
]

# Write policies metadata
with open(OUT / "policies" / "metadata.jsonl", "w", encoding="utf-8") as f:
    for p in POLICIES_METADATA:
        f.write(json.dumps(p, ensure_ascii=False) + "\n")

# Write policy documents
policy_docs = {
    "DEMO_POLICY_01_v1.md": """# POLICY GIẢ LẬP — không phải quy định GSM
Phiên bản 1.0, hiệu lực giả lập từ 01/01/2026. Chỉ dùng demo.

## DEMO_R1
Cờ nghi vấn chỉ tạo hồ sơ rà soát; kết luận cần có căn cứ và người có thẩm quyền duyệt.

## DEMO_R2
Nếu chưa đủ bằng chứng giải quyết chi tiết cốt lõi của giải trình, trả trạng thái chưa đủ bằng chứng và nêu thông tin cần bổ sung.

## DEMO_R3
Khoảng trống GPS hoặc thiếu sự kiện được cung cấp không tự chứng minh một hành vi không xảy ra.
""",
    "DEMO_POLICY_01_v09.md": """# POLICY GIẢ LẬP HẾT HIỆU LỰC
Bản 0.9, hết hiệu lực từ 01/01/2026; không dùng cho ca mẫu tháng 10/2026.
""",
    "DEMO_OTHER_TENANT.md": """# POLICY GIẢ LẬP KHÁC TENANT
Chỉ để kiểm thử lọc quyền; không dùng làm căn cứ cho DEMO_TENANT.
""",
}

for filename, content in policy_docs.items():
    with open(OUT / "policies" / "documents" / filename, "w", encoding="utf-8") as f:
        f.write(content)

print(f"Policies written: {len(POLICIES_METADATA)} metadata entries, {len(policy_docs)} documents")

# ── Evidence images ─────────────────────────────────────────────────────
EVIDENCE_IDS = [
    f"DEMO_E{i:03d}" for i in range(101, 115)  # E101-E114
]

CASES_FILE = OUT / "cases.jsonl"
cases = {}
with open(CASES_FILE, "r", encoding="utf-8") as f:
    for line in f:
        if line.strip():
            c = json.loads(line)
            cases[c["case_id"]] = c

manifest = []
expected_ocr = []

for i, eid in enumerate(EVIDENCE_IDS):
    case_id = f"DEMO_C{i+1:03d}"  # Map E101->C001, E102->C002, etc.
    
    # Image quality variants
    quality_options = ["OK", "OK", "OK", "UNREADABLE", "OK"]  # Mostly OK, some unreadable
    quality = quality_options[i % len(quality_options)]
    
    # Create image
    img = Image.new("RGB", (400, 300), color=(240, 240, 240))
    draw = ImageDraw.Draw(img)
    
    try:
        font = ImageFont.truetype("arial.ttf", 20)
        font_small = ImageFont.truetype("arial.ttf", 14)
    except:
        font = ImageFont.load_default()
        font_small = ImageFont.load_default()
    
    # Draw content based on quality
    draw.text((20, 20), "DEMO / SYNTHETIC TEST FIXTURE", fill=(100, 50, 50), font=font)
    draw.text((20, 50), f"Case: {case_id}", fill=(50, 50, 50), font=font)
    draw.text((20, 80), f"Evidence: {eid}", fill=(50, 50, 50), font=font)
    draw.text((20, 110), "Claim: Customer requested destination change.", fill=(50, 50, 50), font=font)
    
    if quality == "UNREADABLE":
        # Add blur-like effect by drawing random noise
        for _ in range(200):
            import random
            x = random.randint(0, 399)
            y = random.randint(0, 299)
            draw.point((x, y), fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)))
        draw.text((20, 200), "IMAGE UNREADABLE", fill=(200, 50, 50), font=font)
    
    # Save image
    img_path = OUT / "evidence" / f"{eid}.png"
    img.save(img_path, "PNG")
    
    # Calculate sha256
    sha256 = hashlib.sha256(img_path.read_bytes()).hexdigest()
    size_bytes = img_path.stat().st_size
    
    manifest.append({
        "evidence_id": eid,
        "case_id": case_id,
        "uploader_role": "DRIVER",
        "mime_type": "image/png",
        "size_bytes": size_bytes,
        "sha256": sha256,
        "storage_ref": f"{eid}.png",
        "uploaded_at": "2026-10-21T11:00:00+07:00",
        "claimed_captured_at": None,
        "synthetic": True,
    })
    
    # OCR expected
    if quality == "OK":
        expected_ocr.append({
            "evidence_id": eid,
            "status": "OK",
            "fields": [
                {
                    "field": "case_reference",
                    "value": case_id,
                    "bbox": [0.03, 0.15, 0.8, 0.3],
                    "page": 1,
                    "source_ref": f"evidence:{eid}:page1",
                }
            ],
            "quality_flags": [],
            "synthetic": True,
        })
    else:
        expected_ocr.append({
            "evidence_id": eid,
            "status": "UNREADABLE",
            "fields": [],
            "quality_flags": ["SYNTHETIC_BLUR"],
            "synthetic": True,
        })

# Write manifest
with open(OUT / "evidence" / "manifest.jsonl", "w", encoding="utf-8") as f:
    for m in manifest:
        f.write(json.dumps(m, ensure_ascii=False) + "\n")

# Write expected OCR
with open(OUT / "evidence" / "expected_ocr.jsonl", "w", encoding="utf-8") as f:
    for e in expected_ocr:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

print(f"Evidence: {len(manifest)} images, {len(expected_ocr)} OCR labels")
print(f"Images in {OUT / 'evidence'}: {len(list((OUT / 'evidence').glob('*.png')))}")
print("Done!")
