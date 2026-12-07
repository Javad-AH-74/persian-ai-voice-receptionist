import unittest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from src.database.persian_calendar import (
    format_persian_date_long,
    format_persian_datetime,
    parse_persian_date,
    parse_persian_datetime,
)


class PersianCalendarTests(unittest.TestCase):
    def test_parses_jalali_date_with_latin_or_persian_digits(self):
        self.assertEqual(parse_persian_date("1405-09-15"), date(2026, 12, 6))
        self.assertEqual(parse_persian_date("۱۴۰۵/۰۹/۱۵"), date(2026, 12, 6))

    def test_rejects_invalid_jalali_date(self):
        with self.assertRaisesRegex(ValueError, "valid Persian"):
            parse_persian_date("1405-13-01")

    def test_parses_jalali_datetime_in_tehran_timezone(self):
        timezone = ZoneInfo("Asia/Tehran")
        parsed = parse_persian_datetime("۱۴۰۵/۰۹/۱۵T۱۱:۳۰", timezone)
        self.assertEqual(parsed, datetime(2026, 12, 6, 11, 30, tzinfo=timezone))

    def test_formats_datetime_with_jalali_date(self):
        value = datetime(2026, 12, 6, 11, tzinfo=ZoneInfo("Asia/Tehran"))
        self.assertEqual(format_persian_datetime(value), "1405-09-15T11:00:00+03:30")

    def test_formats_natural_persian_date_with_persian_digits(self):
        self.assertEqual(format_persian_date_long(date(2026, 12, 8)), "۱۷ آذر ۱۴۰۵")


if __name__ == "__main__":
    unittest.main()
