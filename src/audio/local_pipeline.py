"""Run the complete Day 1 local Persian audio pipeline."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .audio_utils import transcript_path_for
from .player import play_wav
from .recorder import DEFAULT_OUTPUT, record_audio
from .stt import save_transcription, transcribe_persian
from .vad import detect_speech


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--file", type=Path, help="Use an existing WAV instead of recording.")
    source.add_argument("--duration", type=float, default=5.0, help="Recording length in seconds.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--sample-rate", type=int, default=16000)
    parser.add_argument("--device", help="Microphone device name or ID.")
    parser.add_argument("--model", default="small")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--play", action="store_true", help="Play the WAV before transcription.")
    parser.add_argument("--skip-vad", action="store_true")
    args = parser.parse_args()
    device = int(args.device) if args.device and args.device.isdecimal() else args.device
    try:
        wav = args.file.expanduser().resolve() if args.file else record_audio(
            args.output, args.duration, args.sample_rate, device
        )
        print(f"Audio: {wav}", flush=True)
        if args.play:
            play_wav(wav)
        if not args.skip_vad:
            segments = detect_speech(wav)
            if not segments:
                raise ValueError("No speech detected; transcription was skipped.")
            spoken = sum(segment.duration_seconds for segment in segments)
            print(f"Speech: {len(segments)} segment(s), {spoken:.2f}s total", flush=True)
        result = transcribe_persian(wav, model_name=args.model, compute_type=args.compute_type)
        transcript = save_transcription(result, transcript_path_for(wav))
        print(f"Persian transcript: {result.text}")
        print(f"Transcript: {transcript}")
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Day 1 pipeline failed: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nDay 1 pipeline cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
