from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from src.audio.stt import Transcription, save_transcription, transcribe_persian


class SttTests(unittest.TestCase):
    def test_transcription_forces_persian_and_vad(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "sample.wav"
            with wave.open(str(wav), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(16000)
                output.writeframes(b"\x00\x00" * 1600)

            class FakeModel:
                def transcribe(self, path: str, **options: object):
                    self.path = path
                    self.options = options
                    metadata = type("Metadata", (), {"language": "fa", "language_probability": 0.99})()
                    segments = [type("Segment", (), {"text": " سلام "})()]
                    return segments, metadata

            model = FakeModel()
            with patch("src.audio.stt._load_model", return_value=model):
                result = transcribe_persian(wav)
            self.assertEqual(result.text, "سلام")
            self.assertEqual(model.options["language"], "fa")
            self.assertIs(model.options["vad_filter"], True)
            self.assertIn("پنجشنبه", model.options["hotwords"])
            self.assertIn("مطب پزشک", model.options["initial_prompt"])

    def test_save_transcription_uses_utf8_and_never_overwrites(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "transcription.txt"
            result = Transcription("سلام، وقت بخیر", "fa", 1.0, 1.0)
            save_transcription(result, destination)
            self.assertEqual(destination.read_text(encoding="utf-8"), "سلام، وقت بخیر\n")
            with self.assertRaises(FileExistsError):
                save_transcription(result, destination)


if __name__ == "__main__":
    unittest.main()
