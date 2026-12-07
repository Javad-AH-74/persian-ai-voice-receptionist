import os
import unittest
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from src.database.repository import BookingConflict, PostgresRepository


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "TEST_DATABASE_URL is not configured")
class PostgresIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repository = PostgresRepository(os.environ["TEST_DATABASE_URL"])
        cls.repository.migrate()

    def _future_available_slot(self, first_day_offset):
        timezone = ZoneInfo("Asia/Tehran")
        for day_offset in range(first_day_offset, first_day_offset + 365):
            start = datetime.combine(
                datetime.now(timezone).date() + timedelta(days=day_offset),
                time(11),
                timezone,
            )
            self.repository.create_slots([(start, start + timedelta(hours=2))])
            candidates = self.repository.available_slots(
                from_time=start,
                until_time=start + timedelta(minutes=1),
                limit=1,
            )
            if candidates:
                return candidates[0]
        self.fail("No unused future integration-test slot was available.")

    def test_second_booking_of_same_slot_is_rejected(self):
        slot = self._future_available_slot(30)
        self.repository.book_appointment(
            slot_id=slot.id, patient_name="بیمار آزمایشی یک", phone="09120000001"
        )
        with self.assertRaises(BookingConflict):
            self.repository.book_appointment(
                slot_id=slot.id, patient_name="بیمار آزمایشی دو", phone="09120000002"
            )

    def test_cancellation_releases_the_slot(self):
        slot = self._future_available_slot(400)
        booking = self.repository.book_appointment(
            slot_id=slot.id, patient_name="بیمار لغو", phone="09120000003"
        )
        cancelled = self.repository.cancel_appointment(
            appointment_id=booking.appointment.id,
            phone="09120000003",
        )
        self.assertEqual(cancelled.appointment.status, "cancelled")
        self.assertIsNotNone(cancelled.appointment.cancelled_at)
        self.assertEqual(cancelled.slot.status, "available")
        available = self.repository.available_slots(
            from_time=slot.starts_at,
            until_time=slot.starts_at + timedelta(minutes=1),
            limit=1,
        )
        self.assertEqual([item.id for item in available], [slot.id])

    def test_reschedule_claims_new_slot_and_releases_old_slot(self):
        old_slot = self._future_available_slot(800)
        new_slot = self._future_available_slot(1200)
        booking = self.repository.book_appointment(
            slot_id=old_slot.id,
            patient_name="بیمار جابه‌جایی",
            phone="09120000004",
        )
        moved = self.repository.reschedule_appointment(
            appointment_id=booking.appointment.id,
            new_slot_id=new_slot.id,
            phone="09120000004",
        )
        self.assertEqual(moved.appointment.status, "booked")
        self.assertEqual(moved.appointment.slot_id, new_slot.id)
        self.assertEqual(moved.slot.id, new_slot.id)
        old_available = self.repository.available_slots(
            from_time=old_slot.starts_at,
            until_time=old_slot.starts_at + timedelta(minutes=1),
            limit=1,
        )
        new_available = self.repository.available_slots(
            from_time=new_slot.starts_at,
            until_time=new_slot.starts_at + timedelta(minutes=1),
            limit=1,
        )
        self.assertEqual([item.id for item in old_available], [old_slot.id])
        self.assertEqual(new_available, [])

    def test_failed_reschedule_keeps_original_booking(self):
        original_slot = self._future_available_slot(1600)
        occupied_slot = self._future_available_slot(2000)
        original = self.repository.book_appointment(
            slot_id=original_slot.id,
            patient_name="بیمار حفظ نوبت",
            phone="09120000005",
        )
        self.repository.book_appointment(
            slot_id=occupied_slot.id,
            patient_name="بیمار اشغال‌کننده",
            phone="09120000006",
        )
        with self.assertRaises(BookingConflict):
            self.repository.reschedule_appointment(
                appointment_id=original.appointment.id,
                new_slot_id=occupied_slot.id,
                phone="09120000005",
            )
        cancelled = self.repository.cancel_appointment(
            appointment_id=original.appointment.id,
            phone="09120000005",
        )
        self.assertEqual(cancelled.appointment.slot_id, original_slot.id)
        self.assertEqual(cancelled.slot.id, original_slot.id)


if __name__ == "__main__":
    unittest.main()
