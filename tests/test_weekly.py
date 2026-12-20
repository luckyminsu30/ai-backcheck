import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import weekly  # noqa: E402


class WeeklyTest(unittest.TestCase):
    def test_rests_on_sunday_and_after_hackathon_limits(self):
        self.assertIsNone(weekly.rest_reason(datetime(2026, 12, 28, 9, tzinfo=weekly.KST)))  # 월
        self.assertIn("일요일", weekly.rest_reason(datetime(2026, 12, 27, 9, tzinfo=weekly.KST)))
        self.assertIn("해커톤", weekly.rest_reason(datetime(2027, 1, 20, 9, tzinfo=weekly.KST)))
        self.assertIsNone(weekly.rest_reason(datetime(2027, 1, 19, 9, tzinfo=weekly.KST)))

    def test_new_week_only_when_later(self):
        self.assertTrue(weekly.is_new("2026-12-20", "2026-12-27"))
        self.assertTrue(weekly.is_new(None, "2026-12-20"))
        self.assertFalse(weekly.is_new("2026-12-20", "2026-12-20"))
        self.assertFalse(weekly.is_new("2026-12-20", None))


if __name__ == "__main__":
    unittest.main()
