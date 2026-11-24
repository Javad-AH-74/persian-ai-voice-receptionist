from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from src.audio.vad import detect_speech


class VadTests(unittest.TestCase):
    def test_silero_timestamps_become_segments(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "sample.wav"
            with wave.open(str(wav), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(16000)
                output.writeframes(b"\x00\x00" * 1600)
            fake_module = SimpleNamespace(
                load_silero_vad=lambda: object(),
                get_speech_timestamps=lambda *args, **kwargs: [
                    {"start": 0.1, "end": 0.7}
                ],
            )
            with patch.dict(sys.modules, {"silero_vad": fake_module}), patch(
                "src.audio.vad._load_waveform", return_value=object()
            ):
                segments = detect_speech(wav)
            self.assertEqual(len(segments), 1)
            self.assertAlmostEqual(segments[0].duration_seconds, 0.6)


if __name__ == "__main__":
    unittest.main()
