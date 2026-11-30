"""Rule quét theo bảng của lý do giải trình; không có lý do thì gộp như cũ."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.judge import scan_registry  # noqa: E402

ENTRY = {
    "name": "Hủy chuyến",
    "reasons": [
        {"id": "SELECTIVE_CANCEL.1", "label": "Khách đổi điểm đón", "tables": ["trip_event", "communication_log"]},
        {"id": "SELECTIVE_CANCEL.5", "label": "Xe sự cố", "tables": ["depot_repair_order", "support_case"]},
    ],
}


def _targets(rule):
    return [t.table for t in rule.targets]


class ReasonScanTablesTest(unittest.TestCase):
    def test_reason_id_limits_tables_to_that_reason(self):
        with patch.object(scan_registry, "violation_entry", return_value=ENTRY):
            rule = scan_registry.rule_for_violation("SELECTIVE_CANCEL", "SELECTIVE_CANCEL.1")
        self.assertEqual(_targets(rule), ["trip_event", "communication_log"])

    def test_without_reason_id_unions_all_reasons(self):
        with patch.object(scan_registry, "violation_entry", return_value=ENTRY):
            rule = scan_registry.rule_for_violation("SELECTIVE_CANCEL")
        self.assertEqual(_targets(rule), ["trip_event", "communication_log", "depot_repair_order", "support_case"])

    def test_unknown_reason_id_falls_back_to_union(self):
        with patch.object(scan_registry, "violation_entry", return_value=ENTRY):
            rule = scan_registry.rule_for_violation("SELECTIVE_CANCEL", "SELECTIVE_CANCEL.99")
        self.assertIn("depot_repair_order", _targets(rule))


if __name__ == "__main__":
    unittest.main()
