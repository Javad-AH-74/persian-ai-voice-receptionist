"""Small dependency-free domain records for the booking database."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Patient:
    id: int
    full_name: str
    phone: str
    created_at: datetime

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Patient":
        return cls(row["id"], row["full_name"], row["phone"], row["created_at"])


@dataclass(frozen=True)
class AppointmentSlot:
    id: int
    starts_at: datetime
    ends_at: datetime
    status: str

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "AppointmentSlot":
        return cls(row["id"], row["starts_at"], row["ends_at"], row["status"])


@dataclass(frozen=True)
class Appointment:
    id: int
    patient_id: int
    slot_id: int
    status: str
    confirmed_at: datetime
    notes: str | None
    cancelled_at: datetime | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> "Appointment":
        return cls(
            row["id"], row["patient_id"], row["slot_id"], row["status"],
            row["confirmed_at"], row.get("notes"), row.get("cancelled_at"),
        )


@dataclass(frozen=True)
class Booking:
    appointment: Appointment
    patient: Patient
    slot: AppointmentSlot

    def to_dict(self) -> dict[str, Any]:
        return _json_ready(asdict(self))


def _json_ready(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_ready(item) for item in value]
    return value
