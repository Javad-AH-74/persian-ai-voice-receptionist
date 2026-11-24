"""Create a Google Calendar appointment from a recorded-call transcript.

The script extracts a future date and time from the transcript, checks whether
the selected Google Calendar is free during that appointment slot, and creates
an event only when the requested time is available.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
import re
import sys
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIRECTORY = PROJECT_ROOT / "data"
DEFAULT_CREDENTIALS = PROJECT_ROOT / "credentials.json"
DEFAULT_TOKEN = PROJECT_ROOT / "token.json"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]


def find_transcript(path: Path | None) -> Path:
    """Return the requested transcript or the most recent default transcript."""
    if path is not None:
        transcript = path.expanduser().resolve()
        if not transcript.is_file():
            raise FileNotFoundError(f"Transcript not found: {transcript}")
        return transcript

    original = DATA_DIRECTORY / "transcription.txt"
    if original.is_file():
        return original

    numbered = [entry for entry in DATA_DIRECTORY.glob("transcription*.txt") if entry.is_file()]
    if not numbered:
        raise FileNotFoundError(
            "No transcript found. Use --transcript to provide a transcription file."
        )
    return max(numbered, key=lambda entry: entry.stat().st_mtime)


def extract_appointment_datetime(
    transcript: str,
    timezone: ZoneInfo,
    now: datetime | None = None,
) -> tuple[datetime, str]:
    """Extract the first future date/time expression from transcript text."""
    try:
        from dateparser.search import search_dates
    except ImportError as exc:
        raise RuntimeError("Missing dependency. Run: python3 -m pip install dateparser") from exc

    reference = now or datetime.now(timezone)
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=timezone)
    else:
        reference = reference.astimezone(timezone)

    matches = search_dates(
        transcript,
        settings={
            "PREFER_DATES_FROM": "future",
            "RELATIVE_BASE": reference.replace(tzinfo=None),
            "RETURN_AS_TIMEZONE_AWARE": True,
            "TIMEZONE": timezone.key,
            "TO_TIMEZONE": timezone.key,
        },
    )
    if not matches:
        raise ValueError(
            "No appointment date and time were found. Ask the patient for both."
        )

    for matched_text, parsed in matches:
        parsed = parsed.astimezone(timezone)
        if _contains_time_expression(matched_text) and parsed > reference:
            return parsed, matched_text

    raise ValueError(
        "The transcript must contain a future date and a specific time, such as "
        "'tomorrow at 3 PM'."
    )


def _contains_time_expression(text: str) -> bool:
    """Return whether parsed text explicitly states a clock time."""
    return bool(
        re.search(
            r"\b(?:noon|midnight|"
            r"(?:[01]?\d|2[0-3]):[0-5]\d(?:\s*[ap]\.?m\.?)?|"
            r"(?:1[0-2]|0?[1-9])(?:\s*o['’]?clock)?\s*[ap]\.?m\.?|"
            r"at\s+(?:[01]?\d|2[0-3])(?:\s*o['’]?clock)?)\b",
            text,
            flags=re.IGNORECASE,
        )
    )


def get_calendar_service(credentials_path: Path, token_path: Path) -> Any:
    """Authorize a Google account and return a Calendar API service."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Missing Google dependencies. Run: python3 -m pip install "
            "google-api-python-client google-auth-httplib2 google-auth-oauthlib"
        ) from exc

    credentials_path = credentials_path.expanduser().resolve()
    token_path = token_path.expanduser().resolve()
    credentials = None

    if token_path.is_file():
        credentials = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        if not credentials.has_scopes(SCOPES):
            credentials = None

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            if not credentials_path.is_file():
                raise FileNotFoundError(
                    f"Google OAuth credentials not found: {credentials_path}"
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
            credentials = flow.run_local_server(port=0)

        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(credentials.to_json(), encoding="utf-8")
        token_path.chmod(0o600)

    return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def events_during_slot(
    service: Any,
    calendar_id: str,
    appointment: datetime,
    duration_minutes: int,
) -> list[dict[str, Any]]:
    """Return events overlapping the requested appointment slot."""
    appointment_end = appointment + timedelta(minutes=duration_minutes)
    response = (
        service.events()
        .list(
            calendarId=calendar_id,
            timeMin=appointment.isoformat(),
            timeMax=appointment_end.isoformat(),
            singleEvents=True,
            orderBy="startTime",
            maxResults=1,
        )
        .execute()
    )
    return response.get("items", [])


def create_appointment(
    service: Any,
    calendar_id: str,
    start: datetime,
    duration_minutes: int,
    summary: str,
    transcript_path: Path,
) -> dict[str, Any]:
    """Insert one appointment event and return Google's event resource."""
    end = start + timedelta(minutes=duration_minutes)
    event = {
        "summary": summary,
        "description": f"Created from transcript: {transcript_path.name}",
        "start": {"dateTime": start.isoformat(), "timeZone": start.tzinfo.key},
        "end": {"dateTime": end.isoformat(), "timeZone": end.tzinfo.key},
    }
    return service.events().insert(calendarId=calendar_id, body=event).execute()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--transcript",
        type=Path,
        help="Transcript file (default: data/transcription.txt or latest transcription*.txt).",
    )
    parser.add_argument("--calendar-id", default="primary", help="Google Calendar ID.")
    parser.add_argument("--credentials", type=Path, default=DEFAULT_CREDENTIALS)
    parser.add_argument("--token", type=Path, default=DEFAULT_TOKEN)
    parser.add_argument("--timezone", default="Asia/Tehran")
    parser.add_argument("--duration", type=int, default=30, help="Appointment length in minutes.")
    parser.add_argument("--summary", default="Patient appointment")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.duration <= 0:
        print("Error: --duration must be greater than zero.", file=sys.stderr)
        return 2
    try:
        timezone = ZoneInfo(args.timezone)
        transcript_path = find_transcript(args.transcript)
        transcript = transcript_path.read_text(encoding="utf-8").strip()
        if not transcript:
            raise ValueError(f"Transcript is empty: {transcript_path}")
        appointment, matched_text = extract_appointment_datetime(transcript, timezone)
        print(
            f"Extracted '{matched_text}' as {appointment.strftime('%A, %Y-%m-%d at %H:%M %Z')}."
        )

        service = get_calendar_service(args.credentials, args.token)
        existing_events = events_during_slot(
            service, args.calendar_id, appointment, args.duration
        )
        if existing_events:
            print(
                f"The calendar is busy at {appointment:%Y-%m-%d %H:%M}. "
                "Please ask the patient to choose another time."
            )
            return 3

        event = create_appointment(
            service,
            args.calendar_id,
            appointment,
            args.duration,
            args.summary,
            transcript_path,
        )
        print(f"Appointment created for {appointment:%Y-%m-%d at %H:%M}.")
        if event.get("htmlLink"):
            print(f"Google Calendar: {event['htmlLink']}")
        return 0
    except ZoneInfoNotFoundError:
        print(f"Error: unknown timezone: {args.timezone}", file=sys.stderr)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
    except Exception as exc:
        print(f"Google Calendar operation failed: {exc}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
