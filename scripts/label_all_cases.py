"""Gán nhãn vàng (gold labels) cho toàn bộ 100 case kiểm thử (bắt đầu từ TEST_C26111809440601)
thuộc 5 tài xế DEMO_D102..DEMO_D106, bao phủ 20 loại vi phạm x 5 biến thể.

Xuất ra:
  - data/test/gold_labels.jsonl (cho backend và pytest)
  - data/test/golden_labes.js   (theo yêu cầu trực tiếp của user)
  - data/test/gold_labels.js    (alias chuẩn cho JS/TS frontend)
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.config import get_settings  # noqa: E402
import scripts.label_violation_cases as L102  # noqa: E402
from scripts.seed_violation_variants import FOCUS  # noqa: E402

FULL = {"S": "SUPPORTED", "C": "CONTRADICTED", "I": "INSUFFICIENT_EVIDENCE"}

# Trích xuất các comment giải thích (why) từ các hàm tXX_Y trong seed_violation_variants.py
def load_variant_comments() -> dict[tuple[int, int], tuple[int, str, str]]:
    path = ROOT / "scripts" / "seed_violation_variants.py"
    content = path.read_text(encoding="utf-8")
    # def t(\d{2})_(\d)\(c\):\s*#\s*r(\d+)\s+([SCI]):\s*(.+)
    pattern = r"def t(\d{2})_(\d)\(c\):\s*#\s*r(\d+)\s+([SCI]):\s*(.+)"
    matches = re.findall(pattern, content)
    res = {}
    for no_str, var_str, ref_str, lab_str, why_str in matches:
        res[(int(no_str), int(var_str))] = (int(ref_str), lab_str, why_str.strip())
    return res


def build_all_gold_labels(db_path: Path, catalog_path: Path) -> list[dict]:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    con = sqlite3.connect(db_path)

    # 1. 20 case của DEMO_D102 (Biến thể gốc)
    d102_cases = {
        r[0]: (r[1], r[2])
        for r in con.execute(
            "SELECT violation_type, case_id, trip_id FROM cases WHERE driver_ref='DEMO_D102' AND violation_type IS NOT NULL"
        )
    }
    all_rows = []

    for code, (ref, refs, labels) in L102.LABELS.items():
        reasons = catalog[code]["reasons"]
        case_id, trip = d102_cases[code]
        lab, why = labels[ref - 1]
        all_rows.append({
            "case_id": case_id,
            "case_version": 1,
            "label": FULL[lab],
            "reasons": [why],
            "evidence_refs": [r.format(trip=trip) for r in refs],
            "applicable_clause_ids": [],
            "missing_information": [why] if lab == "I" else [],
            "annotator_ref": "DEMO_MENTOR",
            "rubric_version": "DEMO_1.0",
            "synthetic": True,
            "reference_reason_id": reasons[ref - 1]["id"],
            "reference_reason": reasons[ref - 1]["label"],
            "reason_labels": {r["id"]: {"label": FULL[l], "why": w} for r, (l, w) in zip(reasons, labels)},
        })

    # 2. 80 case của DEMO_D103..DEMO_D106 (Biến thể 1..4)
    comments = load_variant_comments()
    codes = list(catalog.keys())

    for v_idx in range(1, 5):
        driver = f"DEMO_D10{2 + v_idx}"
        cur_cases = {
            r[0]: (r[1], r[2])
            for r in con.execute(
                f"SELECT violation_type, case_id, trip_id FROM cases WHERE driver_ref='{driver}' AND violation_type IS NOT NULL"
            )
        }
        for code_num, code in enumerate(codes, 1):
            reasons = catalog[code]["reasons"]
            case_id, trip = cur_cases[code]
            ref_idx, lab = FOCUS[code][v_idx - 1]
            extracted = comments.get((code_num, v_idx))
            if extracted:
                _, _, why = extracted
            else:
                why = f"Đánh giá theo biến thể {v_idx} cho {reasons[ref_idx - 1]['label']}"

            # Xây dựng reason_labels cho tất cả lý do trong catalog
            rl = {}
            for idx_r, r in enumerate(reasons, 1):
                if idx_r == ref_idx:
                    rl[r["id"]] = {"label": FULL[lab], "why": why}
                else:
                    # Các lý do khác mặc định INSUFFICIENT_EVIDENCE
                    rl[r["id"]] = {
                        "label": "INSUFFICIENT_EVIDENCE",
                        "why": f"Không có thông tin xác minh cho lý do: {r['label']}",
                    }

            # Xác định evidence_refs từ tables của catalog
            target_tables = reasons[ref_idx - 1].get("tables", [])
            ev_refs = [f"{t}:{trip}" for t in target_tables[:3]]

            all_rows.append({
                "case_id": case_id,
                "case_version": 1,
                "label": FULL[lab],
                "reasons": [why],
                "evidence_refs": ev_refs,
                "applicable_clause_ids": [],
                "missing_information": [why] if lab == "I" else [],
                "annotator_ref": "DEMO_MENTOR",
                "rubric_version": "DEMO_1.0",
                "synthetic": True,
                "reference_reason_id": reasons[ref_idx - 1]["id"],
                "reference_reason": reasons[ref_idx - 1]["label"],
                "reason_labels": rl,
            })

    return all_rows


def export_js(rows: list[dict], js_path: Path) -> None:
    """Xuất danh sách golden labels sang file JavaScript hỗ trợ cả CommonJS và ES Module."""
    formatted_json = json.dumps(rows, ensure_ascii=False, indent=2)
    content = f"""/**
 * Golden labels cho các ca kiểm thử trong hệ thống agent giải trình.
 * Bao gồm 100 case bắt đầu từ TEST_C26111809440601 (5 driver DEMO_D102..D106 x 20 vi phạm)
 * kèm toàn bộ các case demo cơ sở.
 *
 * File được sinh tự động bởi scripts/label_all_cases.py.
 */

