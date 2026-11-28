"""Confirmation-gated appointment booking tool."""

from __future__ import annotations

from src.database.models import Booking
from src.database.repository import PostgresRepository
from .validation import normalize_iranian_mobile


def book_confirmed_appointment(
    repository: PostgresRepository,
    *,
    slot_id: int,
    patient_name: str,
    phone: str,
    patient_confirmed: bool,
    notes: str | None = None,
) -> Booking:
    if patient_confirmed is not True:
        raise ValueError("Explicit patient confirmation is required before booking.")
    return repository.book_appointment(
        slot_id=slot_id,
        patient_name=patient_name,
        phone=normalize_iranian_mobile(phone),
        notes=notes,
    )
