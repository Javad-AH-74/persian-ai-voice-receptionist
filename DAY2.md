# Day 2 — Local Persian text-to-speech with tiny-ava

Day 2 uses `mehdi-hf/tiny-ava` v2 as the default local TTS engine. It adds Persian text and number normalization, ONNX synthesis, playback, and pre-generated audio for common receptionist prompts. Patient-specific audio is not cached unless caching is explicitly requested.

## Attribution and license

The tiny-ava model weights are CC BY 4.0. User-facing deployments must display:

> Powered by tiny-ava (Mehdi Allahyari / OncillaAI) — https://huggingface.co/mehdi-hf/tiny-ava

The model is suitable for commercial use only when this attribution is preserved. The project records this requirement in `THIRD_PARTY_NOTICES.md`.

## Install

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
source .venv/bin/activate
python -m pip install -r requirements-day2.txt
```

## Download the local models

Download the recommended 34.4 MB tiny-ava v2 ONNX model and the small Persian G2P frontend:

```bash
python -m src.audio.tts --download-models
```

Downloads are resumable, use standard Hugging Face HTTP transport, and are stored under `models/tts/`. The published SHA256 of the tiny-ava ONNX model is verified after downloading.

## Synthesize and play Persian

Mana is the default Persian voice because it is based on real studio speech. Parisa is also available.

```bash
python -m src.audio.tts \
  "سلام، وقتتون بخیر. برای چه روزی نوبت می‌خواید؟" \
  --voice mana \
  --play
```

Numbers, Iranian mobile numbers, times, and numeric dates are normalized before synthesis:

```bash
python -m src.audio.tts \
  "نوبت شما برای ۱۴۰۵/۰۹/۰۷ ساعت ۱۶:۳۰ ثبت شد. شماره ۰۹۱۲۱۲۳۴۵۶۷" \
  --voice mana \
  --play
```

The output is 24 kHz mono PCM and is saved as the next `data/ttsNNN.wav` file. Use `--output` to choose a path. Existing files are never overwritten.

## Cache common prompts

```bash
python -m src.audio.cache_prompts --voice mana
```

This creates WAV files and `assets/cached_audio/manifest.json` for greetings, questions, confirmation, transfer, and goodbye messages. Do not pass patient-specific text with `--cache`, because cached audio persists on disk.

## Optional Piper fallback

The prior Piper implementation remains available for comparison if `piper-tts` is installed:

```bash
python -m src.audio.tts "سلام" --backend piper --play
```

## Tests

```bash
python -m unittest discover -v
```

Day 2 is complete when tiny-ava produces understandable audio for the supplied sample sentences and a native Persian listener approves the selected voice and number pronunciation.
