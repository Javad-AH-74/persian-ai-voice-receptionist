import unittest

from src.audio.persian_text import (
    digits_to_persian_words,
    integer_to_persian,
    normalize_for_speech,
)


class PersianTextTests(unittest.TestCase):
    def test_integer_to_persian(self) -> None:
        self.assertEqual(integer_to_persian(0), "صفر")
        self.assertEqual(integer_to_persian(21), "بیست و یک")
        self.assertEqual(integer_to_persian(1405), "یک هزار و چهارصد و پنج")

    def test_digits_are_read_individually(self) -> None:
        self.assertEqual(digits_to_persian_words("۰۹۱۲"), "صفر، نه، یک، دو")

    def test_normalizes_arabic_characters_date_time_and_phone(self) -> None:
        text = "علي كريمي، ۱۴۰۵/۰۹/۰۷ ساعت ۱۶:۳۰، تلفن ۰۹۱۲۱۲۳۴۵۶۷"
        spoken = normalize_for_speech(text)
        self.assertIn("علی کریمی", spoken)
        self.assertIn("هفت آذر هزار و چهارصد و پنج", spoken)
        self.assertIn("ساعت شانزده و سی دقیقه", spoken)
        self.assertIn("صفر، نه، یک، دو", spoken)
        self.assertNotRegex(spoken, r"\d")

    def test_regular_number_is_cardinal(self) -> None:
        self.assertEqual(normalize_for_speech("۳ بیمار"), "سه بیمار")

    def test_natural_jalali_slot_is_clear_for_speech(self) -> None:
        self.assertEqual(
            normalize_for_speech("۱۷ آذر ۱۴۰۵ از ساعت ۱۱:۰۰ تا ۱۳:۰۰"),
            "هفده آذر هزار و چهارصد و پنج از ساعت یازده تا ساعت سیزده",
        )

    def test_tiny_ava_can_preserve_short_vowel_diacritics(self) -> None:
        self.assertEqual(
            normalize_for_speech("کِرِم", preserve_diacritics=True),
            "کِرِم",
        )


if __name__ == "__main__":
    unittest.main()
