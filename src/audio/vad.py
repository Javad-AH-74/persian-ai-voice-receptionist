"""Detect Persian speech regions locally with Silero VAD."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Any
import warnings
import wave

from .audio_utils import inspect_wav


@dataclass(frozen=True)
class SpeechSegment:
    start_seconds: float
    end_seconds: float

    @property
    def duration_seconds(self) -> float:
        return self.end_seconds - self.start_seconds


def _load_waveform(path: Path, target_rate: int = 16000) -> Any:
    """Decode PCM WAV locally and return a mono float tensor for Silero."""
    try:
        import numpy as np
        import torch
    except ImportError as exc:
        raise RuntimeError("Silero VAD requires numpy and torch.") from exc
    with wave.open(str(path), "rb") as source:
        if source.getcomptype() != "NONE":
            raise ValueError("Silero input must be an uncompressed PCM WAV file.")
        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        raw = source.readframes(source.getnframes())
    if sample_width == 1:
        samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 2:
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported PCM sample width: {sample_width} bytes")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if sample_rate != target_rate:
        output_length = max(1, round(len(samples) * target_rate / sample_rate))
        positions = np.linspace(0, len(samples) - 1, output_length)
        samples = np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)
    return torch.from_numpy(np.ascontiguousarray(samples, dtype=np.float32))


def detect_speech(
    path: str | Path,
    *,
    threshold: float = 0.5,
    min_speech_ms: int = 250,
    min_silence_ms: int = 300,
) -> list[SpeechSegment]:
    """Return speech timestamps for a WAV file using the local Silero model."""
    info = inspect_wav(path)
    if not 0 < threshold < 1:
        raise ValueError("threshold must be between 0 and 1")
    try:
        from silero_vad import get_speech_timestamps, load_silero_vad
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python -m pip install silero-vad") from exc
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"`torch\.jit\.load` is deprecated.*",
            category=FutureWarning,
        )
        model = load_silero_vad()
    waveform = _load_waveform(info.path)
    timestamps: list[dict[str, Any]] = get_speech_timestamps(
        waveform,
        model,
        sampling_rate=16000,
        threshold=threshold,
        min_speech_duration_ms=min_speech_ms,
        min_silence_duration_ms=min_silence_ms,
        return_seconds=True,
    )
    return [SpeechSegment(float(item["start"]), float(item["end"])) for item in timestamps]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav_file", type=Path)
    parser.add_argument("--threshold", type=float, default=0.5)
    args = parser.parse_args()
    try:
        segments = detect_speech(args.wav_file, threshold=args.threshold)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"VAD failed: {exc}", file=sys.stderr)
        return 1
    if not segments:
        print("No speech detected.")
        return 2
    for number, segment in enumerate(segments, start=1):
        print(f"{number}: {segment.start_seconds:.2f}s - {segment.end_seconds:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
