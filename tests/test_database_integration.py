import os
import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src.database.repository import BookingConflict, PostgresRepository


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is not configured")
class PostgresIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = PostgresRepository(os.environ["TEST_DATABASE_URL"])
        cls.repository.migrate()

    def test_second_booking_of_same_slot_is_rejected(self):
        start = datetime.now(ZoneInfo("Asia/Tehran")) + timedelta(days=30)
        self.repository.create_slots([(start, start + timedelta(minutes=30))])
        slot = self.repository.available_slots(from_time=start, limit=1)[0]
        self.repository.book_appointment(
            slot_id=slot.id, patient_name="بیمار آزمایشی یک", phone="09120000001"
        )
        with self.assertRaises(BookingConflict):
            self.repository.book_appointment(
                slot_id=slot.id, patient_name="بیمار آزمایشی دو", phone="09120000002"
            )


if __name__ == "__main__":
    unittest.main()
