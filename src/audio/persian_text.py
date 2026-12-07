"""Normalize Persian text and numbers before local speech synthesis."""

from __future__ import annotations

import re
import unicodedata


_DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_CHAR_TRANSLATION = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "ۀ": "هٔ"})
_DIACRITICS = re.compile(r"[\u064b-\u065f\u0670\u06d6-\u06ed]")

_ONES = (
    "صفر", "یک", "دو", "سه", "چهار", "پنج", "شش", "هفت", "هشت", "نه",
    "ده", "یازده", "دوازده", "سیزده", "چهارده", "پانزده", "شانزده",
    "هفده", "هجده", "نوزده",
)
_TENS = ("", "", "بیست", "سی", "چهل", "پنجاه", "شصت", "هفتاد", "هشتاد", "نود")
_HUNDREDS = ("", "صد", "دویست", "سیصد", "چهارصد", "پانصد", "ششصد", "هفتصد", "هشتصد", "نهصد")
_SCALES = ("", "هزار", "میلیون", "میلیارد", "تریلیون")
_PERSIAN_MONTH_PATTERN = (
    "فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|"
    "مهر|آبان|آذر|دی|بهمن|اسفند"
)
_PERSIAN_MONTH_NAMES = (
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
)


def _under_thousand(number: int) -> str:
    parts: list[str] = []
    hundreds, remainder = divmod(number, 100)
    if hundreds:
        parts.append(_HUNDREDS[hundreds])
    if remainder:
        if remainder < 20:
            parts.append(_ONES[remainder])
        else:
            tens, ones = divmod(remainder, 10)
            parts.append(_TENS[tens])
            if ones:
                parts.append(_ONES[ones])
    return " و ".join(parts)


def integer_to_persian(number: int) -> str:
    """Convert an integer up to the trillions to natural Persian words."""
    if number == 0:
        return _ONES[0]
    if number < 0:
        return f"منفی {integer_to_persian(-number)}"
    groups: list[str] = []
    scale = 0
    while number:
        number, group = divmod(number, 1000)
        if group:
            if scale >= len(_SCALES):
                raise ValueError("Number is too large for Persian speech normalization.")
            words = _under_thousand(group)
            if _SCALES[scale]:
                words = f"{words} {_SCALES[scale]}"
            groups.append(words)
        scale += 1
    return " و ".join(reversed(groups))


def digits_to_persian_words(value: str) -> str:
    """Read an identifier such as a phone number one digit at a time."""
    ascii_digits = value.translate(_DIGIT_TRANSLATION)
    if not ascii_digits.isdigit():
        raise ValueError("Expected only digits.")
    return "، ".join(_ONES[int(digit)] for digit in ascii_digits)


def _speak_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98"):
        digits = "0" + digits[2:]
    return digits_to_persian_words(digits)


def _speak_date(match: re.Match[str]) -> str:
    year, month, day = (int(part) for part in match.groups())
    if not 1 <= month <= 12:
        return match.group(0)
    return (
        f"{integer_to_persian(day)} {_PERSIAN_MONTH_NAMES[month - 1]} "
        f"{_natural_year_words(year)}"
    )


def _speak_natural_persian_date(match: re.Match[str]) -> str:
    day, month, year = match.groups()
    return f"{integer_to_persian(int(day))} {month} {_natural_year_words(int(year))}"


def _natural_year_words(year: int) -> str:
    words = integer_to_persian(year)
    return words.removeprefix("یک ") if words.startswith("یک هزار") else words


def _speak_time(match: re.Match[str]) -> str:
    hour, minute = (int(part) for part in match.groups())
    spoken = f"ساعت {integer_to_persian(hour)}"
    if minute:
        spoken += f" و {integer_to_persian(minute)} دقیقه"
    return spoken


def _speak_decimal(match: re.Match[str]) -> str:
    whole, fraction = match.groups()
    return f"{integer_to_persian(int(whole))} ممیز {digits_to_persian_words(fraction)}"


def normalize_for_speech(text: str, *, preserve_diacritics: bool = False) -> str:
    """Return clean Persian text whose numbers can be pronounced by a TTS engine."""
    normalized = unicodedata.normalize("NFKC", text).translate(_CHAR_TRANSLATION)
    if preserve_diacritics:
        normalized = re.sub(r"[\u064b-\u064d\u0652-\u065f\u0670\u06d6-\u06ed]", "", normalized)
    else:
        normalized = _DIACRITICS.sub("", normalized)
    normalized = normalized.replace("ـ", "")
    normalized = normalized.translate(_DIGIT_TRANSLATION)
    normalized = re.sub(
        r"(?<!\d)(?:(?:\+98|0098|98|0)[\s-]?)?9(?:[\s-]?\d){9}(?!\d)",
        _speak_phone,
        normalized,
    )
    normalized = re.sub(
        rf"(?<!\d)(\d{{1,2}})\s+({_PERSIAN_MONTH_PATTERN})\s+(\d{{3,4}})(?!\d)",
        _speak_natural_persian_date,
        normalized,
    )
    normalized = re.sub(r"(?<!\d)(\d{3,4})[/-](\d{1,2})[/-](\d{1,2})(?!\d)", _speak_date, normalized)
    normalized = re.sub(
        r"(?<!\d)(?:ساعت\s*)?([01]?\d|2[0-3])[:٫]([0-5]\d)(?!\d)",
        _speak_time,
        normalized,
    )
    normalized = re.sub(r"(?<!\d)(\d+)[.,](\d+)(?!\d)", _speak_decimal, normalized)
    normalized = re.sub(r"(?<!\d)\d+(?!\d)", lambda match: integer_to_persian(int(match.group(0))), normalized)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\s*\n\s*", "\n", normalized)
    return normalized.strip()
