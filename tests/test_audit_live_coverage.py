import unittest
from datetime import datetime, timedelta, timezone

from audit_live_coverage import coverage_summary, split_windows


class LiveCoverageTests(unittest.TestCase):
    def snapshots(self, minutes):
        start = datetime(2026, 12, 17, 20, tzinfo=timezone.utc)
        return [
            (start + timedelta(minutes=minute), {"A": 0, "B": "999"})
            for minute in minutes
        ]

    def test_splits_only_after_strictly_over_180_seconds(self):
        rows = self.snapshots([0, 3, 6, 10])
        self.assertEqual([len(window) for window in split_windows(rows)], [3, 1])
        report = coverage_summary(rows)
        self.assertEqual(report["snapshot_count"], 4)
        self.assertEqual(report["report_count"], 8)
        self.assertEqual(report["numeric_report_count"], 4)
        self.assertEqual(report["gap_count_over_180_seconds"], 1)
        self.assertEqual(report["maximum_gap_seconds"], 240)
        self.assertEqual(report["window_snapshot_counts"], [3, 1])

    def test_empty_and_duplicate_timestamps_are_rejected(self):
        with self.assertRaises(ValueError):
            coverage_summary([])
        rows = self.snapshots([0, 0])
        with self.assertRaises(ValueError):
            coverage_summary(rows)


if __name__ == "__main__":
    unittest.main()
