"""Transactional PostgreSQL repository for the Day 4 booking tools."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .connection import DatabaseSettings, connect
from .models import Appointment, AppointmentSlot, Booking, Patient


MIGRATIONS_DIR = Path(__file__).with_name("migrations")
CLINIC_TIMEZONE = ZoneInfo("Asia/Tehran")
CLINIC_OPENS_AT = datetime.min.time().replace(hour=11)
CLINIC_CLOSES_AT = datetime.min.time().replace(hour=19)
MINIMUM_APPOINTMENT_SECONDS = 2 * 60 * 60


class BookingConflict(RuntimeError):
    """The requested slot was no longer available when booking was attempted."""


class PostgresRepository:
    def __init__(
        self,
        database_url: str | None = None,
        *,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.database_url = database_url or DatabaseSettings().url
        self._connection_factory = connection_factory

    def _connect(self) -> Any:
        if self._connection_factory is not None:
            return self._connection_factory()
        return connect(self.database_url)

    def migrate(self) -> list[str]:
        applied: list[str] = []
        migrations = sorted(MIGRATIONS_DIR.glob("*.sql"))
        if not migrations:
            raise RuntimeError(f"No database migrations found in {MIGRATIONS_DIR}")
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(7242026)")
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
                )
                cursor.execute("SELECT name FROM schema_migrations")
                existing = {row["name"] for row in cursor.fetchall()}
                for migration in migrations:
                    if migration.name in existing:
                        continue
                    cursor.execute(migration.read_text(encoding="utf-8"))
                    cursor.execute(
                        "INSERT INTO schema_migrations (name) VALUES (%s)",
                        (migration.name,),
                    )
                    applied.append(migration.name)
        return applied

    def create_slots(self, slots: Iterable[tuple[datetime, datetime]]) -> int:
        values = list(slots)
        for starts_at, ends_at in values:
            _validate_slot_times(starts_at, ends_at)
        if not values:
            return 0
        inserted = 0
        with self._connect() as connection:
            with connection.cursor() as cursor:
                for starts_at, ends_at in values:
                    cursor.execute(
                        "INSERT INTO appointment_slots (starts_at, ends_at) "
                        "VALUES (%s, %s) ON CONFLICT (starts_at) DO UPDATE SET "
                        "ends_at = EXCLUDED.ends_at, updated_at = now() "
                        "WHERE appointment_slots.status = 'available' "
                        "AND NOT EXISTS ("
                        "SELECT 1 FROM appointments "
                        "WHERE appointments.slot_id = appointment_slots.id"
                        ") RETURNING id",
                        (starts_at, ends_at),
                    )
                    inserted += int(cursor.fetchone() is not None)
        return inserted

    def available_slots(
        self,
        *,
        from_time: datetime,
        until_time: datetime | None = None,
        limit: int = 3,
    ) -> list[AppointmentSlot]:
        _require_aware(from_time, "from_time")
        if until_time is not None:
            _require_aware(until_time, "until_time")
            if until_time <= from_time:
                raise ValueError("until_time must be after from_time.")
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        sql = (
            "SELECT id, starts_at, ends_at, status FROM appointment_slots "
            "WHERE status = 'available' AND starts_at >= %s "
            "AND ends_at - starts_at >= interval '2 hours' "
            "AND (starts_at AT TIME ZONE 'Asia/Tehran')::time >= time '11:00' "
            "AND (ends_at AT TIME ZONE 'Asia/Tehran')::time <= time '19:00' "
            "AND (starts_at AT TIME ZONE 'Asia/Tehran')::date = "
            "(ends_at AT TIME ZONE 'Asia/Tehran')::date"
        )
        params: list[Any] = [from_time]
        if until_time is not None:
            sql += " AND starts_at < %s"
            params.append(until_time)
        sql += " ORDER BY starts_at ASC LIMIT %s"
        params.append(limit)
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                return [AppointmentSlot.from_row(row) for row in cursor.fetchall()]

    def find_patient(self, phone: str) -> Patient | None:
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, full_name, phone, created_at FROM patients WHERE phone = %s",
                    (phone,),
                )
                row = cursor.fetchone()
                return Patient.from_row(row) if row else None

    def booked_appointments_for_patient(
        self, phone: str, *, limit: int = 10
    ) -> list[Booking]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100.")
        with self._connect() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT a.id AS appointment_id, a.patient_id, a.slot_id, "
                    "a.status AS appointment_status, a.confirmed_at, a.notes, "
                    "a.cancelled_at, p.id AS patient_record_id, p.full_name, "
                    "p.phone, p.created_at AS patient_created_at, "
                    "s.id AS slot_record_id, s.starts_at, s.ends_at, "
                    "s.status AS slot_status "
                    "FROM appointments AS a "
                    "JOIN patients AS p ON p.id = a.patient_id "
                    "JOIN appointment_slots AS s ON s.id = a.slot_id "
                    "WHERE p.phone = %s AND a.status = 'booked' "
                    "AND s.status = 'booked' AND s.starts_at > now() "
                    "ORDER BY s.starts_at ASC LIMIT %s",
                    (phone, limit),
                )
                bookings = []
                for row in cursor.fetchall():
                    bookings.append(Booking(
                        appointment=Appointment(
                            id=row["appointment_id"],
                            patient_id=row["patient_id"],
                            slot_id=row["slot_id"],
                            status=row["appointment_status"],
                            confirmed_at=row["confirmed_at"],
                            notes=row["notes"],
                            cancelled_at=row["cancelled_at"],
                        ),
                        patient=Patient(
                            id=row["patient_record_id"],
                            full_name=row["full_name"],
                            phone=row["phone"],
                            created_at=row["patient_created_at"],
                        ),
                        slot=AppointmentSlot(
                            id=row["slot_record_id"],
                            starts_at=row["starts_at"],
                            ends_at=row["ends_at"],
                            status=row["slot_status"],
                        ),
                    ))
                return bookings

    def get_or_create_patient(self, full_name: str, phone: str) -> Patient:
        full_name = _validate_name(full_name)
        with self._connect() as connection:
            with connection.cursor() as cursor:
                row = _upsert_patient(cursor, full_name, phone)
                return Patient.from_row(row)

    def book_appointment(
        self,
        *,
        slot_id: int,
        patient_name: str,
        phone: str,
        notes: str | None = None,
    ) -> Booking:
        """Atomically claim one available slot and create its confirmed booking."""
        if slot_id <= 0:
            raise ValueError("slot_id must be positive.")
        patient_name = _validate_name(patient_name)
        if notes is not None and len(notes) > 1000:
            raise ValueError("notes cannot exceed 1000 characters.")
        with self._connect() as connection:
            with connection.cursor() as cursor:
                patient_row = _upsert_patient(cursor, patient_name, phone)
                slot_row = _claim_available_slot(cursor, slot_id)
                cursor.execute(
                    "INSERT INTO appointments (patient_id, slot_id, status, notes) "
                    "VALUES (%s, %s, 'booked', %s) "
                    "RETURNING id, patient_id, slot_id, status, confirmed_at, "
                    "notes, cancelled_at",
                    (patient_row["id"], slot_id, notes),
                )
                appointment_row = cursor.fetchone()
                return Booking(
                    appointment=Appointment.from_row(appointment_row),
                    patient=Patient.from_row(patient_row),
                    slot=AppointmentSlot.from_row(slot_row),
                )

    def cancel_appointment(self, *, appointment_id: int, phone: str) -> Booking:
        """Cancel one patient's booked appointment and release its slot atomically."""
        if appointment_id <= 0:
            raise ValueError("appointment_id must be positive.")
        with self._connect() as connection:
            with connection.cursor() as cursor:
                appointment_row = _locked_patient_appointment(
                    cursor, appointment_id=appointment_id, phone=phone
                )
                if appointment_row["status"] != "booked":
                    raise BookingConflict(
                        f"Appointment {appointment_id} is not currently booked."
                    )
                cursor.execute(
                    "UPDATE appointments SET status = 'cancelled', "
                    "cancelled_at = now(), updated_at = now() "
                    "WHERE id = %s AND status = 'booked' "
                    "RETURNING id, patient_id, slot_id, status, confirmed_at, "
                    "notes, cancelled_at",
                    (appointment_id,),
                )
                cancelled_row = cursor.fetchone()
                if cancelled_row is None:
                    raise BookingConflict(
                        f"Appointment {appointment_id} could not be cancelled."
                    )
                slot_row = _release_booked_slot(cursor, appointment_row["slot_id"])
                patient_row = _patient_by_id(cursor, appointment_row["patient_id"])
                return Booking(
                    appointment=Appointment.from_row(cancelled_row),
                    patient=Patient.from_row(patient_row),
                    slot=AppointmentSlot.from_row(slot_row),
                )

    def reschedule_appointment(
        self,
        *,
        appointment_id: int,
        new_slot_id: int,
        phone: str,
    ) -> Booking:
        """Move one patient's booking to a newly claimed slot atomically."""
        if appointment_id <= 0 or new_slot_id <= 0:
            raise ValueError("appointment_id and new_slot_id must be positive.")
        with self._connect() as connection:
            with connection.cursor() as cursor:
                appointment_row = _locked_patient_appointment(
                    cursor, appointment_id=appointment_id, phone=phone
                )
                if appointment_row["status"] != "booked":
                    raise BookingConflict(
                        f"Appointment {appointment_id} is not currently booked."
                    )
                old_slot_id = appointment_row["slot_id"]
                if new_slot_id == old_slot_id:
                    raise ValueError("new_slot_id must be different from the current slot.")
                new_slot_row = _claim_available_slot(cursor, new_slot_id)
                cursor.execute(
                    "UPDATE appointments SET slot_id = %s, status = 'booked', "
                    "confirmed_at = now(), cancelled_at = NULL, updated_at = now() "
                    "WHERE id = %s AND status = 'booked' "
                    "RETURNING id, patient_id, slot_id, status, confirmed_at, "
                    "notes, cancelled_at",
                    (new_slot_id, appointment_id),
                )
                rescheduled_row = cursor.fetchone()
                if rescheduled_row is None:
                    raise BookingConflict(
                        f"Appointment {appointment_id} could not be rescheduled."
                    )
                _release_booked_slot(cursor, old_slot_id)
                patient_row = _patient_by_id(cursor, appointment_row["patient_id"])
                return Booking(
                    appointment=Appointment.from_row(rescheduled_row),
                    patient=Patient.from_row(patient_row),
                    slot=AppointmentSlot.from_row(new_slot_row),
                )


