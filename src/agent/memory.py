"""Expiring Day 5 conversation memory backed by Redis or local memory."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import json
import os
from typing import Protocol

from .schemas import Intent


DEFAULT_REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
DEFAULT_SESSION_TTL_SECONDS = 60 * 60


class ConversationState(str, Enum):
    DETECT_INTENT = "detect_intent"
    COLLECT_NAME = "collect_name"
    COLLECT_PHONE = "collect_phone"
    SELECT_APPOINTMENT = "select_appointment"
    SELECT_SLOT = "select_slot"
    SELECT_NEW_SLOT = "select_new_slot"
    CONFIRM_BOOKING = "confirm_booking"
    DECLINED_BOOKING_OPTIONS = "declined_booking_options"
    CONFIRM_CANCELLATION = "confirm_cancellation"
    CONFIRM_RESCHEDULE = "confirm_reschedule"
    COMPLETED = "completed"
    HUMAN_HANDOFF = "human_handoff"


@dataclass
class ConversationSession:
    session_id: str
    state: ConversationState = ConversationState.DETECT_INTENT
    intent: Intent | None = None
    patient_name: str | None = None
    phone_number: str | None = None
    offered_slot_ids: list[int] = field(default_factory=list)
    offered_slot_labels: dict[str, str] = field(default_factory=dict)
    selected_slot_id: int | None = None
    offered_appointment_ids: list[int] = field(default_factory=list)
    offered_appointment_labels: dict[str, str] = field(default_factory=dict)
    selected_appointment_id: int | None = None
    patient_confirmed: bool = False
    operation_completed: bool = False
    end_call: bool = False
    turn_count: int = 0
    last_error: str | None = None

    def to_dict(self) -> dict[str, object]:
        payload = asdict(self)
        payload["state"] = self.state.value
        payload["intent"] = self.intent.value if self.intent else None
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ConversationSession":
        return cls(
            session_id=str(payload["session_id"]),
            state=ConversationState(str(payload.get("state", "detect_intent"))),
            intent=(
                Intent(str(payload["intent"])) if payload.get("intent") else None
            ),
            patient_name=_optional_text(payload.get("patient_name")),
            phone_number=_optional_text(payload.get("phone_number")),
            offered_slot_ids=_integer_list(payload.get("offered_slot_ids")),
            offered_slot_labels=_string_dict(payload.get("offered_slot_labels")),
            selected_slot_id=_optional_int(payload.get("selected_slot_id")),
            offered_appointment_ids=_integer_list(payload.get("offered_appointment_ids")),
            offered_appointment_labels=_string_dict(
                payload.get("offered_appointment_labels")
            ),
            selected_appointment_id=_optional_int(payload.get("selected_appointment_id")),
            patient_confirmed=payload.get("patient_confirmed") is True,
            operation_completed=payload.get("operation_completed") is True,
            end_call=payload.get("end_call") is True,
            turn_count=int(payload.get("turn_count", 0)),
            last_error=_optional_text(payload.get("last_error")),
        )

    def reset_operation(self, *, keep_identity: bool = True) -> None:
        name = self.patient_name if keep_identity else None
        phone = self.phone_number if keep_identity else None
        self.state = ConversationState.DETECT_INTENT
        self.intent = None
        self.patient_name = name
        self.phone_number = phone
        self.offered_slot_ids = []
        self.offered_slot_labels = {}
        self.selected_slot_id = None
        self.offered_appointment_ids = []
        self.offered_appointment_labels = {}
        self.selected_appointment_id = None
        self.patient_confirmed = False
        self.operation_completed = False
        self.end_call = False
        self.last_error = None


class SessionStore(Protocol):
    def load(self, session_id: str) -> ConversationSession | None: ...
    def save(self, session: ConversationSession) -> None: ...
    def delete(self, session_id: str) -> None: ...


class InMemorySessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, ConversationSession] = {}

    def load(self, session_id: str) -> ConversationSession | None:
        session = self._sessions.get(session_id)
        return ConversationSession.from_dict(session.to_dict()) if session else None

    def save(self, session: ConversationSession) -> None:
        self._sessions[session.session_id] = ConversationSession.from_dict(session.to_dict())

    def delete(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)


class RedisSessionStore:
    def __init__(
        self,
        url: str = DEFAULT_REDIS_URL,
        *,
        ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        try:
            import redis
        except ImportError as exc:
            raise RuntimeError(
                "Redis support is missing. Run: python -m pip install -r requirements-day5.txt"
            ) from exc
        self._client = redis.Redis.from_url(url, decode_responses=True)
        self._ttl_seconds = ttl_seconds

    @staticmethod
    def _key(session_id: str) -> str:
        return f"voice-receptionist:session:{session_id}"

    def ping(self) -> None:
        try:
            self._client.ping()
        except Exception as exc:
            raise RuntimeError(
                "Redis is unavailable. Start it with: docker compose up -d redis"
            ) from exc

    def load(self, session_id: str) -> ConversationSession | None:
        try:
            raw = self._client.get(self._key(session_id))
        except Exception as exc:
            raise RuntimeError("Could not read conversation memory from Redis.") from exc
        if raw is None:
            return None
        try:
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("Session payload is not an object.")
            return ConversationSession.from_dict(payload)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError("Stored conversation memory is invalid.") from exc

    def save(self, session: ConversationSession) -> None:
        try:
            self._client.setex(
                self._key(session.session_id),
                self._ttl_seconds,
                json.dumps(session.to_dict(), ensure_ascii=False),
            )
        except Exception as exc:
            raise RuntimeError("Could not save conversation memory to Redis.") from exc

    def delete(self, session_id: str) -> None:
        try:
            self._client.delete(self._key(session_id))
        except Exception as exc:
            raise RuntimeError("Could not clear conversation memory from Redis.") from exc


def _optional_text(value: object) -> str | None:
    return str(value) if value is not None else None


def _optional_int(value: object) -> int | None:
    return int(value) if value is not None else None


def _integer_list(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    return [int(item) for item in value]


def _string_dict(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {str(key): str(item) for key, item in value.items()}
