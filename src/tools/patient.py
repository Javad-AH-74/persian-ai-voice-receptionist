"""Patient lookup and creation tools."""

from __future__ import annotations

from src.database.models import Patient
from src.database.repository import PostgresRepository
from .validation import normalize_iranian_mobile


def find_patient(repository: PostgresRepository, phone: str) -> Patient | None:
    return repository.find_patient(normalize_iranian_mobile(phone))


def create_patient(repository: PostgresRepository, full_name: str, phone: str) -> Patient:
    return repository.get_or_create_patient(full_name, normalize_iranian_mobile(phone))
