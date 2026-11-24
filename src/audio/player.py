"""Play a WAV file through the default local output device."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import wave

from .audio_utils import inspect_wav


def play_wav(path: str | Path, device: int | str | None = None) -> None:
    """Play a PCM WAV file and block until playback finishes."""
    info = inspect_wav(path)
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python -m pip install sounddevice") from exc
    with wave.open(str(info.path), "rb") as source:
        if source.getcomptype() != "NONE":
            raise ValueError("Only uncompressed PCM WAV files can be played.")
        dtype_by_width = {1: "uint8", 2: "int16", 4: "int32"}
        dtype = dtype_by_width.get(info.sample_width)
        if dtype is None:
            raise ValueError(f"Unsupported WAV sample width: {info.sample_width} bytes")
        audio = source.readframes(info.frame_count)
    with sd.RawOutputStream(
        samplerate=info.sample_rate,
        channels=info.channels,
        dtype=dtype,
        device=device,
    ) as stream:
        stream.write(audio)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav_file", type=Path)
    parser.add_argument("--device", help="Output device name or numeric ID.")
    args = parser.parse_args()
    device = int(args.device) if args.device and args.device.isdecimal() else args.device
    try:
        play_wav(args.wav_file, device=device)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Playback failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
