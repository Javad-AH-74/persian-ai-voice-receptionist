# Day 3 — Local Persian LLM agent with Ollama

Day 3 connects the audio pipeline to a local Ollama language model. It detects only three appointment intents (`book_appointment`, `cancel_appointment`, and `reschedule_appointment`), adds strict JSON structured output, patient-name and phone extraction, safe system prompts, a conversational terminal, WAV transcription input, and tiny-ava spoken responses. Non-appointment requests use a `null` intent while retaining safety flags.

No appointment is created on Day 3. Database availability and transactional booking are intentionally reserved for Days 4–5, so the model cannot invent or reserve slots.

## 1. Install and start Ollama

Ollama is already installed on this Mac. Start its local service in a separate terminal:

```bash
ollama serve
```

Pull the recommended small multilingual model once:

```bash
ollama pull qwen2.5:3b
```

The model name is configurable, so an existing DeepSeek or Qwen model can be used instead.

## 2. Check the connection

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
source .venv/bin/activate
python -m src.agent.agent --check
```

## 3. Test one Persian turn

```bash
python -m src.agent.agent \
  "سلام، من علی محمدی هستم و با شماره ۰۹۱۲۱۲۳۴۵۶۷ برای ویزیت نوبت می‌خوام" \
  --json
```

Use another local model:

```bash
python -m src.agent.agent "برای نوبت تماس گرفتم" --model qwen2.5:7b
```

Or configure it for the current terminal:

```bash
export OLLAMA_MODEL="qwen2.5:3b"
export OLLAMA_HOST="http://127.0.0.1:11434"
```

## 4. Interactive Persian conversation

```bash
python -m src.agent.agent
```

Enter `/exit` to stop. The agent retains the extracted name and phone number only in process memory for the current call. Redis persistence belongs to Day 5.

## 5. Complete voice path

Use an existing recording and hear the tiny-ava response:

```bash
python -m src.agent.agent \
  --file data/recorde005.wav \
  --stt-model medium \
  --speak
```

Or record five seconds from the microphone:

```bash
python -m src.agent.agent --record 5 --speak
```

The path is: Persian audio → Faster-Whisper → structured Ollama analysis → safe Persian reply → tiny-ava.

## Offline behavior

If Ollama is not running, the CLI clearly warns and uses conservative local rules for basic booking, cancellation, human-transfer, phone-number, confirmation, and emergency detection. Pass `--no-fallback` when an unavailable LLM should be treated as an error.

## Safety boundaries

- The model cannot create, cancel, or reschedule appointments.
- Unknown patient information stays `null`; it must not be guessed.
- Appointment availability must never be invented.
- Medical diagnosis and prescriptions are forbidden.
- Explicit emergency phrases are programmatically overridden to recommend calling Iran emergency services at 115 and request human handling.
- Patient text is sent only to the locally configured Ollama endpoint.

## Tests

```bash
python -m unittest discover -v
```
