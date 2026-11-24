"""Small, dependency-free WAV helpers used by the Day 1 audio pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import wave


@dataclass(frozen=True)
class WavInfo:
    path: Path
    channels: int
    sample_width: int
    sample_rate: int
    frame_count: int

    @property
    def duration_seconds(self) -> float:
        return self.frame_count / self.sample_rate


def inspect_wav(path: str | Path) -> WavInfo:
    """Validate a WAV file and return the properties needed by local models."""
    resolved = Path(path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"WAV file not found: {resolved}")
    if resolved.suffix.lower() != ".wav":
        raise ValueError(f"Expected a .wav file: {resolved.name}")
    try:
        with wave.open(str(resolved), "rb") as audio:
            info = WavInfo(
                path=resolved,
                channels=audio.getnchannels(),
                sample_width=audio.getsampwidth(),
                sample_rate=audio.getframerate(),
                frame_count=audio.getnframes(),
            )
    except (EOFError, wave.Error) as exc:
        raise ValueError(f"Invalid WAV file: {resolved}") from exc
    if info.frame_count == 0:
        raise ValueError(f"WAV file is empty: {resolved}")
    if info.channels < 1 or info.sample_rate <= 0:
        raise ValueError(f"WAV header is invalid: {resolved}")
    return info


def next_numbered_path(base: str | Path) -> Path:
    """Return the next unused numbered path without creating it."""
    base_path = Path(base).expanduser().resolve()
    base_path.parent.mkdir(parents=True, exist_ok=True)
    pattern = re.compile(re.escape(base_path.stem) + r"(\d+)" + re.escape(base_path.suffix))
    numbers = []
    for entry in base_path.parent.iterdir():
        match = pattern.fullmatch(entry.name)
        if match:
            numbers.append(int(match.group(1)))
    number = max(numbers, default=0) + 1
    while True:
        candidate = base_path.with_name(f"{base_path.stem}{number:03d}{base_path.suffix}")
        if not candidate.exists():
            return candidate
        number += 1


def transcript_path_for(audio_path: str | Path) -> Path:
    """Map recorde007.wav to transcription007.txt without overwriting it."""
    audio = Path(audio_path).expanduser().resolve()
    suffix = re.search(r"(\d+)$", audio.stem)
    stem = f"transcription{suffix.group(1)}" if suffix else f"transcription_{audio.stem}"
    destination = audio.with_name(f"{stem}.txt")
    if not destination.exists():
        return destination
    return next_numbered_path(destination)
