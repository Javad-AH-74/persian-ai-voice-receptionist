"""Transactional PostgreSQL repository for the Day 4 booking tools."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from .connection import DatabaseSettings, connect
from .models import Appointment, AppointmentSlot, Booking, Patient


MIGRATIONS_DIR = Path(__file__).with_name("migrations")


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
                        "VALUES (%s, %s) ON CONFLICT (starts_at) DO NOTHING RETURNING id",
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
            "WHERE status = 'available' AND starts_at >= %s"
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
                cursor.execute(
                    "UPDATE appointment_slots SET status = 'booked', updated_at = now() "
                    "WHERE id = %s AND status = 'available' AND starts_at > now() "
                    "RETURNING id, starts_at, ends_at, status",
                    (slot_id,),
                )
                slot_row = cursor.fetchone()
                if slot_row is None:
                    raise BookingConflict(
                        f"Appointment slot {slot_id} is unavailable, expired, or already booked."
                    )
                cursor.execute(
                    "INSERT INTO appointments (patient_id, slot_id, status, notes) "
                    "VALUES (%s, %s, 'booked', %s) "
                    "RETURNING id, patient_id, slot_id, status, confirmed_at, notes",
                    (patient_row["id"], slot_id, notes),
                )
                appointment_row = cursor.fetchone()
                return Booking(
                    appointment=Appointment.from_row(appointment_row),
                    patient=Patient.from_row(patient_row),
                    slot=AppointmentSlot.from_row(slot_row),
                )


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
