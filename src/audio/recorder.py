"""Record the default microphone to a mono, 16-bit WAV file.

Install dependencies:   python3 -m pip install sounddevice requests
Record five seconds:    python3 src/audio/recorder.py
Record until Ctrl+C:    python3 src/audio/recorder.py --duration 0

On macOS, allow microphone access for your terminal or IDE when prompted.
Access can also be enabled in System Settings > Privacy & Security > Microphone.
"""

from __future__ import annotations

import argparse
import getpass
import json
import math
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, BinaryIO
from urllib.parse import quote, urlparse
import wave


DEFAULT_OUTPUT = Path(__file__).resolve().parents[2] / "data" / "recorde.wav"
METIS_GENERATION_URL = "https://platform-api.metisai.ir/api/v2/generate"
TRANSCRIPTION_PROVIDER = "elevenlabs"
TRANSCRIPTION_MODEL = "scribe_v2"
TRANSCRIPTION_OPERATION = "STT"
TRANSCRIPTION_TIMEOUT_SECONDS = 300
POLL_INTERVAL_SECONDS = 2

try:
    # Works when imported as part of src.audio.
    from .upload import upload_wav
except ImportError:
    # Works when run directly: python src/audio/recorder.py
    from upload import upload_wav


def _metis_error_detail(response: object) -> str:
    """Extract a safe, useful error message from a Metis HTTP response."""
    message = ""
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = str(error.get("message") or error.get("detail") or "")
        elif isinstance(error, str):
            message = error
        if not message:
            message = str(payload.get("detail") or payload.get("message") or "")
    if not message:
        message = str(getattr(response, "text", "")).strip()
    message = " ".join(message.split())
    return message[:500]


