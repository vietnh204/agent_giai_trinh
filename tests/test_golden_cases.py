"""Kiểm thử toàn bộ các golden cases (gold_labels.jsonl) với backend assessor.

Chạy:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python -m pytest tests/test_golden_cases.py -v

Hoặc:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python tests/test_golden_cases.py
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.baseline import assess_case, load_case  # noqa: E402
from scripts.verify_package import data_dir, read_jsonl  # noqa: E402


class GoldenCaseChecks(unittest.TestCase):
    """Đối chiếu assessment của backend với gold_labels.jsonl cho tất cả 15 ca."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = data_dir(ROOT)
        cls.gold = {row["case_id"]: row for row in read_jsonl(cls.data / "gold_labels.jsonl")}
        cls.case_ids = sorted(cls.gold.keys())

    def test_all_golden_cases_have_assessment(self):
        """Mọi ca trong gold_labels.jsonl phải có thể chạy qua assess_case và ra label."""
        for case_id in self.case_ids:
            with self.subTest(case=case_id):
                result = assess_case(ROOT, case_id)
                self.assertIn("assessment", result)
                self.assertIn(result["assessment"], {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"})

    def test_all_golden_labels_match(self):
        """Mọi ca phải dự đoán đúng label so với gold_labels.jsonl."""
        mismatches = []
        for case_id in self.case_ids:
            result = assess_case(ROOT, case_id)
            predicted = result["assessment"]
            expected = self.gold[case_id]["label"]
            if predicted != expected:
                mismatches.append(
                    f"{case_id}: expected={expected}, predicted={predicted}"
                )

        self.assertEqual(
            len(mismatches),
            0,
            f"Co {len(mismatches)} ca khop nhan:\n" + "\n".join(mismatches),
        )

    def test_case_count_matches_gold(self):
        """So luong ca trong assess_case phai bang so luong ca trong gold_labels."""
        assessed = {assess_case(ROOT, cid)["case_id"] for cid in self.case_ids}
        self.assertEqual(set(assessed), set(self.gold.keys()))

    def test_all_labels_are_valid(self):
        """Mọi label dự đoán phải nằm trong 3 nhãn cho phép."""
        valid = {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}
        for case_id in self.case_ids:
            with self.subTest(case=case_id):
                result = assess_case(ROOT, case_id)
                self.assertIn(result["assessment"], valid)

    def test_golden_case_distribution(self):
        """Kiem tra phan bo nhan trong gold_labels duoc duong dan."""
        labels = [row["label"] for row in self.gold.values()]
        from collections import Counter

        counter = Counter(labels)
        # Mong doi: 5 SUPPORTED, 5 CONTRADICTED, 5 INSUFFICIENT_EVIDENCE
        self.assertEqual(counter.get("SUPPORTED", 0), 5)
        self.assertEqual(counter.get("CONTRADICTED", 0), 5)
        self.assertEqual(counter.get("INSUFFICIENT_EVIDENCE", 0), 5)


if __name__ == "__main__":
    unittest.main()
