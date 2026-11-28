"""Validation helpers for patient data."""

from __future__ import annotations

import re


DIGIT_TRANSLATION = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_iranian_mobile(value: str) -> str:
    digits = re.sub(r"\D", "", value.translate(DIGIT_TRANSLATION))
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98"):
        digits = "0" + digits[2:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    if not re.fullmatch(r"09\d{9}", digits):
        raise ValueError("phone must be a valid Iranian mobile number such as 09121234567.")
    return digits
