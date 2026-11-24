# Day 2 — Local Persian text-to-speech

Day 2 adds Persian text and number normalization, local Piper synthesis, playback, and pre-generated audio for common receptionist prompts. Patient-specific audio is not cached unless caching is explicitly requested.

## Install

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
source .venv/bin/activate
python -m pip install -r requirements-day2.txt
```

## Download the Persian voice

The initial voice is `fa_IR-amir-medium` (22.05 kHz). Download its ONNX model and JSON configuration using Piper's official downloader:

```bash
mkdir -p models/tts
python -m piper.download_voices --data-dir models/tts fa_IR-amir-medium
```

Before commercial deployment, review the model card and voice license and compare Persian voices with native listeners.

## Synthesize and play Persian

```bash
python -m src.audio.tts "سلام، وقتتون بخیر. برای چه روزی نوبت می‌خواید؟" --play
```

Numbers, Iranian mobile numbers, times, and numeric dates are normalized before synthesis:

```bash
python -m src.audio.tts "نوبت شما برای ۱۴۰۵/۰۹/۰۷ ساعت ۱۶:۳۰ ثبت شد. شماره ۰۹۱۲۱۲۳۴۵۶۷" --play
```

The output is saved as the next `data/ttsNNN.wav` file. Use `--output` to choose a path. Existing files are never overwritten.

## Cache common prompts

```bash
python -m src.audio.cache_prompts
```

This creates WAV files and `assets/cached_audio/manifest.json` for greetings, questions, confirmation, transfer, and goodbye messages. Do not pass patient-specific text with `--cache`, because cached audio persists on disk.

## Tests

```bash
python -m unittest discover -v
```

Day 2 is complete when the Persian voice model produces understandable audio for the supplied sample sentences and a native Persian listener approves the selected voice and number pronunciation.
