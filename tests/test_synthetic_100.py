"""Tests for the synthetic_100 dataset through the backend pipeline.

Covers:
- All 100 cases load via backend.load_case / assess_case with data_dir_name="synthetic_100"
- Depot claim validation: every ``depot:`` source_ref resolves to depot.jsonl
- Depot contradiction detection (claimed + not_detected → CONTRADICTED)
- Depot confirmation → SUPPORTED when GPS available
- Schema conformance for all fixture files
- Cross-reference integrity (case → trip → events → explanation → evidence)
- Evidence file hashes match manifest
- Gold labels exist for every case; case_splits partition all cases
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.baseline import assess_case, load_case  # noqa: E402


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


DATA100 = ROOT / "data" / "synthetic_100"


class Synthetic100DepotChecks(unittest.TestCase):
    """Depot GPS claim validation through the backend."""

    @classmethod
    def setUpClass(cls):
        cls.depots = {d["depot_id"]: d for d in read_jsonl(DATA100 / "depot.jsonl")}
        cls.events = read_jsonl(DATA100 / "events.jsonl")
        cls.cases = read_jsonl(DATA100 / "cases.jsonl")
        cls.golds = {g["case_id"]: g for g in read_jsonl(DATA100 / "gold_labels.jsonl")}
        cls.case_ids = {c["case_id"] for c in cls.cases}

    def test_depot_count(self):
        """At least 20 depot records across Vietnamese cities."""
        self.assertGreaterEqual(len(self.depots), 20)

    def test_depot_records_have_valid_coordinates(self):
        """Every depot has lat/lon within Vietnam bounds."""
        for depot_id, d in self.depots.items():
            with self.subTest(depot=depot_id):
                self.assertIsInstance(d["lat"], (int, float))
                self.assertIsInstance(d["lon"], (int, float))
                self.assertGreaterEqual(d["lat"], 8.0)
                self.assertLessEqual(d["lat"], 24.0)
                self.assertGreaterEqual(d["lon"], 102.0)
                self.assertLessEqual(d["lon"], 110.0)
                self.assertIn(d["operational_status"], ("ACTIVE", "MAINTENANCE"))

    def test_all_depot_event_refs_resolve(self):
        """Every event with source_ref starting with 'depot:' references a valid depot."""
        depot_events = [e for e in self.events if e.get("source_ref", "").startswith("depot:")]
        self.assertGreater(len(depot_events), 0, "No depot events found")
        for e in depot_events:
            with self.subTest(event=e["event_id"]):
                depot_id = e["source_ref"].split(":", 1)[1]
                self.assertIn(depot_id, self.depots,
                              f"Event {e['event_id']} references unknown depot {depot_id}")

    def test_depot_contradiction_detected(self):
        """Cases where driver claims a depot visit but system did not detect it → CONTRADICTED."""
        for case_id in ("DEMO_C003", "DEMO_C083"):
            with self.subTest(case=case_id):
                result = assess_case(ROOT, case_id, data_dir_name="synthetic_100")
                self.assertEqual(result["assessment"], "CONTRADICTED",
                                 f"{case_id} should be CONTRADICTED, got {result['assessment']}")
                self.assertTrue(any("depot" in cf["text"].lower() for cf in result["conflicts"]),
                                f"{case_id} should have a depot-related conflict")

    def test_depot_confirmation_supported(self):
        """Cases with a system-verified depot visit and GPS → SUPPORTED."""
        for case_id in ("DEMO_C035", "DEMO_C067"):
            with self.subTest(case=case_id):
                result = assess_case(ROOT, case_id, data_dir_name="synthetic_100")
                self.assertEqual(result["assessment"], "SUPPORTED",
                                 f"{case_id} should be SUPPORTED, got {result['assessment']}")
                self.assertTrue(any("depot visit" in f["text"].lower() for f in result["facts"]),
                                f"{case_id} should have a depot visit fact")

    def test_all_cases_load_and_assess(self):
        """Every synthetic_100 case can be loaded and assessed without errors."""
        for case_id in sorted(self.case_ids):
            with self.subTest(case=case_id):
                case = load_case(ROOT, case_id, data_dir_name="synthetic_100")
                self.assertEqual(case["case_id"], case_id)
                self.assertIsNotNone(case["trip"])
                self.assertEqual(case["trip"]["driver_ref"], case["driver_ref"])
                result = assess_case(ROOT, case_id, data_dir_name="synthetic_100")
                self.assertIn(result["assessment"], {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"})
                self.assertTrue(result["human_approval_required"])

    def test_all_gold_labels_present(self):
        """Gold labels exist for every case."""
        self.assertEqual(self.case_ids, set(self.golds.keys()))
        for case_id, g in self.golds.items():
            with self.subTest(case=case_id):
                self.assertIn(g["label"], {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"})
                self.assertIsInstance(g["reasons"], list)
                self.assertIsInstance(g["evidence_refs"], list)
                self.assertIsInstance(g["applicable_clause_ids"], list)
                self.assertIsInstance(g["missing_information"], list)

    def test_case_splits_partition(self):
        """case_splits.json partitions all 100 case IDs exactly once."""
        splits = json.loads((DATA100 / "case_splits.json").read_text(encoding="utf-8"))
        all_split = [x for vals in splits.values() for x in vals]
        self.assertEqual(len(all_split), len(set(all_split)), "Duplicate case IDs in splits")
        self.assertEqual(set(all_split), self.case_ids, "Splits do not match case set")
        self.assertGreaterEqual(len(splits["development"]), 50)
        self.assertGreaterEqual(len(splits["validation"]), 10)
        self.assertGreaterEqual(len(splits["test"]), 10)

    def test_evidence_integrity(self):
        """Every evidence file exists and its SHA-256 matches the manifest."""
        manifest = read_jsonl(DATA100 / "evidence" / "manifest.jsonl")
        ocr = read_jsonl(DATA100 / "evidence" / "expected_ocr.jsonl")
        ocr_ids = {o["evidence_id"] for o in ocr}
        for m in manifest:
            if m.get("synthetic") is False:  # driver uploads share this folder and have no OCR fixture
                continue
            with self.subTest(evidence=m["evidence_id"]):
                fpath = DATA100 / "evidence" / m["storage_ref"]
                self.assertTrue(fpath.is_file(), f"Missing evidence file: {m['storage_ref']}")
                data = fpath.read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), m["sha256"],
                                 f"SHA-256 mismatch for {m['evidence_id']}")
                self.assertEqual(m["size_bytes"], len(data),
                                 f"Size mismatch for {m['evidence_id']}")
                self.assertIn(m["evidence_id"], ocr_ids,
                              f"No OCR entry for {m['evidence_id']}")

    def test_cross_references(self):
        """Case→trip→events→explanation→evidence links are consistent."""
        trips = {t["trip_id"]: t for t in read_jsonl(DATA100 / "trips.jsonl")}
        explanations = {e["case_id"]: e for e in read_jsonl(DATA100 / "explanations.jsonl")}
        manifest = {m["evidence_id"]: m for m in read_jsonl(DATA100 / "evidence" / "manifest.jsonl")}
        for c in self.cases:
            with self.subTest(case=c["case_id"]):
                # Case → trip
                self.assertIn(c["trip_id"], trips, f"Case {c['case_id']} references unknown trip")
                self.assertEqual(trips[c["trip_id"]]["driver_ref"], c["driver_ref"])
                # Case → explanation
                self.assertIn(c["case_id"], explanations, f"Case {c['case_id']} has no explanation")
                expl = explanations[c["case_id"]]
                self.assertEqual(expl["case_id"], c["case_id"])
                self.assertLessEqual(len(expl["evidence_ids"]), 5)
                self.assertEqual(len(expl["evidence_ids"]), len(set(expl["evidence_ids"])))
                # Explanation → evidence (same case)
                for eid in expl["evidence_ids"]:
                    self.assertIn(eid, manifest, f"Evidence {eid} not in manifest")
                    self.assertEqual(manifest[eid]["case_id"], c["case_id"],
                                     f"Evidence {eid} belongs to another case")

    def test_all_depot_cases_have_depot_events(self):
        """Cases flagged for depot visits have corresponding depot events."""
        depot_cases = [c for c in self.cases if "ghép kho/xuất kho" in c["flag_reason"]]
        depot_event_case_ids = {
            e["case_id"] for e in self.events
            if e.get("source_ref", "").startswith("depot:")
        }
        for c in depot_cases:
            with self.subTest(case=c["case_id"]):
                self.assertIn(c["case_id"], depot_event_case_ids,
                              f"Depot case {c['case_id']} has no depot event")


if __name__ == "__main__":
    unittest.main()
