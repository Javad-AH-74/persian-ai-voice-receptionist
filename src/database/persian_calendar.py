"""Jalali date parsing and display helpers for Day 4 scheduling."""

from __future__ import annotations

from datetime import date, datetime, time, tzinfo

import jdatetime


_PERSIAN_AND_ARABIC_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_LATIN_TO_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
PERSIAN_MONTH_NAMES = (
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
)


def parse_persian_date(value: str) -> date:
    """Convert a Jalali YYYY-MM-DD value to its Gregorian storage date."""
    normalized = value.strip().translate(_PERSIAN_AND_ARABIC_DIGITS).replace("/", "-")
    try:
        year, month, day = (int(part) for part in normalized.split("-"))
        return jdatetime.date(year, month, day).togregorian()
    except (TypeError, ValueError):
        raise ValueError(
            "Date must be a valid Persian (Jalali) date in YYYY-MM-DD format."
        ) from None


def parse_persian_datetime(value: str, clinic_timezone: tzinfo) -> datetime:
    """Parse a Jalali ISO-like datetime and return an aware Gregorian datetime."""
    normalized = value.strip().translate(_PERSIAN_AND_ARABIC_DIGITS).replace("/", "-")
    if "T" in normalized:
        date_part, time_part = normalized.split("T", 1)
    else:
        parts = normalized.split(maxsplit=1)
        if len(parts) != 2:
            raise ValueError(
                "Datetime must use Persian YYYY-MM-DDTHH:MM format."
            )
        date_part, time_part = parts
    try:
        parsed_time = time.fromisoformat(time_part)
    except ValueError:
        raise ValueError(
            "Datetime must use Persian YYYY-MM-DDTHH:MM format."
        ) from None
    parsed = datetime.combine(parse_persian_date(date_part), parsed_time)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=clinic_timezone)
    return parsed.astimezone(clinic_timezone)


def format_persian_datetime(value: datetime) -> str:
    """Format an aware datetime with a Jalali date and its local UTC offset."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Persian calendar output requires a timezone-aware datetime.")
    jalali = jdatetime.date.fromgregorian(date=value.date())
    offset = value.strftime("%z")
    if len(offset) == 5:
        offset = f"{offset[:3]}:{offset[3:]}"
    return (
        f"{jalali.year:04d}-{jalali.month:02d}-{jalali.day:02d}"
        f"T{value.strftime('%H:%M:%S')}{offset}"
    )


def to_persian_digits(value: object) -> str:
    """Return a value with Latin digits replaced by Persian digits."""
    return str(value).translate(_LATIN_TO_PERSIAN_DIGITS)


def format_persian_date_long(value: date) -> str:
    """Format a Gregorian date naturally, for example: ۱۷ آذر ۱۴۰۵."""
    jalali = jdatetime.date.fromgregorian(date=value)
    return to_persian_digits(
        f"{jalali.day} {PERSIAN_MONTH_NAMES[jalali.month - 1]} {jalali.year}"
    )
