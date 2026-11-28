from pathlib import Path
import importlib.util
import tempfile
import unittest

from src.audio.audio_utils import inspect_wav
from src.audio.tiny_ava import (
    SAMPLE_RATE,
    SYMBOL_TO_ID,
    TinyAvaSettings,
    TinyAvaTTS,
    repr1_to_tokens,
    text_to_tokens,
)


class FakeSession:
    def __init__(self) -> None:
        self.feeds = None

    def run(self, outputs: object, feeds: dict[str, object]):
        import numpy as np
        self.feeds = feeds
        return [np.asarray([[0.0, 0.25, -0.25, 0.0]], dtype=np.float32)]


@unittest.skipUnless(importlib.util.find_spec("numpy"), "numpy is installed by Day 1 requirements")
class TinyAvaTests(unittest.TestCase):
    def test_repr1_conversion_adds_boundaries_space_and_stress(self) -> None:
        token_ids, stress = repr1_to_tokens("salAm-e xub")
        self.assertEqual(token_ids[0], SYMBOL_TO_ID["<bos>"])
        self.assertEqual(token_ids[-1], SYMBOL_TO_ID["<eos>"])
        self.assertIn(SYMBOL_TO_ID["<sp>"], token_ids)
        self.assertIn(2, stress)

    def test_tiny_ava_writes_24khz_mana_audio(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            session = FakeSession()
            engine = TinyAvaTTS(
                model_path=root / "tiny-ava-v2.onnx",
                g2p_path=root / "g2p",
                cache_dir=root / "cache",
                settings=TinyAvaSettings(voice="mana"),
                tts_session=session,
                g2p=lambda text: "salAm",
            )
            output = engine.synthesize("سلام", output=root / "speech.wav")
            info = inspect_wav(output)
            self.assertEqual(info.sample_rate, SAMPLE_RATE)
            self.assertEqual(info.channels, 1)
            self.assertEqual(int(session.feeds["voice"][0]), 2)

    def test_text_phonemizer_preserves_question_pause(self) -> None:
        token_ids, _ = text_to_tokens("سلام? خوب", lambda text: "salAm" if "سلام" in text else "xub")
        self.assertIn(SYMBOL_TO_ID["?"], token_ids)

    def test_invalid_voice_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown Persian"):
            TinyAvaSettings(voice="maya").validate()


if __name__ == "__main__":
    unittest.main()
