"""Database configuration and lazy psycopg connection creation."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Any


DEFAULT_DATABASE_URL = "postgresql://receptionist:receptionist@127.0.0.1:5432/voice_receptionist"


@dataclass(frozen=True)
class DatabaseSettings:
    url: str = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    connect_timeout_seconds: int = 5


def connect(database_url: str | None = None, *, timeout_seconds: int = 5) -> Any:
    """Open a PostgreSQL connection with dictionary rows and safe defaults."""
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError(
            "Missing PostgreSQL driver. Run: python -m pip install -r requirements-day4.txt"
        ) from exc
    url = database_url or DatabaseSettings().url
    return psycopg.connect(
        url,
        connect_timeout=timeout_seconds,
        row_factory=dict_row,
        application_name="persian-voice-receptionist",
    )
