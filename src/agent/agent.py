"""Day 3 conversational Persian receptionist using Ollama structured output."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from typing import Any

from .llm import OllamaClient, OllamaConfig, OllamaError
from .schemas import AgentAnalysis, Intent


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?98|0098|0)?9(?:[\s\-]?\d){9}(?!\d)")
EMERGENCY_WORDS = (
    "اورژانس", "درد قفسه سینه", "نفس نمی", "تنگی نفس", "بیهوش", "خونریزی شدید",
    "سکته", "خودکشی", "خطر جانی",
)
NON_NAME_WORDS = {
    "نوبت", "وقت", "ویزیت", "میخواهم", "میخوام", "می‌خواهم", "می‌خوام",
    "شماره", "تلفن", "موبایل", "بله", "خیر", "نه", "سلام", "لغو", "تغییر",
}
ARABIC_TO_PERSIAN = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک"})


@dataclass(frozen=True)
class AgentTurn:
    analysis: AgentAnalysis
    backend: str
    warning: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "backend": self.backend,
            "warning": self.warning,
            "analysis": self.analysis.to_dict(),
        }


class PersianReceptionistAgent:
    """Keep small per-call context while leaving booking to later project days."""

    def __init__(
        self,
        client: OllamaClient | None = None,
        *,
        fallback_on_error: bool = True,
    ) -> None:
        self.client = client or OllamaClient()
        self.fallback_on_error = fallback_on_error
        self.patient_name: str | None = None
        self.phone_number: str | None = None

    def handle(self, text: str) -> AgentTurn:
        if not text.strip():
            raise ValueError("Patient text cannot be empty.")
        try:
            analysis = self.client.analyze(
                text,
                known_name=self.patient_name,
                known_phone=self.phone_number,
            )
            backend = f"ollama:{self.client.config.model}"
            warning = None
        except OllamaError as exc:
            if not self.fallback_on_error:
                raise
            analysis = rule_based_analysis(text)
            backend = "rules-fallback"
            warning = str(exc)
        analysis = apply_safety_overrides(text, analysis)
        if analysis.patient_name:
            self.patient_name = analysis.patient_name
        if analysis.phone_number:
            self.phone_number = normalize_phone(analysis.phone_number) or analysis.phone_number
        return AgentTurn(analysis=analysis, backend=backend, warning=warning)


def normalize_phone(value: str) -> str | None:
    digits = re.sub(r"\D", "", value.translate(PERSIAN_DIGITS))
    if digits.startswith("0098"):
        digits = "0" + digits[4:]
    elif digits.startswith("98"):
        digits = "0" + digits[2:]
    if len(digits) == 10 and digits.startswith("9"):
        digits = "0" + digits
    return digits if len(digits) == 11 and digits.startswith("09") else None


def extract_phone(text: str) -> str | None:
    normalized = text.translate(PERSIAN_DIGITS)
    match = PHONE_PATTERN.search(normalized)
    return normalize_phone(match.group(0)) if match else None


def extract_name(text: str) -> str | None:
    patterns = (
        r"(?:اسمم|نامم)\s+([آ-ی]+(?:\s+[آ-ی]+){0,2}?)(?=\s+(?:است|هست)|[،,.؟?!]|$)",
        r"(?:^|[،,.؟?!]\s*)من\s+([آ-ی]+(?:\s+[آ-ی]+){0,2}?)\s+هستم(?:\s|[،,.؟?!]|$)",
        r"(?:^|[،,.؟?!]\s*)([آ-ی]+(?:\s+[آ-ی]+){1,2}?)\s+هستم(?:\s|[،,.؟?!]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            candidate = match.group(1).strip()
            if candidate not in {"نوبت", "وقت", "بله", "خیر"}:
                return candidate
    cleaned = text.translate(ARABIC_TO_PERSIAN).strip()
    cleaned = re.sub(r"^[،,.؟?!\s]+|[،,.؟?!\s]+$", "", cleaned)
    cleaned = re.sub(r"^من\s+", "", cleaned)
    cleaned = " ".join(cleaned.split())
    if re.fullmatch(r"[آ-ی]+(?:\s+[آ-ی]+){1,3}", cleaned):
        words = set(cleaned.split())
        if not words.intersection(NON_NAME_WORDS):
            return cleaned
    return None


def rule_based_analysis(text: str) -> AgentAnalysis:
    """Conservative offline fallback; it never invents unavailable data."""
    normalized = text.translate(PERSIAN_DIGITS)
    phone = extract_phone(text)
    urgent = any(word in text for word in EMERGENCY_WORDS)
    human_request = any(word in text for word in ("اپراتور", "منشی", "انسان"))
    if urgent:
        intent = None
    elif any(word in text for word in ("لغو", "کنسل")):
        intent = Intent.CANCEL_APPOINTMENT
    elif any(word in text for word in ("جابجا", "جابه‌جا", "تغییر نوبت")):
        intent = Intent.RESCHEDULE_APPOINTMENT
    elif any(word in text for word in ("نوبت", "وقت", "ویزیت")):
        intent = Intent.BOOK_APPOINTMENT
    else:
        intent = None
    confirmation: bool | None = None
    if re.search(r"(?:^|\s)(?:بله|آره|تأیید|تایید)(?:\s|[.!؟?]|$)", text):
        confirmation = True
    elif re.search(r"(?:^|\s)(?:نه|خیر)(?:\s|[.!؟?]|$)", text):
        confirmation = False
    name = extract_name(text)
    if urgent:
        reply = "اگر وضعیت خطرناک یا فوری است، همین حالا با اورژانس ۱۱۵ تماس بگیرید. برای ارتباط با مسئول مطب هم منتظر بمانید."
    elif human_request:
        reply = "حتماً، درخواست ارتباط با منشی ثبت شد. لطفاً منتظر بمانید."
    elif intent is Intent.BOOK_APPOINTMENT and not name:
        reply = "حتماً. لطفاً نام و نام خانوادگی‌تون رو بفرمایید."
    elif intent is Intent.BOOK_APPOINTMENT and not phone:
        reply = "ممنون. لطفاً شماره تماستون رو هم بفرمایید."
    elif intent is Intent.BOOK_APPOINTMENT:
        reply = "ممنون. درخواست نوبت شما دریافت شد؛ در مرحله بعد زمان‌های خالی بررسی می‌شن."
    else:
        reply = "متوجه شدم. لطفاً بفرمایید برای گرفتن، لغو یا تغییر نوبت تماس گرفتید؟"
    return AgentAnalysis(
        intent=intent,
        patient_name=name,
        phone_number=phone,
        requested_date=None,
        requested_time=None,
        confirmation=confirmation,
        needs_human=urgent or human_request,
        urgent=urgent,
        confidence=0.95 if urgent or phone else 0.65,
        assistant_reply=reply,
    )


def apply_safety_overrides(text: str, analysis: AgentAnalysis) -> AgentAnalysis:
    urgent = any(word in text for word in EMERGENCY_WORDS)
    phone = extract_phone(text) or normalize_phone(analysis.phone_number or "")
    name = extract_name(text) or analysis.patient_name
    payload = analysis.to_dict()
    payload["phone_number"] = phone
    payload["patient_name"] = name
    if urgent:
        payload.update({
            "intent": None,
            "urgent": True,
            "needs_human": True,
            "assistant_reply": (
                "اگر وضعیت خطرناک یا فوری است، همین حالا با اورژانس ۱۱۵ تماس بگیرید. "
                "برای ارتباط با مسئول مطب هم منتظر بمانید."
            ),
        })
    return AgentAnalysis.from_dict(payload)


def _patient_text_from_args(args: argparse.Namespace) -> str | None:
    if args.file:
        from src.audio.stt import transcribe_persian

        result = transcribe_persian(
            args.file.expanduser().resolve(),
            model_name=args.stt_model,
            compute_type=args.compute_type,
        )
        print(f"Patient: {result.text}")
        return result.text
    if args.record is not None:
        from src.audio.recorder import record_audio
        from src.audio.stt import transcribe_persian

        wav = record_audio(duration=args.record)
        result = transcribe_persian(wav, model_name=args.stt_model, compute_type=args.compute_type)
        print(f"Patient: {result.text}")
        return result.text
    return args.text


def _emit_turn(turn: AgentTurn, *, as_json: bool, speak: bool) -> None:
    if turn.warning:
        print(f"Warning: {turn.warning}\nUsing conservative offline rules.", file=sys.stderr)
    if as_json:
        print(json.dumps(turn.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"Assistant: {turn.analysis.assistant_reply}")
        intent = turn.analysis.intent.value if turn.analysis.intent is not None else "null"
        print(f"Intent: {intent} | Backend: {turn.backend}")
    if speak:
        from src.audio.tiny_ava import TinyAvaTTS

        output = TinyAvaTTS().synthesize(turn.analysis.assistant_reply)
        print(f"Speech: {output}")
        from src.audio.player import play_wav

        play_wav(output)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("text", nargs="?", help="One Persian patient utterance.")
    source.add_argument("--file", type=Path, help="Transcribe a WAV before sending it to the agent.")
    source.add_argument("--record", type=float, nargs="?", const=5.0, help="Record N seconds (default 5).")
    parser.add_argument("--model", default=OllamaConfig().model)
    parser.add_argument("--host", default=OllamaConfig().host)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--stt-model", default="medium")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--json", action="store_true", help="Print the complete structured result.")
    parser.add_argument("--speak", action="store_true", help="Synthesize and play the response with tiny-ava.")
    parser.add_argument("--no-fallback", action="store_true", help="Fail if Ollama is unavailable.")
    parser.add_argument("--check", action="store_true", help="List locally installed Ollama models.")
    args = parser.parse_args()
    client = OllamaClient(OllamaConfig(args.model, args.host, args.timeout))
    try:
        if args.check:
            models = client.list_models()
            print("Ollama models:", *(models or ["(none installed)"]), sep="\n- ")
            return 0
        agent = PersianReceptionistAgent(client, fallback_on_error=not args.no_fallback)
        patient_text = _patient_text_from_args(args)
        if patient_text is not None:
            _emit_turn(agent.handle(patient_text), as_json=args.json, speak=args.speak)
            return 0
        print("Assistant: سلام، وقتتون بخیر. من دستیار هوشمند مطب هستم. چطور می‌تونم کمکتون کنم؟")
        print("برای خروج /exit را وارد کنید.")
        while True:
            patient_text = input("Patient: ").strip()
            if patient_text in {"/exit", "/quit"}:
                break
            if patient_text:
                _emit_turn(agent.handle(patient_text), as_json=args.json, speak=args.speak)
    except (FileNotFoundError, OllamaError, RuntimeError, ValueError) as exc:
        print(f"Day 3 agent failed: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nDay 3 agent stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
