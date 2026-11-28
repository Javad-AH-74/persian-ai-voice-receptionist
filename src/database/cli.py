"""Admin CLI for Day 4 migrations, slots, availability, and atomic booking."""

from __future__ import annotations

import argparse
from datetime import datetime, time, timedelta
import json
import sys
from zoneinfo import ZoneInfo

from .models import _json_ready
from .repository import BookingConflict, PostgresRepository
from src.tools.booking import book_confirmed_appointment
from src.tools.validation import normalize_iranian_mobile


def _aware_datetime(value: str, timezone: ZoneInfo) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=timezone) if parsed.tzinfo is None else parsed.astimezone(timezone)


def _time(value: str) -> time:
    try:
        return time.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Time must use HH:MM format.") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", help="Override DATABASE_URL.")
    parser.add_argument("--timezone", default="Asia/Tehran")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="Apply pending SQL migrations.")

    seed = commands.add_parser("seed", help="Create future appointment slots idempotently.")
    seed.add_argument("--start-date", required=True, help="Gregorian date, YYYY-MM-DD.")
    seed.add_argument("--days", type=int, default=7)
    seed.add_argument("--times", nargs="+", type=_time, default=[time(9), time(10), time(11)])
    seed.add_argument("--duration", type=int, default=30)

    available = commands.add_parser("availability", help="List free appointment slots.")
    available.add_argument("--from-time", default=None, help="ISO datetime; default is now.")
    available.add_argument("--until-time", help="Optional exclusive ISO datetime.")
    available.add_argument("--limit", type=int, default=3)

    book = commands.add_parser("book", help="Atomically reserve a slot after confirmation.")
    book.add_argument("--slot-id", type=int, required=True)
    book.add_argument("--name", required=True)
    book.add_argument("--phone", required=True)
    book.add_argument("--notes")
    book.add_argument(
        "--confirm", action="store_true",
        help="Required: asserts the patient explicitly confirmed this exact slot.",
    )
    return parser


def main() -> int:
    args = _parser().parse_args()
    repository = PostgresRepository(args.database_url)
    timezone = ZoneInfo(args.timezone)
    try:
        if args.command == "migrate":
            applied = repository.migrate()
            print("Applied migrations:", *(applied or ["(database already current)"]), sep="\n- ")
        elif args.command == "seed":
            if args.days <= 0 or not 1 <= args.duration <= 480:
                raise ValueError("days must be positive and duration must be 1–480 minutes.")
            first_day = datetime.fromisoformat(args.start_date).date()
            slots = []
            for offset in range(args.days):
                day = first_day + timedelta(days=offset)
                for start_time in args.times:
                    start = datetime.combine(day, start_time, timezone)
                    slots.append((start, start + timedelta(minutes=args.duration)))
            print(f"Inserted {repository.create_slots(slots)} new slot(s).")
        elif args.command == "availability":
            start = _aware_datetime(args.from_time, timezone) if args.from_time else datetime.now(timezone)
            end = _aware_datetime(args.until_time, timezone) if args.until_time else None
            slots = repository.available_slots(from_time=start, until_time=end, limit=args.limit)
            display_slots = [
                {
                    "id": slot.id,
                    "starts_at": slot.starts_at.astimezone(timezone),
                    "ends_at": slot.ends_at.astimezone(timezone),
                    "status": slot.status,
                }
                for slot in slots
            ]
            print(json.dumps(_json_ready(display_slots), ensure_ascii=False, indent=2))
        elif args.command == "book":
            phone = normalize_iranian_mobile(args.phone)
            booking = book_confirmed_appointment(
                repository,
                slot_id=args.slot_id,
                patient_name=args.name,
                phone=phone,
                patient_confirmed=args.confirm,
                notes=args.notes,
            )
            display_booking = {
                "appointment": {
                    **booking.appointment.__dict__,
                    "confirmed_at": booking.appointment.confirmed_at.astimezone(timezone),
                },
                "patient": {
                    **booking.patient.__dict__,
                    "created_at": booking.patient.created_at.astimezone(timezone),
                },
                "slot": {
                    **booking.slot.__dict__,
                    "starts_at": booking.slot.starts_at.astimezone(timezone),
                    "ends_at": booking.slot.ends_at.astimezone(timezone),
                },
            }
            print(json.dumps(_json_ready(display_booking), ensure_ascii=False, indent=2))
        return 0
    except (BookingConflict, RuntimeError, ValueError) as exc:
        print(f"Day 4 database operation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
