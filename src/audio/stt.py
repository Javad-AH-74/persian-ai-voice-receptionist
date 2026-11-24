"""Transcribe Persian speech locally with Faster-Whisper."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any

from .audio_utils import inspect_wav, transcript_path_for


APPOINTMENT_PROMPT = "این یک مکالمه فارسی با منشی مطب پزشک برای گرفتن نوبت ویزیت است."
APPOINTMENT_HOTWORDS = (
    "سلام میخوام می‌خواهم برای شنبه یکشنبه دوشنبه سه‌شنبه چهارشنبه "
    "پنجشنبه جمعه نوبت بگیرم گرفتن مطب پزشک ویزیت"
)


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str
    language_probability: float
    duration_seconds: float


def _load_model(model_name: str, device: str, compute_type: str) -> Any:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python -m pip install faster-whisper") from exc
    return WhisperModel(model_name, device=device, compute_type=compute_type)


def transcribe_persian(
    path: str | Path,
    *,
    model_name: str = "small",
    device: str = "auto",
    compute_type: str = "int8",
) -> Transcription:
    """Transcribe one local WAV, forcing Persian and enabling VAD filtering."""
    info = inspect_wav(path)
    model = _load_model(model_name, device, compute_type)
    segments, metadata = model.transcribe(
        str(info.path),
        language="fa",
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
        condition_on_previous_text=False,
        initial_prompt=APPOINTMENT_PROMPT,
        hotwords=APPOINTMENT_HOTWORDS,
    )
    text = " ".join(segment.text.strip() for segment in segments if segment.text.strip()).strip()
    if not text:
        raise ValueError("No Persian speech was recognized in the recording.")
    return Transcription(
        text=text,
        language=str(getattr(metadata, "language", "fa")),
        language_probability=float(getattr(metadata, "language_probability", 0.0)),
        duration_seconds=info.duration_seconds,
    )


def save_transcription(result: Transcription, destination: str | Path) -> Path:
    output = Path(destination).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as file:
        file.write(result.text + "\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav_file", type=Path)
    parser.add_argument("--model", default="small")
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "cuda"))
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        result = transcribe_persian(
            args.wav_file,
            model_name=args.model,
            device=args.device,
            compute_type=args.compute_type,
        )
        output = save_transcription(result, args.output or transcript_path_for(args.wav_file))
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Transcription failed: {exc}", file=sys.stderr)
        return 1
    print(result.text)
    print(f"Saved transcription to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