export const goldenLabels = {formatted_json};

// Hỗ trợ CommonJS (require)
if (typeof module !== 'undefined' && module.exports) {{
  module.exports = goldenLabels;
  module.exports.goldenLabels = goldenLabels;
}}

export default goldenLabels;
"""
    js_path.write_text(content, encoding="utf-8")


def main():
    settings = get_settings()
    data_dir = settings.data_dir if settings.data_dir.is_absolute() else ROOT / settings.data_dir
    db_path = ROOT / "data" / "test.db"
    catalog_path = ROOT / "backend" / "violation_catalog.json"

    # Lấy nhãn cho 100 case
    test_100_rows = build_all_gold_labels(db_path, catalog_path)
    assert len(test_100_rows) == 100, f"Mong đợi 100 case, nhưng được {len(test_100_rows)}"

    # Đọc lại các case DEMO cũ (DEMO_C101..DEMO_C114, TEST_C26111607275201)
    gold_jsonl_path = data_dir / "gold_labels.jsonl"
    existing = []
    if gold_jsonl_path.exists():
        existing = [
            json.loads(line)
            for line in gold_jsonl_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    demo_rows = [r for r in existing if not r["case_id"].startswith("TEST_C261118094406") and not r["case_id"].startswith("TEST_C261119095")]
    all_final_rows = demo_rows + test_100_rows

    # Ghi file jsonl
    gold_jsonl_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in all_final_rows),
        encoding="utf-8",
    )
    print(f"Đã ghi {len(all_final_rows)} ca vào: {gold_jsonl_path}")

    # Ghi file JS theo yêu cầu: data/test/golden_labes.js
    golden_labes_js = data_dir / "golden_labes.js"
    export_js(all_final_rows, golden_labes_js)
    print(f"Đã ghi {len(all_final_rows)} ca vào: {golden_labes_js}")

    # Ghi thêm file alias chuẩn: data/test/gold_labels.js
    gold_labels_js = data_dir / "gold_labels.js"
    export_js(all_final_rows, gold_labels_js)
    print(f"Đã ghi {len(all_final_rows)} ca vào: {gold_labels_js}")

    # In thống kê
    from collections import Counter
    labels_100 = Counter(r["label"] for r in test_100_rows)
    print("Phân bố 100 case kiểm thử:", dict(labels_100))


if __name__ == "__main__":
    main()