def _claim_available_slot(cursor: Any, slot_id: int) -> dict[str, Any]:
    cursor.execute(
        "UPDATE appointment_slots SET status = 'booked', updated_at = now() "
        "WHERE id = %s AND status = 'available' AND starts_at > now() "
        "AND ends_at - starts_at >= interval '2 hours' "
        "AND (starts_at AT TIME ZONE 'Asia/Tehran')::time >= time '11:00' "
        "AND (ends_at AT TIME ZONE 'Asia/Tehran')::time <= time '19:00' "
        "AND (starts_at AT TIME ZONE 'Asia/Tehran')::date = "
        "(ends_at AT TIME ZONE 'Asia/Tehran')::date "
        "RETURNING id, starts_at, ends_at, status",
        (slot_id,),
    )
    row = cursor.fetchone()
    if row is None:
        raise BookingConflict(
            f"Appointment slot {slot_id} is unavailable, invalid, expired, or already booked."
        )
    return row


def _release_booked_slot(cursor: Any, slot_id: int) -> dict[str, Any]:
    cursor.execute(
        "UPDATE appointment_slots SET status = 'available', updated_at = now() "
        "WHERE id = %s AND status = 'booked' "
        "RETURNING id, starts_at, ends_at, status",
        (slot_id,),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"Booked slot {slot_id} could not be released.")
    return row


