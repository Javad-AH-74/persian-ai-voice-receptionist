from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from src.audio.audio_utils import inspect_wav
from src.audio.tts import PiperTTS


class FakeVoice:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def synthesize_wav(self, text: str, wav_file: wave.Wave_write, syn_config: object) -> None:
        self.calls.append(text)
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\x00\x00" * 2205)


class TtsTests(unittest.TestCase):
    def test_cache_reuses_audio_and_normalizes_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"fake model")
            model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
            voice = FakeVoice()
            engine = PiperTTS(model, cache_dir=root / "cache", voice=voice)
            with patch.object(engine, "_synthesis_config", return_value=None):
                first = engine.synthesize("ساعت ۱۶:۳۰", cache=True)
                second = engine.synthesize("ساعت ۱۶:۳۰", cache=True)
            self.assertEqual(first, second)
            self.assertEqual(len(voice.calls), 1)
            self.assertIn("شانزده", voice.calls[0])
            self.assertAlmostEqual(inspect_wav(first).duration_seconds, 0.1)

    def test_output_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model = root / "voice.onnx"
            model.write_bytes(b"fake model")
            model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
            output = root / "speech.wav"
            engine = PiperTTS(model, cache_dir=root / "cache", voice=FakeVoice())
            with patch.object(engine, "_synthesis_config", return_value=None):
                engine.synthesize("سلام", output=output)
            with self.assertRaises(FileExistsError):
                with patch.object(engine, "_synthesis_config", return_value=None):
                    engine.synthesize("سلام", output=output)


if __name__ == "__main__":
    unittest.main()
