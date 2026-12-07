# Day 5 — Agent orchestration and Redis session memory

Day 5 connects the local Persian agent to the Day 4 appointment tools through a deterministic state machine. The language model interprets the patient's words, while Python decides which tool is allowed. PostgreSQL remains the source of truth for appointments and Redis stores temporary per-call context.

## Install and start services

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
source .venv/bin/activate
python -m pip install -r requirements-day5.txt
docker compose up -d postgres redis
python -m src.database.cli migrate
```

Redis listens only on `127.0.0.1:6379`. Conversation sessions expire after one hour by default and Redis persistence is disabled because this memory is temporary. Appointment data remains in PostgreSQL.

## Start an interactive appointment conversation

```bash
python -m src.agent.orchestrator --session-id call-1001 --reset
python -m src.agent.orchestrator --session-id call-1001 --speak
```

The second command starts a hands-free call. The receptionist speaks the greeting, listens to the microphone for each patient turn, transcribes it locally, replies aloud and continues until the call ends. No patient responses need to be typed in the terminal. The default listening window is eight seconds.

The default LLM is `qwen2.5:7b` through Ollama. Ollama must be running locally with `ollama serve`; the model and patient audio stay on your Mac.

To use a different listening window, run:

```bash
python -m src.agent.orchestrator \
  --session-id call-1001 \
  --voice \
  --turn-seconds 12
```

The terminal is only the launcher and a live transcript/status display. Press `Ctrl+C` if you need to stop the call manually.

## Process one recorded voice turn

```bash
python -m src.agent.orchestrator \
  --session-id call-1001 \
  --record 8 \
  --speak
```

Run the same command for each turn using the same `--session-id`. Redis remembers the intent, patient identity, offered choices and pending confirmation between invocations.

An existing WAV can be used instead:

```bash
python -m src.agent.orchestrator \
  --session-id call-1001 \
  --file data/patient-turn.wav \
  --speak
```

## Text-mode examples

Send one turn while preserving the conversation in Redis:

```bash
python -m src.agent.orchestrator \
  --session-id call-1001 \
  "می‌خوام نوبت بگیرم. من علی محمدی هستم و شماره‌ام ۰۹۱۲۱۲۳۴۵۶۷ است"
```

Then select and confirm in later turns:

```bash
python -m src.agent.orchestrator --session-id call-1001 "گزینه اول"
python -m src.agent.orchestrator --session-id call-1001 "بله، تأیید می‌کنم"
```

Clear a saved session:

```bash
python -m src.agent.orchestrator --session-id call-1001 --reset
```

For tests or temporary local use without Redis:

```bash
python -m src.agent.orchestrator --in-memory
```

In-memory mode only persists during that single running process.

## State-machine rules

- Only `book_appointment`, `cancel_appointment`, and `reschedule_appointment` are accepted intents.
- Patient name and a valid Iranian mobile number are collected before booking.
- A standalone two-to-four-part Persian full name is accepted without requiring phrases such as `من ... هستم`.
- After the first phone prompt, an invalid or unrecognized number gets a clear retry message instead of repeating the initial question.
- Cancellation and rescheduling find future appointments using the matching phone number.
- At least three real database slots are offered when three are available.
- Spoken slot dates use natural Persian wording and digits, such as `۱۷ آذر ۱۴۰۵`.
- Before TTS, that date is normalized to natural speech such as `هفده آذر هزار و چهارصد و پنج`, without duplicated `ساعت` words.
- Patients select only from IDs offered during the current session.
- A write tool is called only after an explicit positive confirmation.
- After a confirmed booking, the receptionist thanks the patient and ends the call.
- After a patient rejects booking confirmation, the receptionist asks whether they want to reschedule, cancel an existing appointment, or stop booking. Reschedule and cancellation continue through their complete flows; choosing no appointment thanks the patient and ends the call.
- A negative or ambiguous confirmation never changes PostgreSQL.
- If a replacement slot becomes unavailable, the original appointment remains unchanged and new choices are offered.
- Urgent or human-transfer requests stop appointment tool execution.
- The agent never invents appointments or available times.

## Inspect structured state

```bash
python -m src.agent.orchestrator \
  --session-id call-1001 \
  --json \
  "گزینه دوم"
```

The JSON output includes the current state, tool used, offered IDs, selected IDs and whether the operation completed.

## Tests

```bash
python -m unittest discover -v
```

The Day 5 tests use in-memory sessions and scripted agent turns, so they do not require Ollama, Redis or PostgreSQL. Day 4 PostgreSQL integration tests can still be run separately with `TEST_DATABASE_URL`.
