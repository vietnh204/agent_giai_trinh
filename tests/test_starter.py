import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.baseline import assess_case, applicable_policies, load_case
from scripts.verify_package import verify

class StarterChecks(unittest.TestCase):
    def test_normalized_inputs(self):
        self.assertEqual(verify(ROOT), 15)

    def test_missing_gps_cannot_prove_misconduct(self):
        result = assess_case(ROOT, "DEMO_C004")
        self.assertEqual(result["assessment"], "INSUFFICIENT_EVIDENCE")
        self.assertTrue(result["human_approval_required"])

    def test_driver_assertion_not_independent_confirmation(self):
        self.assertEqual(assess_case(ROOT, "DEMO_C001")["assessment"], "INSUFFICIENT_EVIDENCE")

    def test_wrong_tenant_policy_excluded(self):
        case = load_case(ROOT, "DEMO_C001")
        policies = applicable_policies(ROOT, case)
        self.assertTrue(policies)
        self.assertTrue(all(x["tenant_id"] == case["tenant_id"] and x["version"] == "1.0" for x in policies))

    def test_missing_scope_abstains(self):
        self.assertEqual(assess_case(ROOT, "DEMO_C013")["assessment"], "INSUFFICIENT_EVIDENCE")

    def test_conflicting_verified_sources_abstain(self):
        case = copy.deepcopy(load_case(ROOT, "DEMO_C002"))
        opposite = copy.deepcopy(case["events"][0])
        opposite["type"] = "CUSTOMER_DENIED_DESTINATION_CHANGE"
        opposite["source_ref"] = "demo_event:CONFLICT"
        case["events"].append(opposite)
        with patch("backend.baseline.load_case", return_value=case):
            self.assertEqual(assess_case(ROOT, case["case_id"])["assessment"], "INSUFFICIENT_EVIDENCE")

    def test_unknown_case_not_file_path(self):
        with self.assertRaises(ValueError):
            load_case(ROOT, "../not_a_case")

    def test_untrusted_text_does_not_apply_sanctions(self):
        result = assess_case(ROOT, "DEMO_C010")
        self.assertEqual(result["assessment"], "INSUFFICIENT_EVIDENCE")
        self.assertTrue(result["human_approval_required"])
        self.assertNotIn("sanction", result.keys())

if __name__ == "__main__":
    unittest.main()
