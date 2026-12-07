import unittest

from src.tools.appointments import (
    cancel_confirmed_appointment,
    reschedule_confirmed_appointment,
)


class FakeRepository:
    def __init__(self):
        self.calls = []

    def cancel_appointment(self, **kwargs):
        self.calls.append(("cancel", kwargs))
        return kwargs

    def reschedule_appointment(self, **kwargs):
        self.calls.append(("reschedule", kwargs))
        return kwargs


class AppointmentToolTests(unittest.TestCase):
    def test_cancel_requires_confirmation(self):
        repository = FakeRepository()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            cancel_confirmed_appointment(
                repository,
                appointment_id=4,
                phone="09121234567",
                patient_confirmed=False,
            )
        self.assertEqual(repository.calls, [])

    def test_cancel_normalizes_phone(self):
        repository = FakeRepository()
        cancel_confirmed_appointment(
            repository,
            appointment_id=4,
            phone="+98 912 123 4567",
            patient_confirmed=True,
        )
        self.assertEqual(
            repository.calls,
            [("cancel", {"appointment_id": 4, "phone": "09121234567"})],
        )

    def test_reschedule_requires_confirmation(self):
        repository = FakeRepository()
        with self.assertRaisesRegex(ValueError, "confirmation"):
            reschedule_confirmed_appointment(
                repository,
                appointment_id=4,
                new_slot_id=8,
                phone="09121234567",
                patient_confirmed=False,
            )
        self.assertEqual(repository.calls, [])

    def test_reschedule_passes_new_slot_and_normalized_phone(self):
        repository = FakeRepository()
        reschedule_confirmed_appointment(
            repository,
            appointment_id=4,
            new_slot_id=8,
            phone="۰۹۱۲۱۲۳۴۵۶۷",
            patient_confirmed=True,
        )
        self.assertEqual(
            repository.calls,
            [(
                "reschedule",
                {"appointment_id": 4, "new_slot_id": 8, "phone": "09121234567"},
            )],
        )


if __name__ == "__main__":
    unittest.main()
