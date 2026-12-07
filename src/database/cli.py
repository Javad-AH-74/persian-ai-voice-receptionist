"""Admin CLI for Day 4 migrations, slots, availability, and atomic booking."""

from __future__ import annotations

import argparse
from datetime import datetime, time, timedelta
import json
import sys
from zoneinfo import ZoneInfo

from .models import Booking, _json_ready
from .persian_calendar import (
    format_persian_datetime,
    parse_persian_date,
    parse_persian_datetime,
)
from .repository import BookingConflict, PostgresRepository
from src.tools.appointments import (
    cancel_confirmed_appointment,
    reschedule_confirmed_appointment,
)
from src.tools.booking import book_confirmed_appointment
from src.tools.validation import normalize_iranian_mobile


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", help="Override DATABASE_URL.")
    parser.add_argument("--timezone", default="Asia/Tehran")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="Apply pending SQL migrations.")

    seed = commands.add_parser("seed", help="Create future appointment slots idempotently.")
    seed.add_argument(
        "--start-date", required=True,
        help="Persian (Jalali) date, YYYY-MM-DD; Persian digits are accepted.",
    )
    seed.add_argument("--days", type=int, default=7)
    seed.add_argument(
        "--duration", type=int, default=120,
        help="Slot length in minutes (minimum 120); slots run consecutively from 11:00 to 19:00.",
    )

    available = commands.add_parser("availability", help="List free appointment slots.")
    available.add_argument(
        "--from-time", default=None,
        help="Persian datetime YYYY-MM-DDTHH:MM; default is now.",
    )
    available.add_argument(
        "--until-time", help="Optional exclusive Persian datetime YYYY-MM-DDTHH:MM."
    )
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

    cancel = commands.add_parser(
        "cancel", help="Cancel a booked appointment after patient confirmation."
    )
    cancel.add_argument("--appointment-id", type=int, required=True)
    cancel.add_argument("--phone", required=True)
    cancel.add_argument("--confirm", action="store_true", help="Required confirmation.")

    reschedule = commands.add_parser(
        "reschedule", help="Move a booked appointment after patient confirmation."
    )
    reschedule.add_argument("--appointment-id", type=int, required=True)
    reschedule.add_argument("--new-slot-id", type=int, required=True)
    reschedule.add_argument("--phone", required=True)
    reschedule.add_argument("--confirm", action="store_true", help="Required confirmation.")
    return parser


def _display_booking(booking: Booking, timezone: ZoneInfo) -> dict[str, object]:
    appointment = booking.appointment
    patient = booking.patient
    slot = booking.slot
    cancelled_at = appointment.cancelled_at
    return {
        "appointment": {
            **appointment.__dict__,
            "confirmed_at": format_persian_datetime(
                appointment.confirmed_at.astimezone(timezone)
            ),
            "cancelled_at": (
                format_persian_datetime(cancelled_at.astimezone(timezone))
                if cancelled_at else None
            ),
        },
        "patient": {
            **patient.__dict__,
            "created_at": format_persian_datetime(patient.created_at.astimezone(timezone)),
        },
        "slot": {
            **slot.__dict__,
            "starts_at": format_persian_datetime(slot.starts_at.astimezone(timezone)),
            "ends_at": format_persian_datetime(slot.ends_at.astimezone(timezone)),
        },
    }


def main() -> int:
    args = _parser().parse_args()
    repository = PostgresRepository(args.database_url)
    timezone = ZoneInfo(args.timezone)
    try:
        if args.command == "migrate":
            applied = repository.migrate()
            print("Applied migrations:", *(applied or ["(database already current)"]), sep="\n- ")
        elif args.command == "seed":
            if args.days <= 0 or not 120 <= args.duration <= 480:
                raise ValueError("days must be positive and duration must be 120–480 minutes.")
            first_day = parse_persian_date(args.start_date)
            slots = []
            for offset in range(args.days):
                day = first_day + timedelta(days=offset)
                cursor = datetime.combine(day, time(11), timezone)
                closes_at = datetime.combine(day, time(19), timezone)
                while cursor + timedelta(minutes=args.duration) <= closes_at:
                    end = cursor + timedelta(minutes=args.duration)
                    slots.append((cursor, end))
                    cursor = end
            print(f"Created or refreshed {repository.create_slots(slots)} slot(s).")
        elif args.command == "availability":
            start = (
                parse_persian_datetime(args.from_time, timezone)
                if args.from_time else datetime.now(timezone)
            )
            end = (
                parse_persian_datetime(args.until_time, timezone)
                if args.until_time else None
            )
            slots = repository.available_slots(from_time=start, until_time=end, limit=args.limit)
            display_slots = [
                {
                    "id": slot.id,
                    "starts_at": format_persian_datetime(slot.starts_at.astimezone(timezone)),
                    "ends_at": format_persian_datetime(slot.ends_at.astimezone(timezone)),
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
            print(json.dumps(_json_ready(_display_booking(booking, timezone)), ensure_ascii=False, indent=2))
        elif args.command == "cancel":
            booking = cancel_confirmed_appointment(
                repository,
                appointment_id=args.appointment_id,
                phone=args.phone,
                patient_confirmed=args.confirm,
            )
            print(json.dumps(_json_ready(_display_booking(booking, timezone)), ensure_ascii=False, indent=2))
        elif args.command == "reschedule":
            booking = reschedule_confirmed_appointment(
                repository,
                appointment_id=args.appointment_id,
                new_slot_id=args.new_slot_id,
                phone=args.phone,
                patient_confirmed=args.confirm,
            )
            print(json.dumps(_json_ready(_display_booking(booking, timezone)), ensure_ascii=False, indent=2))
        return 0
    except (BookingConflict, RuntimeError, ValueError) as exc:
        print(f"Day 4 database operation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