def _find_transcript(payload: Any) -> str | None:
    """Find transcript text in common Metis/ElevenLabs response wrappers."""
    if isinstance(payload, dict):
        for key in ("text", "transcript", "transcription"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        # Metis may wrap the provider result in one or more of these fields.
        for key in (
            "result",
            "data",
            "output",
            "response",
            "content",
            "outputs",
            "generation",
            "generations",
            "rawResponse",
        ):
            if key in payload:
                transcript = _find_transcript(payload[key])
                if transcript:
                    return transcript
    elif isinstance(payload, list):
        for item in payload:
            transcript = _find_transcript(item)
            if transcript:
                return transcript
    elif isinstance(payload, str) and payload.strip():
        value = payload.strip()
        if value[:1] in ("{", "["):
            try:
                decoded = json.loads(value)
            except ValueError:
                pass
            else:
                transcript = _find_transcript(decoded)
                if transcript:
                    return transcript
        return value
    return None


def _response_fields(payload: Any) -> str:
    """Describe an unexpected response without printing patient-audio URLs."""
    if isinstance(payload, dict):
        return ", ".join(sorted(str(key) for key in payload)) or "(none)"
    return type(payload).__name__


def _job_ids(payload: Any) -> list[str]:
    """Return plausible Metis job IDs from the generation response."""
    job_ids: list[str] = []
    if isinstance(payload, dict):
        value = payload.get("id")
        if isinstance(value, (str, int)) and str(value).strip():
            job_ids.append(str(value).strip())
        generations = payload.get("generations")
        if isinstance(generations, list):
            for generation in generations:
                if isinstance(generation, dict):
                    value = generation.get("id")
                    if isinstance(value, (str, int)) and str(value).strip():
                        job_ids.append(str(value).strip())
    return list(dict.fromkeys(job_ids))


def _is_safe_metis_url(url: str) -> bool:
    """Only send the API key to Metis's fixed HTTPS API host."""
    parsed = urlparse(url)
    return parsed.scheme == "https" and parsed.hostname == "platform-api.metisai.ir"


def _job_status_urls(payload: Any, location: str | None) -> list[str]:
    """Build status URLs, preferring the URL returned by Metis itself."""
    urls: list[str] = []
    if location and _is_safe_metis_url(location):
        urls.append(location)

    api_root = METIS_GENERATION_URL.rsplit("/", 1)[0]
    for job_id in _job_ids(payload):
        encoded_id = quote(job_id, safe="")
        urls.extend(
            (
                f"{METIS_GENERATION_URL}/{encoded_id}",
                f"{api_root}/generations/{encoded_id}",
                f"{api_root}/generation/{encoded_id}",
                f"{METIS_GENERATION_URL}/status/{encoded_id}",
            )
        )
    return list(dict.fromkeys(urls))


def _wait_for_transcript(
    initial_payload: Any,
    location: str | None,
    api_key: str,
    requests_module: Any,
    timeout_seconds: int = TRANSCRIPTION_TIMEOUT_SECONDS,
) -> str:
    """Poll a Metis asynchronous generation job until transcript text is ready."""
    transcript = _find_transcript(initial_payload)
    if transcript:
        return transcript

    status_urls = _job_status_urls(initial_payload, location)
    if not status_urls:
        raise RuntimeError(
            "Metis returned a background job without an ID or status URL. "
            f"Response fields: {_response_fields(initial_payload)}."
        )

    headers = {"Authorization": f"Bearer {api_key.strip()}"}
    deadline = time.monotonic() + timeout_seconds
    selected_url: str | None = None
    last_status = ""

    while time.monotonic() < deadline:
        urls_to_try = [selected_url] if selected_url else status_urls
        payload = None
        for status_url in urls_to_try:
            try:
                response = requests_module.get(
                    status_url,
                    headers=headers,
                    timeout=(15, 60),
                )
            except requests_module.RequestException:
                raise RuntimeError("Could not check the Metis transcription job status.") from None

            with response:
                if response.status_code in (404, 405) and selected_url is None:
                    continue
                if not response.ok:
                    detail = _metis_error_detail(response)
                    suffix = f" API message: {detail}" if detail else ""
                    raise RuntimeError(
                        f"Metis job-status request returned HTTP {response.status_code}.{suffix}"
                    )
                try:
                    payload = response.json()
                except ValueError:
                    raise RuntimeError("Metis job-status endpoint returned invalid JSON.") from None
            selected_url = status_url
            break

        if payload is None:
            raise RuntimeError(
                "Metis returned a background job, but none of its known job-status routes "
                "were available. Copy the status-request curl from the Metis Generations page."
            )

        transcript = _find_transcript(payload)
        status = str(payload.get("status", "")).strip().upper() if isinstance(payload, dict) else ""
        if status and status != last_status:
            percentage = payload.get("percentage") if isinstance(payload, dict) else None
            progress = f" ({percentage}%)" if percentage is not None else ""
            print(f"Metis transcription status: {status}{progress}", flush=True)
            last_status = status

        if transcript:
            return transcript
        if status in {"FAILED", "ERROR", "CANCELLED", "CANCELED", "REJECTED"}:
            error = payload.get("error") if isinstance(payload, dict) else None
            detail = f" Error: {error}" if error else ""
            raise RuntimeError(f"Metis transcription job ended with status {status}.{detail}")
        if status in {"SUCCESS", "SUCCEEDED", "COMPLETED", "FINISHED", "DONE"}:
            raise RuntimeError(
                f"Metis transcription job finished with status {status}, but its response "
                f"contained no transcript text. Response fields: {_response_fields(payload)}."
            )

        time.sleep(POLL_INTERVAL_SECONDS)

    raise RuntimeError(
        f"Metis transcription was still running after {timeout_seconds} seconds. "
        "The WAV remains saved; retry later with --transcribe-file."
    )


def transcribe_audio(
    audio_path: Path,
    api_key: str,
    transcript_path: Path | None = None,
    model: str = TRANSCRIPTION_MODEL,
) -> Path:
    """Upload a WAV, transcribe it with Metis Generations, and save the text."""
    model = model.strip()
    if not model:
        raise ValueError("A Metis transcription model is required.")
    if transcript_path is None:
        number = re.search(r"(\d+)$", audio_path.stem)
        name = f"transcription{number.group(1)}" if number else f"transcription_{audio_path.stem}"
        transcript_path = audio_path.with_name(f"{name}.txt")
    transcript_path = transcript_path.expanduser().resolve()
    if transcript_path.exists():
        raise FileExistsError(f"Transcript already exists: {transcript_path}. Use --transcript to choose another filename.")
    if not api_key.strip():
        raise ValueError("A Metis API key is required.")
    with wave.open(str(audio_path), "rb") as audio:
        if audio.getnframes() == 0:
            raise ValueError("The recording is empty.")
        if audio.getsampwidth() != 2:
            raise ValueError("Unsupported audio format. Record using --sample-rate 16000.")
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python3 -m pip install requests") from exc
    print("Uploading WAV to Metis storage...", flush=True)
    uploaded_url = upload_wav(audio_path, api_key)

    request_body = {
        "model": {
            "name": TRANSCRIPTION_PROVIDER,
            "model": model,
        },
        "operation": TRANSCRIPTION_OPERATION,
        "args": {
            "file": uploaded_url,
        },
    }
    try:
        response = requests.post(
            METIS_GENERATION_URL,
            headers={
                "Authorization": f"Bearer {api_key.strip()}",
                "Content-Type": "application/json",
            },
            json=request_body,
            timeout=(15, 300),
        )
    except requests.RequestException:
        raise RuntimeError("Could not reach the Metis Generations endpoint. Check your connection.") from None
    with response:
        if not response.ok:
            detail = _metis_error_detail(response)
            suffix = f" API message: {detail}" if detail else ""
            raise RuntimeError(
                f"Metis returned HTTP {response.status_code} for "
                f"'{TRANSCRIPTION_PROVIDER}/{model}' operation '{TRANSCRIPTION_OPERATION}'.{suffix}"
            )
        try:
            payload = response.json()
        except ValueError:
            raise RuntimeError("Metis returned invalid JSON.") from None
        location = response.headers.get("Location")

    transcript_text = _wait_for_transcript(
        payload,
        location,
        api_key,
        requests,
    )
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    with transcript_path.open("x", encoding="utf-8") as transcript:
        transcript.write(f"{transcript_text}\n")
    return transcript_path


def _create_numbered_file(base: Path) -> tuple[Path, BinaryIO]:
    """Reserve the next numbered filename without overwriting existing files."""
    pattern = re.compile(re.escape(base.stem) + r"(\d+)" + re.escape(base.suffix))
    numbers = [
        int(match.group(1))
        for entry in base.parent.iterdir()
        if (match := pattern.fullmatch(entry.name))
    ]
    number = max(numbers, default=0) + 1
    while True:
        output = base.with_name(f"{base.stem}{number:03d}{base.suffix}")
        try:
            return output, output.open("xb")
        except FileExistsError:
            # Another recorder may have reserved this number in the meantime.
            number += 1


def record_audio(
    output_path: str | Path = DEFAULT_OUTPUT,
    duration: float = 5.0,
    sample_rate: int | None = None,
    device: int | str | None = None,
) -> Path:
    """Record microphone audio; duration=0 records until Ctrl+C.

    Uses the input device's native sample rate unless one is supplied.
    Appends a sequential number to the output stem (recorde001.wav, etc.).
    Existing files are never overwritten. Returns the saved WAV path.
    """
    if not math.isfinite(duration) or duration < 0:
        raise ValueError("Duration must be a finite, non-negative number.")
    if sample_rate is not None and sample_rate <= 0:
        raise ValueError("Sample rate must be positive.")

    try:
        import sounddevice as sd
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency. Run: python3 -m pip install sounddevice"
        ) from exc

    if sample_rate is None:
        sample_rate = int(sd.query_devices(device, "input")["default_samplerate"])

    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    frame_limit = max(1, round(duration * sample_rate)) if duration else None
    frames_written = 0
    chunk_size = 1024

    # Open the microphone before touching the destination file, so device or
    # permission errors do not truncate an existing recording.
    with sd.RawInputStream(
        samplerate=sample_rate, channels=1, dtype="int16", device=device
    ) as stream:
        output, output_file = _create_numbered_file(output)
        with output_file, wave.open(output_file, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            print("Recording microphone audio. Press Ctrl+C to stop.", flush=True)
            try:
                while frame_limit is None or frames_written < frame_limit:
                    frames = chunk_size
                    if frame_limit is not None:
                        frames = min(frames, frame_limit - frames_written)
                    data, overflowed = stream.read(frames)
                    if overflowed:
                        print("Warning: microphone input overflow; audio was lost.", file=sys.stderr)
                    wav_file.writeframesraw(bytes(data))
                    frames_written += frames
            except KeyboardInterrupt:
                pass  # Closing the WAV file finalizes its header.
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help="Base output path; a sequence number is appended (default: data/recorde001.wav, etc.).")
    parser.add_argument("--duration", type=float, default=5.0, help="Seconds to record (0 = until Ctrl+C).")
    parser.add_argument("--sample-rate", type=int, default=None, help="Sample rate in Hz (default: microphone's native rate).")
    parser.add_argument("--device", help="Input device name or numeric ID (default: system microphone).")
    parser.add_argument("--record-only", action="store_true", help="Record without uploading audio to Metis.")
    parser.add_argument("--transcribe-file", type=Path, help="Transcribe an existing WAV instead of recording again.")
    parser.add_argument("--transcript", type=Path, help="Custom transcript path (default: transcriptionNNN.txt beside the WAV). Existing files are preserved.")
    parser.add_argument("--model", default=TRANSCRIPTION_MODEL, help="ElevenLabs model on Metis (default: scribe_v2).")
    args = parser.parse_args()
    if args.record_only and args.transcribe_file:
        parser.error("--record-only cannot be combined with --transcribe-file")
    api_key = os.environ.get("METIS_API_KEY", "").strip()
    if not args.record_only and not api_key:
        if not sys.stdin.isatty():
            parser.error("Set METIS_API_KEY or use --record-only.")
        try:
            api_key = getpass.getpass("Metis API key (hidden): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled.", file=sys.stderr)
            return 1
        if not api_key:
            parser.error("An API key is required, or use --record-only.")
    device = args.device
    if device is not None and device.isdecimal():
        device = int(device)
    try:
        output = (args.transcribe_file.expanduser().resolve() if args.transcribe_file
                  else record_audio(args.output, args.duration, args.sample_rate, device))
    except Exception as exc:
        print(f"Recording failed: {exc}", file=sys.stderr)
        return 1
    print(f"Saved recording to {output}")
    if not args.record_only:
        try:
            print(
                f"Sending recording to Metis for transcription...\n"
                f"Endpoint: {METIS_GENERATION_URL}\n"
                f"Model: {TRANSCRIPTION_PROVIDER}/{args.model.strip()}\n"
                f"Operation: {TRANSCRIPTION_OPERATION}",
                flush=True,
            )
            transcript = transcribe_audio(
                output,
                api_key,
                transcript_path=args.transcript,
                model=args.model,
            )
        except Exception as exc:
            print(f"Transcription failed: {exc}\nAudio remains at {output}. Retry using --transcribe-file.", file=sys.stderr)
            return 1
        print(f"Saved transcription to {transcript}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
