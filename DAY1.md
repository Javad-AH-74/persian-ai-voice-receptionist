# Day 1 — Local Persian audio pipeline

Day 1 delivers microphone recording, WAV playback, Silero voice-activity detection, and fully local Persian transcription with Faster-Whisper. It does not call Metis or another cloud service.

## Setup

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
/Applications/anaconda3/bin/python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-day1.txt
```

Use Python 3.10–3.13 for the native ML dependencies. The machine's current Homebrew `python3` is Python 3.15, which is too new for a reliable Faster-Whisper/Silero environment; the installed Anaconda Python 3.12 is the recommended choice here.

The first Silero/Whisper run downloads model files. Later runs use the local cache. On macOS, grant the terminal microphone access when prompted.

## Run the full pipeline

Record five seconds at 16 kHz, verify that speech exists, and transcribe it as Persian:

```bash
python -m src.audio.local_pipeline --duration 5
```

Record until Ctrl+C and play the recording before transcription:

```bash
python -m src.audio.local_pipeline --duration 0 --play
```

Run against an existing WAV:

```bash
python -m src.audio.local_pipeline --file data/recorde001.wav
```

Use a lighter or more accurate model:

```bash
python -m src.audio.local_pipeline --file data/recorde001.wav --model base
python -m src.audio.local_pipeline --file data/recorde001.wav --model medium
```

`small` is the default starting point. Compare it with `base` on the target Mac and real 8 kHz/16 kHz Persian call audio before selecting the production model.

Models are downloaded explicitly so a large download never looks like a frozen transcription. Download a model once, with visible progress:

```bash
python -m src.audio.stt --download-model medium
```

The files are saved under `models/stt/`. An interrupted download keeps its partial files; run the same command again to resume. After it finishes:

The downloader uses Hugging Face's standard HTTP transport because the Xet/CDN transport produced repeated DNS failures on the target Mac.

```bash
python -m src.audio.local_pipeline --file data/recorde005.wav --model medium
```

## Run individual stages

```bash
python src/audio/recorder.py --duration 5 --sample-rate 16000 --record-only
python -m src.audio.player data/recorde001.wav
python -m src.audio.vad data/recorde001.wav
python -m src.audio.stt data/recorde001.wav --model small
```

## Tests

```bash
python -m unittest discover -v
```

Day 1 is complete when a real Persian microphone sample produces a readable local transcript. That final hardware/model check must be run on the target Mac.
