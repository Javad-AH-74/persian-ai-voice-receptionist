import unittest

from src.tools.booking import book_confirmed_appointment
from src.tools.validation import normalize_iranian_mobile


class FakeRepository:
    def __init__(self):
        self.calls = []

    def book_appointment(self, **kwargs):
        self.calls.append(kwargs)
        return kwargs


class BookingToolTests(unittest.TestCase):
    def test_normalizes_iranian_mobile_variants(self):
        self.assertEqual(normalize_iranian_mobile("۰۹۱۲ ۱۲۳ ۴۵۶۷"), "09121234567")
        self.assertEqual(normalize_iranian_mobile("+98-912-123-4567"), "09121234567")
        self.assertEqual(normalize_iranian_mobile("9121234567"), "09121234567")

    def test_invalid_mobile_is_rejected(self):
        for value in ("", "02112345678", "0912123", "12345678901"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_iranian_mobile(value)

    def test_booking_requires_exact_true_confirmation(self):
        repository = FakeRepository()
        with self.assertRaises(ValueError):
            book_confirmed_appointment(
                repository, slot_id=3, patient_name="علی محمدی",
                phone="09121234567", patient_confirmed=False,
            )
        self.assertEqual(repository.calls, [])

    def test_confirmed_booking_passes_normalized_data(self):
        repository = FakeRepository()
        result = book_confirmed_appointment(
            repository, slot_id=3, patient_name="علی محمدی",
            phone="+989121234567", patient_confirmed=True,
        )
        self.assertEqual(result["phone"], "09121234567")
        self.assertEqual(result["slot_id"], 3)


if __name__ == "__main__":
    unittest.main()
