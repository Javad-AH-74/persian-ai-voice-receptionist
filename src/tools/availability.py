"""Read-only appointment availability tool."""

from __future__ import annotations

from datetime import datetime

from src.database.models import AppointmentSlot
from src.database.repository import PostgresRepository


def get_available_slots(
    repository: PostgresRepository,
    *,
    from_time: datetime,
    until_time: datetime | None = None,
    limit: int = 3,
) -> list[AppointmentSlot]:
    """Return only slots that exist in the database; never synthesize dates."""
    return repository.available_slots(
        from_time=from_time,
        until_time=until_time,
        limit=limit,
    )
