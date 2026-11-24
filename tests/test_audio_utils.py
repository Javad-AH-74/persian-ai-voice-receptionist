from pathlib import Path
import tempfile
import unittest
import wave

from src.audio.audio_utils import inspect_wav, next_numbered_path, transcript_path_for


class AudioUtilsTests(unittest.TestCase):
    def test_inspect_wav_reports_duration(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.wav"
            with wave.open(str(path), "wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(16000)
                output.writeframes(b"\x00\x00" * 8000)
            info = inspect_wav(path)
            self.assertEqual(info.sample_rate, 16000)
            self.assertEqual(info.channels, 1)
            self.assertAlmostEqual(info.duration_seconds, 0.5)

    def test_next_numbered_path_follows_existing_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "recorde001.wav").touch()
            (root / "recorde003.wav").touch()
            self.assertEqual(next_numbered_path(root / "recorde.wav").name, "recorde004.wav")

    def test_transcript_path_preserves_existing_transcript(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "recorde007.wav"
            audio.touch()
            (root / "transcription007.txt").touch()
            self.assertEqual(transcript_path_for(audio).name, "transcription007001.txt")


if __name__ == "__main__":
    unittest.main()
