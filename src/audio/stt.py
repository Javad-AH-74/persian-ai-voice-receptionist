"""Transcribe Persian speech locally with Faster-Whisper."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
from typing import Any

from .audio_utils import inspect_wav, transcript_path_for


APPOINTMENT_PROMPT = "این یک مکالمه فارسی با منشی مطب پزشک برای گرفتن نوبت ویزیت است."
APPOINTMENT_HOTWORDS = (
    "سلام میخوام می‌خواهم برای شنبه یکشنبه دوشنبه سه‌شنبه چهارشنبه "
    "پنجشنبه جمعه نوبت بگیرم گرفتن مطب پزشک ویزیت"
)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_ROOT = PROJECT_ROOT / "models" / "stt"
_MODEL_FILES = (
    "config.json",
    "preprocessor_config.json",
    "model.bin",
    "tokenizer.json",
    "vocabulary.*",
)


class ModelNotCachedError(RuntimeError):
    """Raised when transcription would otherwise start a hidden model download."""


@dataclass(frozen=True)
class Transcription:
    text: str
    language: str
    language_probability: float
    duration_seconds: float


def _model_directory_name(model_name: str) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "--", model_name).strip(".-")
    if not safe_name:
        raise ValueError("Invalid Whisper model name.")
    return f"faster-whisper-{safe_name}"


def _is_complete_model(path: Path) -> bool:
    return path.is_dir() and (path / "config.json").is_file() and (path / "model.bin").is_file()


def resolve_model_path(
    model_name: str,
    *,
    model_root: str | Path = DEFAULT_MODEL_ROOT,
) -> Path:
    """Resolve a model without network access, preferring project-local files."""
    candidate = Path(model_name).expanduser()
    if candidate.is_absolute() or candidate.exists():
        resolved = candidate.resolve()
        if not _is_complete_model(resolved):
            raise FileNotFoundError(f"Incomplete Faster-Whisper model directory: {resolved}")
        return resolved

    project_model = Path(model_root).expanduser().resolve() / _model_directory_name(model_name)
    if _is_complete_model(project_model):
        return project_model

    try:
        from faster_whisper.utils import download_model
        cached: Path | None = Path(download_model(model_name, local_files_only=True)).resolve()
    except (ImportError, OSError, RuntimeError, ValueError):
        cached = None
    if cached is not None and _is_complete_model(cached):
        return cached

    raise ModelNotCachedError(
        f"Faster-Whisper model '{model_name}' is not fully downloaded. "
        f"Run: python -m src.audio.stt --download-model {model_name}"
    )


def download_stt_model(
    model_name: str,
    *,
    model_root: str | Path = DEFAULT_MODEL_ROOT,
) -> Path:
    """Download a model with visible progress into models/stt and support resuming."""
    # Xet's CDN has produced repeated DNS failures on the target Mac. Standard
    # Hugging Face HTTP downloads still resume and expose useful byte progress.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    try:
        from faster_whisper.utils import _MODELS
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python -m pip install faster-whisper") from exc

    if "/" in model_name:
        repo_id = model_name
    else:
        repo_id = _MODELS.get(model_name)
        if repo_id is None:
            choices = ", ".join(sorted(_MODELS))
            raise ValueError(f"Unknown Whisper model '{model_name}'. Choose one of: {choices}")

    destination = Path(model_root).expanduser().resolve() / _model_directory_name(model_name)
    if _is_complete_model(destination):
        print(f"Model is already downloaded: {destination}")
        return destination
    destination.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {repo_id} to {destination}", flush=True)
    print("Partial files are retained; rerun this command to resume if interrupted.", flush=True)
    downloaded = Path(
        snapshot_download(
            repo_id,
            local_dir=destination,
            allow_patterns=list(_MODEL_FILES),
            max_workers=4,
        )
    ).resolve()
    if not _is_complete_model(downloaded):
        raise RuntimeError(f"Model download finished but required files are missing: {downloaded}")
    return downloaded


def _load_model(model_name: str, device: str, compute_type: str) -> Any:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python -m pip install faster-whisper") from exc
    model_path = resolve_model_path(model_name)
    return WhisperModel(
        str(model_path),
        device=device,
        compute_type=compute_type,
        local_files_only=True,
    )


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
    parser.add_argument("wav_file", type=Path, nargs="?")
    parser.add_argument("--model", default="small")
    parser.add_argument(
        "--download-model",
        metavar="MODEL",
        help="Download a model with visible progress, then exit.",
    )
    parser.add_argument("--device", default="auto", choices=("auto", "cpu", "cuda"))
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        if args.download_model:
            model_path = download_stt_model(args.download_model)
            print(f"Model ready: {model_path}")
            return 0
        if args.wav_file is None:
            parser.error("wav_file is required unless --download-model is used")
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
    except KeyboardInterrupt:
        print("\nCancelled. Partial model files were kept; rerun the download command to resume.", file=sys.stderr)
        return 130
    print(result.text)
    print(f"Saved transcription to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
