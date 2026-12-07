import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.database.repository import _validate_slot_times


class DatabaseRepositoryTests(unittest.TestCase):
    def test_slots_require_timezone(self):
        aware = datetime(2026, 12, 6, 11, tzinfo=ZoneInfo("Asia/Tehran"))
        with self.assertRaises(ValueError):
            _validate_slot_times(aware.replace(tzinfo=None), aware)
        with self.assertRaises(ValueError):
            _validate_slot_times(aware, aware)

    def test_slots_require_at_least_two_hours_but_may_be_extended(self):
        start = datetime(2026, 12, 6, 11, tzinfo=ZoneInfo("Asia/Tehran"))
        _validate_slot_times(start, start + timedelta(hours=2))
        _validate_slot_times(start, start + timedelta(hours=6))
        with self.assertRaisesRegex(ValueError, "at least 2 hours"):
            _validate_slot_times(start, start + timedelta(minutes=119))

    def test_slots_must_stay_inside_tehran_clinic_hours(self):
        timezone = ZoneInfo("Asia/Tehran")
        with self.assertRaisesRegex(ValueError, "11:00–19:00"):
            _validate_slot_times(
                datetime(2026, 12, 6, 10, 59, tzinfo=timezone),
                datetime(2026, 12, 6, 13, tzinfo=timezone),
            )
        with self.assertRaisesRegex(ValueError, "11:00–19:00"):
            _validate_slot_times(
                datetime(2026, 12, 6, 17, tzinfo=timezone),
                datetime(2026, 12, 6, 19, 1, tzinfo=timezone),
            )


if __name__ == "__main__":
    unittest.main()
