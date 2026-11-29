"""Offline tests for checkin.py's schedule and report (no Discord connection)."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import checkin as ck  # noqa: E402

UTC = dt.timezone.utc


class Schedule(unittest.TestCase):
    def test_first_sunday_evening_uk(self):
        self.assertEqual(ck.due_month(dt.datetime(2026, 12, 6, 19, 5, tzinfo=UTC)), "2026-12")  # 19:05 UK (GMT)
        self.assertIsNone(ck.due_month(dt.datetime(2026, 12, 6, 18, 55, tzinfo=UTC)))         # too early
        self.assertIsNone(ck.due_month(dt.datetime(2026, 12, 13, 20, 0, tzinfo=UTC)))         # second Sunday
        self.assertIsNone(ck.due_month(dt.datetime(2026, 12, 5, 20, 0, tzinfo=UTC)))          # Saturday

    def test_summer_time(self):
        # 7 June 2026 is the first Sunday; 19:00 BST = 18:00 UTC
        self.assertEqual(ck.due_month(dt.datetime(2026, 6, 7, 18, 0, tzinfo=UTC)), "2026-06")
        self.assertIsNone(ck.due_month(dt.datetime(2026, 6, 7, 17, 59, tzinfo=UTC)))


class Report(unittest.TestCase):
    def test_sort_out_and_missed_twice(self):
        st = {"checks": {
            "1": {"n": 1, "eligible": [1, 2, 3], "in": [1], "closed": True},
            "2": {"n": 2, "eligible": [1, 2, 3, 4], "in": [1, 3]},
        }}
        done, missed, twice = ck.sort_out(st, st["checks"]["2"])
        self.assertEqual(done, [1, 3])
        self.assertEqual(missed, [2, 4])
        self.assertEqual(twice, [2])  # 4 is new, 3 checked in this time

    def test_first_check_has_no_twice(self):
        st = {"checks": {"1": {"n": 1, "eligible": [1, 2], "in": []}}}
        self.assertEqual(ck.sort_out(st, st["checks"]["1"])[2], [])

    def test_card_counts_only_eligible(self):
        c = {"n": 1, "opened": 1_800_000_000, "eligible": [1, 2], "in": [1, 99]}
        self.assertIn("**1/2**", ck.card(c).description)
        self.assertIn("closed", ck.card(dict(c, closed=True)).description)
        self.assertEqual(ck.bar(17, 35), "▰" * 6 + "▱" * 6)

    def test_off_by_default(self):
        import os
        os.environ.pop("CHECKINS", None)
        self.assertFalse(ck.enabled())


if __name__ == "__main__":
    unittest.main()
