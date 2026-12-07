"""Day 5 Redis-backed state machine for complete appointment conversations."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from src.database.repository import PostgresRepository
from .agent import PersianReceptionistAgent
from .llm import OllamaClient, OllamaConfig, OllamaError
from .memory import (
    DEFAULT_REDIS_URL,
    DEFAULT_SESSION_TTL_SECONDS,
    InMemorySessionStore,
    RedisSessionStore,
)
from .state_machine import AppointmentStateMachine, OrchestrationTurn


def _patient_text(args: argparse.Namespace) -> str | None:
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
        result = transcribe_persian(
            wav,
            model_name=args.stt_model,
            compute_type=args.compute_type,
        )
        print(f"Patient: {result.text}")
        return result.text
    return args.text


def _speak_text(text: str, tts=None) -> None:
    from src.audio.player import play_wav
    from src.audio.tiny_ava import TinyAvaTTS

    speaker = tts or TinyAvaTTS()
    output = speaker.synthesize(text)
    print(f"Speech: {output}")
    play_wav(output)


def _emit(
    turn: OrchestrationTurn,
    *,
    as_json: bool,
    speak: bool,
    tts=None,
) -> None:
    if turn.warning:
        print(f"Warning: {turn.warning}\nUsing conservative offline rules.", file=sys.stderr)
    if as_json:
        print(json.dumps(turn.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"Assistant: {turn.reply}")
        print(
            f"State: {turn.state.value} | Tool: {turn.tool or 'none'} | "
            f"Backend: {turn.backend}"
        )
    if speak:
        _speak_text(turn.reply, tts)


def _voice_call(
    machine: AppointmentStateMachine,
    args: argparse.Namespace,
) -> None:
    from src.audio.recorder import record_audio
    from src.audio.stt import transcribe_persian
    from src.audio.tiny_ava import TinyAvaTTS

    if args.turn_seconds <= 0:
        raise ValueError("--turn-seconds must be greater than zero.")
    speaker = TinyAvaTTS()
    greeting = machine.greeting(args.session_id)
    print(f"Assistant: {greeting}")
    _speak_text(greeting, speaker)
    print("تماس صوتی شروع شد. برای پایان دادن Ctrl+C را بزنید.")
    while True:
        print(f"Listening for {args.turn_seconds:g} seconds...", flush=True)
        wav = record_audio(duration=args.turn_seconds)
        try:
            result = transcribe_persian(
                wav,
                model_name=args.stt_model,
                compute_type=args.compute_type,
            )
        except ValueError:
            retry = "صداتون واضح نبود. لطفاً دوباره بفرمایید."
            print(f"Assistant: {retry}")
            _speak_text(retry, speaker)
            continue
        print(f"Patient: {result.text}")
        turn = machine.handle(args.session_id, result.text)
        _emit(turn, as_json=args.json, speak=True, tts=speaker)
        if turn.end_call:
            break


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("text", nargs="?", help="One Persian patient utterance.")
    source.add_argument("--file", type=Path, help="Transcribe a WAV for this turn.")
    source.add_argument(
        "--record", type=float, nargs="?", const=5.0,
        help="Record N seconds for this turn (default 5).",
    )
    source.add_argument(
        "--voice",
        action="store_true",
        help="Run a continuous microphone-to-speech call.",
    )
    parser.add_argument("--session-id", default="local-demo")
    parser.add_argument("--reset", action="store_true", help="Clear this session first.")
    parser.add_argument("--in-memory", action="store_true", help="Do not use Redis.")
    parser.add_argument("--redis-url", default=DEFAULT_REDIS_URL)
    parser.add_argument("--session-ttl", type=int, default=DEFAULT_SESSION_TTL_SECONDS)
    parser.add_argument("--database-url")
    parser.add_argument("--timezone", default="Asia/Tehran")
    parser.add_argument("--model", default=OllamaConfig().model)
    parser.add_argument("--host", default=OllamaConfig().host)
    parser.add_argument("--timeout", type=float, default=90.0)
    parser.add_argument("--stt-model", default="medium")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--speak", action="store_true")
    parser.add_argument(
        "--turn-seconds",
        type=float,
        default=8.0,
        help="Seconds to listen for each patient turn in voice mode (default 8).",
    )
    parser.add_argument("--no-fallback", action="store_true")
    args = parser.parse_args()
    try:
        if args.in_memory:
            memory = InMemorySessionStore()
        else:
            memory = RedisSessionStore(args.redis_url, ttl_seconds=args.session_ttl)
            memory.ping()
        client = OllamaClient(OllamaConfig(args.model, args.host, args.timeout))
        machine = AppointmentStateMachine(
            agent=PersianReceptionistAgent(
                client, fallback_on_error=not args.no_fallback
            ),
            repository=PostgresRepository(args.database_url),
            memory=memory,
            timezone=ZoneInfo(args.timezone),
        )
        if args.reset:
            machine.reset(args.session_id)
            if (
                args.text is None
                and args.file is None
                and args.record is None
                and not args.voice
                and not args.speak
            ):
                print(f"Cleared Day 5 session: {args.session_id}")
                return 0
        if args.voice or (
            args.speak
            and args.text is None
            and args.file is None
            and args.record is None
        ):
            _voice_call(machine, args)
            return 0
        patient_text = _patient_text(args)
        if patient_text is not None:
            _emit(
                machine.handle(args.session_id, patient_text),
                as_json=args.json,
                speak=args.speak,
            )
            return 0
        print(f"Assistant: {machine.greeting(args.session_id)}")
        print("برای پاک کردن حافظه /reset و برای خروج /exit را وارد کنید.")
        while True:
            patient_text = input("Patient: ").strip()
            if patient_text in {"/exit", "/quit"}:
                break
            if patient_text == "/reset":
                machine.reset(args.session_id)
                print(f"Assistant: {machine.greeting(args.session_id)}")
            elif patient_text:
                turn = machine.handle(args.session_id, patient_text)
                _emit(turn, as_json=args.json, speak=args.speak)
                if turn.end_call:
                    break
    except (FileNotFoundError, OllamaError, RuntimeError, ValueError) as exc:
        print(f"Day 5 orchestration failed: {exc}", file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\nDay 5 orchestration stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
