"""Validated structured output shared by the Day 3 agent and Ollama."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum
import json
from typing import Any


class Intent(str, Enum):
    BOOK_APPOINTMENT = "book_appointment"
    CANCEL_APPOINTMENT = "cancel_appointment"
    RESCHEDULE_APPOINTMENT = "reschedule_appointment"


@dataclass(frozen=True)
class AgentAnalysis:
    """One strictly validated interpretation of a Persian patient turn."""

    intent: Intent | None
    patient_name: str | None
    phone_number: str | None
    requested_date: str | None
    requested_time: str | None
    confirmation: bool | None
    needs_human: bool
    urgent: bool
    confidence: float
    assistant_reply: str

    @classmethod
    def json_schema(cls) -> dict[str, Any]:
        nullable_string = {"anyOf": [{"type": "string"}, {"type": "null"}]}
        return {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "intent", "patient_name", "phone_number", "requested_date",
                "requested_time", "confirmation", "needs_human", "urgent",
                "confidence", "assistant_reply",
            ],
            "properties": {
                "intent": {
                    "anyOf": [
                        {"type": "string", "enum": [item.value for item in Intent]},
                        {"type": "null"},
                    ]
                },
                "patient_name": nullable_string,
                "phone_number": nullable_string,
                "requested_date": nullable_string,
                "requested_time": nullable_string,
                "confirmation": {"anyOf": [{"type": "boolean"}, {"type": "null"}]},
                "needs_human": {"type": "boolean"},
                "urgent": {"type": "boolean"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "assistant_reply": {"type": "string", "minLength": 1},
            },
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AgentAnalysis":
        expected = set(cls.json_schema()["required"])
        keys = set(payload)
        if keys != expected:
            missing = sorted(expected - keys)
            extra = sorted(keys - expected)
            raise ValueError(f"Invalid structured output keys; missing={missing}, extra={extra}")
        if payload["intent"] is None:
            intent = None
        else:
            try:
                intent = Intent(payload["intent"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Unsupported intent: {payload.get('intent')!r}") from exc
        for key in ("patient_name", "phone_number", "requested_date", "requested_time"):
            if payload[key] is not None and not isinstance(payload[key], str):
                raise ValueError(f"{key} must be a string or null.")
        confirmation = payload["confirmation"]
        if confirmation is not None and not isinstance(confirmation, bool):
            raise ValueError("confirmation must be true, false, or null.")
        if type(payload["needs_human"]) is not bool or type(payload["urgent"]) is not bool:
            raise ValueError("needs_human and urgent must be booleans.")
        confidence = payload["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("confidence must be a number.")
        confidence = float(confidence)
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1.")
        reply = payload["assistant_reply"]
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("assistant_reply must be a non-empty Persian string.")
        return cls(
            intent=intent,
            patient_name=_clean_optional(payload["patient_name"]),
            phone_number=_clean_optional(payload["phone_number"]),
            requested_date=_clean_optional(payload["requested_date"]),
            requested_time=_clean_optional(payload["requested_time"]),
            confirmation=confirmation,
            needs_human=payload["needs_human"],
            urgent=payload["urgent"],
            confidence=confidence,
            assistant_reply=reply.strip(),
        )

    @classmethod
    def from_json(cls, raw: str) -> "AgentAnalysis":
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("The LLM response is not valid JSON.") from exc
        if not isinstance(payload, dict):
            raise ValueError("The LLM response must be a JSON object.")
        return cls.from_dict(payload)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["intent"] = self.intent.value if self.intent is not None else None
        return payload

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)


def _clean_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None
