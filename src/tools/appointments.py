"""Confirmation-gated cancellation and rescheduling tools."""

from __future__ import annotations

from src.database.models import Booking
from src.database.repository import PostgresRepository
from .validation import normalize_iranian_mobile


def list_booked_appointments(
    repository: PostgresRepository,
    *,
    phone: str,
    limit: int = 10,
) -> list[Booking]:
    return repository.booked_appointments_for_patient(
        normalize_iranian_mobile(phone), limit=limit
    )


def cancel_confirmed_appointment(
    repository: PostgresRepository,
    *,
    appointment_id: int,
    phone: str,
    patient_confirmed: bool,
) -> Booking:
    if patient_confirmed is not True:
        raise ValueError("Explicit patient confirmation is required before cancellation.")
    return repository.cancel_appointment(
        appointment_id=appointment_id,
        phone=normalize_iranian_mobile(phone),
    )


def reschedule_confirmed_appointment(
    repository: PostgresRepository,
    *,
    appointment_id: int,
    new_slot_id: int,
    phone: str,
    patient_confirmed: bool,
) -> Booking:
    if patient_confirmed is not True:
        raise ValueError("Explicit patient confirmation is required before rescheduling.")
    return repository.reschedule_appointment(
        appointment_id=appointment_id,
        new_slot_id=new_slot_id,
        phone=normalize_iranian_mobile(phone),
    )