def _locked_patient_appointment(
    cursor: Any, *, appointment_id: int, phone: str
) -> dict[str, Any]:
    cursor.execute(
        "SELECT a.id, a.patient_id, a.slot_id, a.status, a.confirmed_at, "
        "a.notes, a.cancelled_at FROM appointments AS a "
        "JOIN patients AS p ON p.id = a.patient_id "
        "WHERE a.id = %s AND p.phone = %s FOR UPDATE OF a",
        (appointment_id, phone),
    )
    row = cursor.fetchone()
    if row is None:
        raise BookingConflict(
            f"Appointment {appointment_id} was not found for the supplied patient phone."
        )
    return row


def _patient_by_id(cursor: Any, patient_id: int) -> dict[str, Any]:
    cursor.execute(
        "SELECT id, full_name, phone, created_at FROM patients WHERE id = %s",
        (patient_id,),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError(f"Patient {patient_id} could not be loaded.")
    return row


def _upsert_patient(cursor: Any, full_name: str, phone: str) -> dict[str, Any]:
    cursor.execute(
        "INSERT INTO patients (full_name, phone) VALUES (%s, %s) "
        "ON CONFLICT (phone) DO UPDATE SET full_name = EXCLUDED.full_name, updated_at = now() "
        "RETURNING id, full_name, phone, created_at",
        (full_name, phone),
    )
    row = cursor.fetchone()
    if row is None:
        raise RuntimeError("Patient upsert did not return a row.")
    return row


def _validate_name(value: str) -> str:
    cleaned = " ".join(value.split())
    if len(cleaned) < 2 or len(cleaned) > 120:
        raise ValueError("patient_name must contain 2 to 120 characters.")
    return cleaned


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must include a timezone.")


def _validate_slot_times(starts_at: datetime, ends_at: datetime) -> None:
    _require_aware(starts_at, "starts_at")
    _require_aware(ends_at, "ends_at")
    if ends_at <= starts_at:
        raise ValueError("ends_at must be after starts_at.")
    if (ends_at - starts_at).total_seconds() < MINIMUM_APPOINTMENT_SECONDS:
        raise ValueError("Appointments must last at least 2 hours.")
    local_start = starts_at.astimezone(CLINIC_TIMEZONE)
    local_end = ends_at.astimezone(CLINIC_TIMEZONE)
    if local_start.date() != local_end.date():
        raise ValueError("Appointments must start and end on the same Tehran calendar day.")
    if local_start.time() < CLINIC_OPENS_AT or local_end.time() > CLINIC_CLOSES_AT:
        raise ValueError("Appointments must stay within clinic hours, 11:00–19:00 Tehran time.")
