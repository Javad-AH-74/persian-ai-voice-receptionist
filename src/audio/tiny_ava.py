"""Local Persian TTS with mehdi-hf/tiny-ava v2 and persian-g2p-tiny."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from typing import Any, Callable
import wave

from .audio_utils import next_numbered_path
from .persian_text import normalize_for_speech
from .player import play_wav


PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODEL_ROOT = PROJECT_ROOT / "models" / "tts" / "tiny-ava"
DEFAULT_MODEL = MODEL_ROOT / "onnx" / "tiny-ava-v2.onnx"
DEFAULT_CONFIG = MODEL_ROOT / "onnx" / "tiny-ava-v2.json"
DEFAULT_G2P = PROJECT_ROOT / "models" / "tts" / "persian-g2p-tiny"
DEFAULT_CACHE = PROJECT_ROOT / "assets" / "cached_audio"
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "tts.wav"
TINY_AVA_REPO = "mehdi-hf/tiny-ava"
G2P_REPO = "mehdi-hf/persian-g2p-tiny"
EXPECTED_ONNX_SHA256 = "ee49d4f51882cd7acbcd28ce7ace570e47897018d03db410b6b883bcc818bed2"
ATTRIBUTION = "Powered by tiny-ava (Mehdi Allahyari / OncillaAI) — https://huggingface.co/mehdi-hf/tiny-ava"
SAMPLE_RATE = 24000

SYMBOLS = (
    "<pad>", "<bos>", "<eos>", "<sp>", "<unk>",
    ",", ".", "?", "!", ";", ":", '"', "'", "(", ")", "—", "…",
    "p", "b", "t", "d", "k", "ɡ", "f", "v", "θ", "ð", "s", "z", "ʃ", "ʒ", "h",
    "m", "n", "ŋ", "l", "ɹ", "j", "w", "tʃ", "dʒ", "ɾ", "ʔ", "q", "x", "r",
    "ə", "ɐ", "ɚ", "ᵻ", "ɪ", "i", "iː", "ɛ", "æ", "ʌ", "ɑː", "ɔ", "ɔː", "ʊ", "uː", "ɜː",
    "eɪ", "aɪ", "ɔɪ", "oʊ", "aʊ", "iə", "oː", "ɑːɹ", "ɔːɹ", "oːɹ", "ɪɹ", "ɛɹ", "ʊɹ",
    "aɪɚ", "aɪə", "əl", "n̩", "a", "e", "o", "u", "ɑ",
)
SYMBOL_TO_ID = {symbol: index for index, symbol in enumerate(SYMBOLS)}
PHONE_SET = set(SYMBOLS[17:])
PHONE_IDS = {SYMBOL_TO_ID[symbol] for symbol in PHONE_SET}
VOWELS = set(SYMBOLS[46:])
REPR1_TO_IPA = {
    "a": "a", "A": "ɑ", "e": "e", "o": "o", "i": "i", "u": "u",
    "p": "p", "b": "b", "t": "t", "d": "d", "k": "k", "g": "ɡ", "q": "q", "?": "ʔ",
    "f": "f", "v": "v", "s": "s", "z": "z", "S": "ʃ", "Z": "ʒ", ";": "ʒ", "x": "x", "h": "h",
    "C": "tʃ", "j": "dʒ", "m": "m", "n": "n", "l": "l", "r": "r", "y": "j",
}
VOICE_IDS = {"parisa": 0, "mana": 2}


@dataclass(frozen=True)
class TinyAvaSettings:
    voice: str = "mana"
    speed: float = 1.0
    pitch_shift: float = 0.0
    pitch_range: float = 1.05

    def validate(self) -> None:
        if self.voice not in VOICE_IDS:
            raise ValueError(f"Unknown Persian tiny-ava voice: {self.voice}")
        if not 0.7 <= self.speed <= 1.3:
            raise ValueError("tiny-ava neural speed must be between 0.7 and 1.3.")
        if not -4.0 <= self.pitch_shift <= 4.0:
            raise ValueError("pitch_shift must be between -4 and 4 semitones.")
        if not 0.7 <= self.pitch_range <= 1.4:
            raise ValueError("pitch_range must be between 0.7 and 1.4.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_tiny_ava_models(model_root: Path = MODEL_ROOT, g2p_root: Path = DEFAULT_G2P) -> tuple[Path, Path]:
    """Download tiny-ava v2 and its Persian G2P frontend with visible progress."""
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError("Missing huggingface-hub dependency.") from exc
    print(f"Downloading {TINY_AVA_REPO}...", flush=True)
    snapshot_download(
        TINY_AVA_REPO,
        local_dir=model_root,
        allow_patterns=["onnx/tiny-ava-v2.onnx", "onnx/tiny-ava-v2.json", "README.md", "LICENSE*"],
        max_workers=4,
    )
    print(f"Downloading {G2P_REPO}...", flush=True)
    snapshot_download(G2P_REPO, local_dir=g2p_root, max_workers=4)
    model_path = model_root / "onnx" / "tiny-ava-v2.onnx"
    if not model_path.is_file() or not (model_root / "onnx" / "tiny-ava-v2.json").is_file():
        raise RuntimeError("tiny-ava download is incomplete.")
    if _sha256(model_path) != EXPECTED_ONNX_SHA256:
        raise RuntimeError("tiny-ava ONNX checksum does not match the published SHA256.")
    if not (g2p_root / "config.json").is_file():
        raise RuntimeError("persian-g2p-tiny download is incomplete.")
    return model_path, g2p_root


def repr1_to_tokens(repr1: str) -> tuple[list[int], list[int]]:
    """Convert persian-g2p-tiny Repr. 1 output to tiny-ava IDs and stress."""
    symbols = ["<bos>"]
    stresses = [0]
    for raw_word in repr1.strip().split():
        match = re.match(r"^(.*?)-(ye|e)$", raw_word)
        stem = (match.group(1) if match else raw_word).replace("-", "")
        ezafe = match.group(2) if match else ""
        if len(stem) >= 2 and stem[0] == "?" and stem[1] in "aAeoiu":
            stem = stem[1:]
        phones: list[tuple[str, int]] = []
        index = 0
        while index < len(stem):
            if stem[index:index + 2] == "zh":
                phones.append(("ʒ", 0))
                index += 2
                continue
            ipa = REPR1_TO_IPA.get(stem[index])
            if ipa:
                phones.append((ipa, 0))
            index += 1
        for phone_index in range(len(phones) - 1, -1, -1):
            if phones[phone_index][0] in VOWELS:
                phones[phone_index] = (phones[phone_index][0], 1)
                break
        for char in ezafe:
            ipa = REPR1_TO_IPA.get(char)
            if ipa:
                phones.append((ipa, 2 if ipa in VOWELS else 0))
        if not phones:
            continue
        if symbols[-1] in PHONE_SET:
            symbols.append("<sp>")
            stresses.append(0)
        for phone, stress in phones:
            symbols.append(phone if phone in PHONE_SET else "<unk>")
            stresses.append(stress if phone in PHONE_SET else 0)
    symbols.append("<eos>")
    stresses.append(0)
    if not any(symbol in PHONE_SET for symbol in symbols):
        raise ValueError("Persian G2P returned no pronounceable phonemes.")
    return [SYMBOL_TO_ID[symbol] for symbol in symbols], stresses


def text_to_tokens(text: str, g2p: Callable[[str], str]) -> tuple[list[int], list[int]]:
    """Preserve punctuation pauses while phonemizing Persian text chunks."""
    token_ids = [SYMBOL_TO_ID["<bos>"]]
    stresses = [0]
    for part in re.findall(r"[^,.?!;:…]+|[,.?!;:…]", text):
        part = part.strip()
        if not part:
            continue
        if part in SYMBOL_TO_ID and part in ",.?!;:…":
            if token_ids[-1] != SYMBOL_TO_ID[part]:
                token_ids.append(SYMBOL_TO_ID[part])
                stresses.append(0)
            continue
        part_ids, part_stress = repr1_to_tokens(g2p(part))
        inner_ids = part_ids[1:-1]
        inner_stress = part_stress[1:-1]
        if not inner_ids:
            continue
        if token_ids[-1] in PHONE_IDS and inner_ids[0] in PHONE_IDS:
            token_ids.append(SYMBOL_TO_ID["<sp>"])
            stresses.append(0)
        token_ids.extend(inner_ids)
        stresses.extend(inner_stress)
    token_ids.append(SYMBOL_TO_ID["<eos>"])
    stresses.append(0)
    if not any(token_id in PHONE_IDS for token_id in token_ids):
        raise ValueError("Persian G2P returned no pronounceable phonemes.")
    return token_ids, stresses


class TinyAvaTTS:
    """Local tiny-ava synthesis with the same safe caching API as PiperTTS."""

    def __init__(
        self,
        model_path: str | Path = DEFAULT_MODEL,
        *,
        g2p_path: str | Path = DEFAULT_G2P,
        cache_dir: str | Path = DEFAULT_CACHE,
        settings: TinyAvaSettings | None = None,
        tts_session: Any | None = None,
        g2p: Callable[[str], str] | None = None,
    ) -> None:
        self.model_path = Path(model_path).expanduser().resolve()
        self.g2p_path = Path(g2p_path).expanduser().resolve()
        self.cache_dir = Path(cache_dir).expanduser().resolve()
        self.settings = settings or TinyAvaSettings()
        self.settings.validate()
        self._tts_session = tts_session
        self._g2p_callable = g2p
        self._tokenizer: Any | None = None
        self._g2p_model: Any | None = None

    def _load(self) -> None:
        if self._tts_session is None:
            if not self.model_path.is_file():
                raise FileNotFoundError(
                    f"tiny-ava model not found: {self.model_path}. Run: python -m src.audio.tts --download-models"
                )
            try:
                import onnxruntime as ort
            except ImportError as exc:
                raise RuntimeError("Missing onnxruntime dependency.") from exc
            self._tts_session = ort.InferenceSession(
                str(self.model_path), providers=["CPUExecutionProvider"]
            )
        if self._g2p_callable is None and self._g2p_model is None:
            if not (self.g2p_path / "config.json").is_file():
                raise FileNotFoundError(
                    f"Persian G2P model not found: {self.g2p_path}. Run: python -m src.audio.tts --download-models"
                )
            try:
                from transformers import AutoTokenizer, T5ForConditionalGeneration
                from transformers.utils import logging as transformers_logging
            except ImportError as exc:
                raise RuntimeError("Missing transformers dependency. Install requirements-day2.txt.") from exc
            self._tokenizer = AutoTokenizer.from_pretrained(self.g2p_path, local_files_only=True)
            previous_verbosity = transformers_logging.get_verbosity()
            transformers_logging.set_verbosity_error()
            try:
                self._g2p_model = T5ForConditionalGeneration.from_pretrained(
                    self.g2p_path, local_files_only=True
                ).eval()
            finally:
                transformers_logging.set_verbosity(previous_verbosity)

    def _g2p(self, text: str) -> str:
        self._load()
        if self._g2p_callable is not None:
            return self._g2p_callable(text)
        import torch
        encoded = self._tokenizer(
            [text], padding=True, truncation=True, max_length=512, return_tensors="pt"
        )
        with torch.inference_mode():
            output = self._g2p_model.generate(
                encoded["input_ids"],
                attention_mask=encoded["attention_mask"],
                num_beams=4,
                max_new_tokens=384,
            )
        return self._tokenizer.batch_decode(output, skip_special_tokens=True)[0].strip()

    def _synthesize_array(self, spoken_text: str) -> Any:
        self._load()
        import numpy as np
        token_ids, stresses = text_to_tokens(spoken_text, self._g2p)
        feeds = {
            "tokens": np.asarray([token_ids], dtype=np.int64),
            "stress": np.asarray([stresses], dtype=np.int64),
            "voice": np.asarray([VOICE_IDS[self.settings.voice]], dtype=np.int64),
            "speed": np.asarray([self.settings.speed], dtype=np.float32),
            "pitch_shift": np.asarray([self.settings.pitch_shift], dtype=np.float32),
            "pitch_range": np.asarray([self.settings.pitch_range], dtype=np.float32),
        }
        outputs = self._tts_session.run(None, feeds)
        audio = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
        if audio.size == 0:
            raise RuntimeError("tiny-ava returned empty audio.")
        peak = float(np.max(np.abs(audio)))
        if peak > 0.99:
            audio = audio * (0.99 / peak)
        return audio

    def _cache_path(self, text: str) -> Path:
        identity = self.model_path.name
        if self.model_path.exists():
            stat = self.model_path.stat()
            identity += f":{stat.st_size}:{stat.st_mtime_ns}"
        digest = hashlib.sha256(
            f"{identity}|{self.settings!r}|{text}".encode("utf-8")
        ).hexdigest()[:24]
        return self.cache_dir / f"tiny-ava-{digest}.wav"

    def _write_wav(self, spoken_text: str, destination: Path) -> None:
        import numpy as np
        audio = self._synthesize_array(spoken_text)
        pcm = (np.clip(audio, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                prefix=f".{destination.stem}-", suffix=".wav", dir=destination.parent, delete=False
            ) as handle:
                temporary = Path(handle.name)
            with wave.open(str(temporary), "wb") as wav_file:
                wav_file.setnchannels(1)
                wav_file.setsampwidth(2)
                wav_file.setframerate(SAMPLE_RATE)
                wav_file.writeframes(pcm)
            temporary.replace(destination)
        except Exception:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
            raise

    def synthesize(self, text: str, *, output: str | Path | None = None, cache: bool = False) -> Path:
        spoken_text = normalize_for_speech(text, preserve_diacritics=True)
        if not spoken_text:
            raise ValueError("Text is empty after Persian normalization.")
        spoken_text = spoken_text.translate(str.maketrans({"،": ",", "؟": "?", "؛": ";"}))
        cache_path = self._cache_path(spoken_text)
        if cache:
            if not cache_path.exists():
                self._write_wav(spoken_text, cache_path)
            if output is None:
                return cache_path
        destination = Path(output).expanduser().resolve() if output else next_numbered_path(DEFAULT_OUTPUT)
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
    parser.add_argument("text", nargs="?")
    parser.add_argument("--download-models", action="store_true")
    parser.add_argument("--voice", choices=tuple(VOICE_IDS), default="mana")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cache", action="store_true")
    parser.add_argument("--play", action="store_true")
    args = parser.parse_args()
    try:
        if args.download_models:
            model, g2p = download_tiny_ava_models()
            print(f"tiny-ava ready: {model}\nPersian G2P ready: {g2p}")
            return 0
        if not args.text:
            parser.error("text is required unless --download-models is used")
        engine = TinyAvaTTS(settings=TinyAvaSettings(voice=args.voice, speed=args.speed))
        output = engine.synthesize(args.text, output=args.output, cache=args.cache)
        print(f"Saved tiny-ava Persian speech to {output}")
        print(ATTRIBUTION)
        if args.play:
            play_wav(output)
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"tiny-ava TTS failed: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\ntiny-ava operation cancelled. Partial downloads were kept.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
