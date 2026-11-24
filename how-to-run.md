# How to run the microphone recorder

The recorder uses your Mac's default input microphone and saves mono, 16-bit WAV audio.

## 1. Set up Python

Open a terminal and run these commands from the project directory. Use Python 3.10 or newer.

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
python3 -m venv .venv
source .venv/bin/activate
python -m pip install sounddevice requests
```

For later terminal sessions, return to the project directory and run `source .venv/bin/activate` before recording.

## 2. Configure transcription

The recorder uploads each completed recording to your configured Metis transcription endpoint and creates a separate transcript beside the WAV, using its number: `recorde001.wav` → `transcription001.txt`, `recorde002.wav` → `transcription002.txt`. Each text file contains only that recording's transcript. For a WAV without a trailing number, such as `meeting.wav`, the filename is `transcription_meeting.txt`.

Export your Metis API key in the terminal before running the recorder:

```bash
export METIS_API_KEY="paste-your-api-key-here"
python src/audio/recorder.py
```

The exported value lasts for the current terminal session. Open a new terminal and run the `export` command again when needed. To remove it from the current session, run:

```bash
unset METIS_API_KEY
```

If the variable is not set, the recorder asks for your Metis key with a hidden prompt. It does not save the key. Only `METIS_API_KEY` is supported. Do not put a real key in source code or commit it to Git.

The recorder first uploads the WAV to Metis storage, then sends its signed download URL to Metis's Generations endpoint, `https://platform-api.metisai.ir/api/v2/generate`. It uses provider `elevenlabs`, model `scribe_v2`, and operation `STT`. Metis processes this model as a background job, so the recorder automatically checks its status every two seconds for up to five minutes and saves the transcript when it finishes. The endpoints are fixed in the program; only `METIS_API_KEY` is read from your environment. Any old `METIS_API_URL` variable is ignored.

The default transcription model is `scribe_v2` (with an underscore). To retry an existing recording:

```bash
python src/audio/recorder.py --transcribe-file data/recorde001.wav
```

To record without uploading audio or entering a key:

```bash
python src/audio/recorder.py --record-only
```

To upload an existing WAV to Metis storage and receive its download URL:

```bash
python src/audio/upload.py data/recorde001.wav
```

If the file path is omitted, `upload.py` uploads the newest `data/recorde*.wav` file. It reads the same `METIS_API_KEY` environment variable.

## 3. Record audio

Record five seconds using the default microphone:

```bash
python src/audio/recorder.py
```

Allow microphone access for your terminal or IDE if macOS prompts you. You can also enable it in **System Settings > Privacy & Security > Microphone**.

Recordings are saved as `data/recorde001.wav`, `data/recorde002.wav`, and so on. Each run uses the number after the highest existing recording number, so earlier recordings are never overwritten.

Record ten seconds to a different file:

```bash
python src/audio/recorder.py --duration 10 --output data/test.wav
```

This saves `data/test001.wav`, then `data/test002.wav`, and so on.

Record until you press **Ctrl+C**:

```bash
python src/audio/recorder.py --duration 0
```

Ctrl+C stops recording and saves the audio captured so far.

After recording, the script prints the saved audio and transcription paths. If transcription fails, your WAV is preserved. Retry without recording again:

```bash
python src/audio/recorder.py --transcribe-file data/recorde001.wav
```

Choose a different transcript destination with `--transcript data/my-transcription.txt`. Existing transcript files are never overwritten; if the destination already exists, choose a new path with this option.

## 4. Listen to the recording

```bash
afplay data/recorde001.wav
```

To play another recording, use the saved path printed by the recorder.

## Choose a microphone or sample rate

List available audio devices:

```bash
python -m sounddevice
```

Choose a device with input channels by its numeric ID or name. Replace `1` below with your microphone's ID:

```bash
python src/audio/recorder.py --device 1
```

By default, the recorder uses the microphone's native sample rate. To request a specific rate:

```bash
python src/audio/recorder.py --sample-rate 16000
```

The microphone must support the requested rate. If it fails, omit `--sample-rate` to use the default.

View all options:

```bash
python src/audio/recorder.py --help
```

## Troubleshooting

- **Missing dependency:** Activate `.venv`, then run `python -m pip install sounddevice requests`.
- **No audio or microphone access error:** Check microphone permissions and select the intended input in **System Settings > Sound > Input**. Restart your terminal or IDE after changing permissions if needed.
- **Device error:** Run `python -m sounddevice` and select an available input device with `--device`.
- **Input overflow warning:** Some audio was lost during recording. Close resource-heavy applications and try again.

## Create a Google Calendar appointment

Install the date parser and Google Calendar libraries:

```bash
python -m pip install dateparser google-api-python-client google-auth-httplib2 google-auth-oauthlib
```

In Google Cloud, enable the Google Calendar API, configure the OAuth consent screen, and create an OAuth client with the **Desktop app** application type. Download its JSON file to this project's root directory and name it `credentials.json`. Google documents these steps in its [Calendar Python quickstart](https://developers.google.com/workspace/calendar/api/quickstart/python).

Run the calendar integration for a specific transcript:

```bash
python src/integration/calendar.py --transcript data/transcription001.txt
```

On the first run, sign in to the Google account whose primary calendar you want to use and approve calendar-event access. The local OAuth token is saved as `token.json`; both credential files are excluded by `.gitignore`.

If `--transcript` is omitted, the script uses `data/transcription.txt` when present, or the most recently modified `data/transcription*.txt`. It extracts a future date and time, checks that exact 30-minute slot, and creates an event only if no existing event overlaps it. The transcript must contain both a date and a specific time, such as “tomorrow at 3 PM.” The default timezone is `Asia/Tehran`.

Common options:

```bash
python src/integration/calendar.py \
  --transcript data/transcription001.txt \
  --calendar-id primary \
  --timezone Asia/Tehran \
  --duration 30 \
  --summary "Patient appointment"
```

For another calendar, pass its calendar ID with `--calendar-id`. The authenticated account must have permission to add events to it.
