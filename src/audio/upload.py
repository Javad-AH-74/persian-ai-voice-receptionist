"""Upload a WAV recording to Metis storage and print its download URL."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIRECTORY = PROJECT_ROOT / "data"
DEFAULT_BASE_URL = "https://api.metisai.ir"


def latest_recording() -> Path:
    """Return the most recently modified numbered recording."""
    recordings = [path for path in DATA_DIRECTORY.glob("recorde*.wav") if path.is_file()]
    if not recordings:
        raise FileNotFoundError("No data/recorde*.wav files were found.")
    return max(recordings, key=lambda path: path.stat().st_mtime)


def upload_wav(audio_path: Path, api_key: str, base_url: str = DEFAULT_BASE_URL) -> str:
    """Upload one WAV file to Metis storage and return its download URL."""
    audio_path = audio_path.expanduser().resolve()
    if not audio_path.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    if audio_path.suffix.lower() != ".wav":
        raise ValueError(f"Expected a .wav file, received: {audio_path.name}")
    if not api_key.strip():
        raise ValueError("Set METIS_API_KEY before running this script.")

    base_url = base_url.rstrip("/")
    parsed_url = urlparse(base_url)
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise ValueError("METIS_BASE_URL must be a valid HTTPS URL.")

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python3 -m pip install requests") from exc

    try:
        with audio_path.open("rb") as audio_file:
            response = requests.post(
                f"{base_url}/api/v1/storage",
                headers={"Authorization": f"Bearer {api_key.strip()}"},
                files={"files": (audio_path.name, audio_file, "audio/wav")},
                timeout=(15, 120),
            )
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not upload the WAV to Metis: {exc}") from None

    with response:
        if not response.ok:
            detail = " ".join(response.text.split())[:500]
            suffix = f" Response: {detail}" if detail else ""
            raise RuntimeError(f"Metis upload returned HTTP {response.status_code}.{suffix}")
        try:
            payload = response.json()
        except ValueError:
            raise RuntimeError("Metis upload returned invalid JSON.") from None

    try:
        uploaded_url = payload["files"][0]["url"]
    except (KeyError, IndexError, TypeError):
        raise RuntimeError(f"Unexpected Metis upload response: {payload}") from None
    if not isinstance(uploaded_url, str) or not uploaded_url.startswith("https://"):
        raise RuntimeError("Metis did not return a valid HTTPS download URL.")
    return uploaded_url


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "audio_file",
        type=Path,
        nargs="?",
        help="WAV file to upload (default: newest data/recorde*.wav).",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("METIS_BASE_URL", DEFAULT_BASE_URL),
        help="Metis API base URL.",
    )
    args = parser.parse_args()

    try:
        audio_path = args.audio_file or latest_recording()
        print(f"Uploading {audio_path.resolve()} to Metis storage...", flush=True)
        uploaded_url = upload_wav(
            audio_path,
            os.environ.get("METIS_API_KEY", ""),
            args.base_url,
        )
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Upload failed: {exc}", file=sys.stderr)
        return 1

    print(f"Audio uploaded: {uploaded_url}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
