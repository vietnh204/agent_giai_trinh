"""Event từ DB có thể có source_ref = NULL; assess_case không được crash."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.baseline import assess_case, load_case  # noqa: E402


class NullSourceRefTest(unittest.TestCase):
    def test_event_with_null_source_ref_does_not_crash(self):
        case = load_case(ROOT, "DEMO_C001")
        case["events"].append({
            "event_id": "NULL_SRC_1", "case_id": case["case_id"], "trip_id": case["trip_id"],
            "type": "CANCEL", "verification": "SYSTEM_VERIFIED", "source_ref": None,
        })
        result = assess_case(ROOT, case=case)
        self.assertIn(result["assessment"], {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"})
        refs = [r for k in ("facts", "notes") for f in result.get(k, []) for r in f["source_refs"]]
        self.assertNotIn(None, refs)  # api._facts_from_scan gọi r.startswith() trên từng ref
        self.assertIn("trip_event:NULL_SRC_1", refs)


if __name__ == "__main__":
    unittest.main()
