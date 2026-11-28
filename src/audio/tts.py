"""Synthesize normalized Persian speech locally with tiny-ava or Piper."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any
import wave

from .audio_utils import next_numbered_path
from .persian_text import normalize_for_speech
from .player import play_wav
from .tiny_ava import (
    ATTRIBUTION as TINY_AVA_ATTRIBUTION,
    TinyAvaSettings,
    TinyAvaTTS,
    download_tiny_ava_models,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = PROJECT_ROOT / "models" / "tts" / "fa_IR-amir-medium.onnx"
DEFAULT_CACHE = PROJECT_ROOT / "assets" / "cached_audio"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "tts.wav"


@dataclass(frozen=True)
class TTSSettings:
    length_scale: float = 1.0
    noise_scale: float = 0.667
    noise_w_scale: float = 0.8
    volume: float = 1.0

    def validate(self) -> None:
        if self.length_scale <= 0:
            raise ValueError("length_scale must be positive.")
        if self.noise_scale < 0 or self.noise_w_scale < 0:
            raise ValueError("noise settings cannot be negative.")
        if self.volume <= 0:
            raise ValueError("volume must be positive.")


class PiperTTS:
    """Keep a Piper voice loaded and synthesize privacy-conscious local WAVs."""

    def __init__(
        self,
        model_path: str | Path = DEFAULT_MODEL,
        *,
        cache_dir: str | Path = DEFAULT_CACHE,
        settings: TTSSettings | None = None,
        voice: Any | None = None,
    ) -> None:
        self.model_path = Path(model_path).expanduser().resolve()
        self.config_path = self.model_path.with_suffix(self.model_path.suffix + ".json")
        self.cache_dir = Path(cache_dir).expanduser().resolve()
        self.settings = settings or TTSSettings()
        self.settings.validate()
        self._voice = voice

    def _load_voice(self) -> Any:
        if self._voice is not None:
            return self._voice
        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Piper voice not found: {self.model_path}. Download fa_IR-amir-medium first."
            )
        if not self.config_path.is_file():
            raise FileNotFoundError(f"Piper voice config not found: {self.config_path}")
        try:
            from piper import PiperVoice
        except ImportError as exc:
            raise RuntimeError("Missing dependency. Run: python -m pip install -r requirements-day2.txt") from exc
        self._voice = PiperVoice.load(str(self.model_path), config_path=str(self.config_path))
        return self._voice

    def _synthesis_config(self) -> Any:
        try:
            from piper import SynthesisConfig
        except ImportError as exc:
            raise RuntimeError("Installed Piper does not expose SynthesisConfig.") from exc
        return SynthesisConfig(
            length_scale=self.settings.length_scale,
            noise_scale=self.settings.noise_scale,
            noise_w_scale=self.settings.noise_w_scale,
            volume=self.settings.volume,
        )

    def _cache_path(self, spoken_text: str) -> Path:
        model_identity = self.model_path.name
        if self.model_path.exists():
            stat = self.model_path.stat()
            model_identity += f":{stat.st_size}:{stat.st_mtime_ns}"
        payload = "|".join((model_identity, repr(self.settings), spoken_text))
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]
        return self.cache_dir / f"piper-{digest}.wav"

    def _write_wav(self, spoken_text: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            voice = self._load_voice()
            synthesis_config = self._synthesis_config()
            with tempfile.NamedTemporaryFile(
                prefix=f".{destination.stem}-",
                suffix=".wav",
                dir=destination.parent,
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
            with wave.open(str(temporary), "wb") as wav_file:
                voice.synthesize_wav(
                    spoken_text,
                    wav_file,
                    syn_config=synthesis_config,
                )
            temporary.replace(destination)
        except Exception:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            raise

    def synthesize(
        self,
        text: str,
        *,
        output: str | Path | None = None,
        cache: bool = False,
    ) -> Path:
        """Normalize and synthesize text; caching is opt-in to avoid retaining PHI."""
        spoken_text = normalize_for_speech(text)
        if not spoken_text:
            raise ValueError("Text is empty after Persian normalization.")
        cache_path = self._cache_path(spoken_text)
        if cache:
            if not cache_path.exists():
                self._write_wav(spoken_text, cache_path)
            if output is None:
                return cache_path
        destination = (
            Path(output).expanduser().resolve()
            if output is not None
            else next_numbered_path(DEFAULT_OUTPUT)
        )
        if destination.exists():
            raise FileExistsError(f"TTS output already exists: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if cache and cache_path.exists():
            shutil.copy2(cache_path, destination)
        else:
            self._write_wav(spoken_text, destination)
        return destination


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="?", help="Persian text to synthesize.")
    parser.add_argument("--backend", choices=("tiny-ava", "piper"), default="tiny-ava")
    parser.add_argument("--download-models", action="store_true")
    parser.add_argument("--voice", choices=("mana", "parisa"), default="mana")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cache", action="store_true", help="Cache this audio. Do not use for patient data.")
    parser.add_argument("--play", action="store_true")
    parser.add_argument("--length-scale", type=float, default=1.0)
    args = parser.parse_args()
    try:
        if args.download_models:
            model, g2p = download_tiny_ava_models()
            print(f"tiny-ava ready: {model}\nPersian G2P ready: {g2p}")
            return 0
        if not args.text:
            parser.error("text is required unless --download-models is used")
        if args.backend == "tiny-ava":
            engine = TinyAvaTTS(
                settings=TinyAvaSettings(voice=args.voice, speed=args.speed)
            )
        else:
            engine = PiperTTS(args.model, settings=TTSSettings(length_scale=args.length_scale))
        output = engine.synthesize(args.text, output=args.output, cache=args.cache)
        print(f"Saved Persian speech to {output}")
        if args.backend == "tiny-ava":
            print(TINY_AVA_ATTRIBUTION)
        if args.play:
            play_wav(output)
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"TTS failed: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nTTS operation cancelled. Partial downloads were kept.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
