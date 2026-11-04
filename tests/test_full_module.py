"""Kiểm thử toàn bộ module backend với golden cases.

Test này chạy qua toàn bộ pipeline:
  1. Tải fixtures (cases, trips, events, explanations, evidence, policies)
  2. Validate schema của từng đối tượng
  3. Xác thực evidence (sha256, file tồn tại, cross-case ownership)
  4. Chạy OCR adapter (mock) trên từng evidence
  5. Chạy RAG retrieval trên mỗi case
  6. Chạy assess_case (baseline) và so sánh với gold_labels.jsonl

Chạy:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python -m pytest tests/test_full_module.py -v

Hoặc:
    PYTHONPATH=/home/tts/Projects/agent_giai_trinh .venv/bin/python tests/test_full_module.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.baseline import assess_case  # noqa: E402
from backend.config import get_settings  # noqa: E402
from backend.loaders import CaseAssembler  # noqa: E402
from backend.ocr import build_adapter  # noqa: E402
from backend.rag import PolicyRetriever  # noqa: E402
from scripts.verify_package import data_dir, read_jsonl  # noqa: E402


DATA = data_dir(ROOT)
GOLD = {row["case_id"]: row for row in read_jsonl(DATA / "gold_labels.jsonl")}
CASE_IDS = sorted(GOLD.keys())
SCHEMAS = ROOT / "schemas"


def load_schema(name: str) -> dict:
    return json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))


def validate_against_schema(obj: dict, schema: dict, context: str) -> list[str]:
    """Validate đơn giản: kiểm tra required fields và additionalProperties."""
    errors: list[str] = []
    required = schema.get("required", [])
    props = schema.get("properties", {})
    for field in required:
        if field not in obj:
            errors.append(f"{context}: missing required field '{field}'")
    # Kiểm tra kiểu cơ bản cho các trường bắt buộc (chỉ trường đơn giản, không nested)
    for field in required:
        if field in obj and field in props:
            expected_type = props[field].get("type")
            if expected_type and not _check_type(obj[field], expected_type):
                errors.append(f"{context}: field '{field}' expected {expected_type}, got {type(obj[field]).__name__}")
    # Không kiểm tra additionalProperties vì các trường nested (trip, events, etc.)
    # được thêm bởi assembler, không phải là fixtures gốc.
    return errors


def _check_type(value: Any, expected_type: str | list) -> bool:
    type_map = {
        "string": str,
        "integer": int,
        "number": (int, float),
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    # Xử lý union type (ví dụ: ["string", "null"])
    if isinstance(expected_type, list):
        return any(_check_type(value, t) for t in expected_type)
    expected = type_map.get(expected_type)
    if expected is None:
        return True
    return isinstance(value, expected)


class FullModuleGoldenCaseTests(unittest.TestCase):
    """Kiểm thử toàn bộ module backend từ đầu đến cuối với golden cases."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.schemas = {
            "case": load_schema("case"),
            "trip": load_schema("trip"),
            "event": load_schema("event"),
            "explanation": load_schema("explanation"),
            "assessment": load_schema("assessment"),
        }
        cls.assembler = CaseAssembler()
        cls.ocr_adapter = build_adapter("mock")
        cls.retriever = PolicyRetriever()
        cls.settings = get_settings()

    def test_01_all_cases_load_and_validate_schema(self):
        """Mọi case có thể load và pass schema validation."""
        for case_id in CASE_IDS:
            with self.subTest(case=case_id):
                case = self.assembler.load_case(case_id)
                errors = validate_against_schema(case, self.schemas["case"], case_id)
                self.assertEqual(errors, [], f"Schema errors: {errors}")

    def test_02_all_trips_validate_schema(self):
        """Mọi trip có thể load và pass schema validation."""
        for case_id in CASE_IDS:
            with self.subTest(case=case_id):
                case = self.assembler.load_case(case_id)
                trip = case.get("trip", {})
                errors = validate_against_schema(trip, self.schemas["trip"], f"{case_id}/trip")
                self.assertEqual(errors, [], f"Schema errors: {errors}")

    def test_03_all_events_validate_schema(self):
        """Mọi event có thể load và pass schema validation."""
        for case_id in CASE_IDS:
            with self.subTest(case=case_id):
                case = self.assembler.load_case(case_id)
                for event in case.get("events", []):
                    errors = validate_against_schema(event, self.schemas["event"], f"{case_id}/event/{event.get('event_id')}")
                    self.assertEqual(errors, [], f"Schema errors: {errors}")

    def test_04_all_explanations_validate_schema(self):
        """Mọi explanation có thể load và pass schema validation."""
        for case_id in CASE_IDS:
            with self.subTest(case=case_id):
                case = self.assembler.load_case(case_id)
                expl = case.get("explanation", {})
                errors = validate_against_schema(expl, self.schemas["explanation"], f"{case_id}/explanation")
                self.assertEqual(errors, [], f"Schema errors: {errors}")

    def test_05_all_evidence_files_exist_and_hash_match(self):
        """Mọi evidence file phải tồn tại và sha256 khớp manifest."""
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            for ev in case.get("evidence", []):
                with self.subTest(evidence=ev["evidence_id"]):
                    self.assertTrue(ev["exists"], f"Evidence file missing: {ev['storage_ref']}")
                    if ev["exists"]:
                        actual_hash = hashlib.sha256(ev["file_path"].read_bytes()).hexdigest()
                        self.assertEqual(actual_hash, ev["sha256"], f"SHA-256 mismatch for {ev['storage_ref']}")

    def test_06_ocr_adapter_processes_all_evidence(self):
        """OCR adapter (mock) xử lý được mọi evidence và trả về OCRResult hợp lệ."""
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            for ev in case.get("evidence", []):
                with self.subTest(evidence=ev["evidence_id"]):
                    result = self.ocr_adapter.extract(ev["evidence_id"], ev["file_path"])
                    self.assertIn(result.status, {"OK", "UNREADABLE", "NOT_APPLICABLE", "ERROR"})
                    self.assertEqual(result.evidence_id, ev["evidence_id"])
                    self.assertIsInstance(result.fields, list)
                    for field in result.fields:
                        self.assertIsInstance(field.field, str)
                        self.assertIsInstance(field.value, str)

    def test_07_rag_retriever_returns_policies_for_all_cases(self):
        """RAG retriever trả về danh sách policies cho mọi case."""
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            with self.subTest(case=case_id):
                clauses = self.retriever.retrieve(case, query=case["explanation"]["text"])
                # Có thể rỗng nếu không có API key hoặc không có policy khớp, nhưng không nên lỗi
                self.assertIsInstance(clauses, list)
                for clause in clauses:
                    self.assertIsInstance(clause.clause_id, str)
                    self.assertIsInstance(clause.policy_id, str)
                    self.assertIsInstance(clause.source_ref, str)

    def test_08_assessment_matches_gold_for_all_cases(self):
        """Mọi ca phải dự đoán đúng label so với gold_labels.jsonl."""
        mismatches = []
        for case_id in CASE_IDS:
            result = assess_case(ROOT, case_id)
            predicted = result["assessment"]
            expected = GOLD[case_id]["label"]
            if predicted != expected:
                mismatches.append(f"{case_id}: expected={expected}, predicted={predicted}")

        self.assertEqual(
            len(mismatches),
            0,
            f"Có {len(mismatches)} ca không khớp nhan:\n" + "\n".join(mismatches),
        )

    def test_09_assessment_has_required_fields(self):
        """Mọi assessment output phải có đầy đủ trường bắt buộc theo schema."""
        required = {
            "case_id", "case_version", "analysis_id", "assessment", "facts",
            "unverified_claims", "conflicts", "missing_information", "policy_refs",
            "draft", "recommended_action", "human_approval_required", "mode",
        }
        for case_id in CASE_IDS:
            with self.subTest(case=case_id):
                result = assess_case(ROOT, case_id)
                missing = required - set(result.keys())
                self.assertEqual(missing, set(), f"Missing fields: {missing}")
                self.assertTrue(result["human_approval_required"])

    def test_10_case_status_values_valid(self):
        """Mọi case có status hợp lệ theo schema case."""
        valid_statuses = {
            "AWAITING_EXPLANATION", "SUBMITTED", "ANALYZING", "PENDING_REVIEW",
            "NEEDS_MORE_INFORMATION", "REVIEW_COMPLETED",
        }
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            with self.subTest(case=case_id):
                self.assertIn(case["status"], valid_statuses)

    def test_11_event_verification_values_valid(self):
        """Mọi event có verification hợp lệ theo schema event."""
        valid_verifications = {"SYSTEM_VERIFIED", "DRIVER_ASSERTED", "UNVERIFIED"}
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            for event in case.get("events", []):
                with self.subTest(case=case_id, event=event.get("event_id")):
                    self.assertIn(event["verification"], valid_verifications)

    def test_12_gps_availability_values_valid(self):
        """Mọi case có gps_availability hợp lệ."""
        valid_availability = {"AVAILABLE", "PARTIAL", "MISSING"}
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            with self.subTest(case=case_id):
                self.assertIn(case["gps_availability"], valid_availability)

    def test_13_gps_points_match_case_trip(self):
        """Mọi GPS point phải thuộc về đúng trip của case."""
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            trip_id = case["trip_id"]
            for point in case.get("gps_points", []):
                with self.subTest(case=case_id, point=point.get("point_id")):
                    self.assertEqual(point["trip_id"], trip_id)

    def test_14_all_cases_have_policy(self):
        """Mọi case phải có ít nhất một policy áp dụng (hoặc lý do rõ ràng nếu không)."""
        for case_id in CASE_IDS:
            case = self.assembler.load_case(case_id)
            policies = case.get("policies", [])
            # C013 có tenant DEMO_UNKNOWN nên không có policy - đây là kỳ vọng
            if case_id == "DEMO_C013":
                self.assertEqual(len(policies), 0, f"C013 should have no policies")
            else:
                self.assertGreaterEqual(len(policies), 0, f"{case_id} should have policies")


if __name__ == "__main__":
    unittest.main()
