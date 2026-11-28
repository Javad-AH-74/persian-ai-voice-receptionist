import unittest
from datetime import datetime, timedelta, timezone

from src.database.repository import _validate_slot_times


class DatabaseRepositoryTests(unittest.TestCase):
    def test_slots_require_timezone_and_positive_duration(self):
        aware = datetime.now(timezone.utc) + timedelta(days=1)
        _validate_slot_times(aware, aware + timedelta(minutes=30))
        with self.assertRaises(ValueError):
            _validate_slot_times(aware.replace(tzinfo=None), aware)
        with self.assertRaises(ValueError):
            _validate_slot_times(aware, aware)


if __name__ == "__main__":
    unittest.main()
