import json
import unittest
from unittest.mock import patch

from src.agent.llm import OllamaClient, OllamaConfig, OllamaError
from src.agent.schemas import Intent


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.payload


class OllamaTests(unittest.TestCase):
    @patch("src.agent.llm.urlopen")
    def test_analyze_sends_schema_and_validates_result(self, mocked):
        content = {
            "intent": "book_appointment", "patient_name": "علی محمدی",
            "phone_number": "09121234567", "requested_date": None,
            "requested_time": None, "confirmation": None,
            "needs_human": False, "urgent": False, "confidence": 0.98,
            "assistant_reply": "چه روزی براتون مناسبه؟",
        }
        mocked.return_value = FakeResponse({"message": {"content": json.dumps(content)}})
        client = OllamaClient(OllamaConfig(model="qwen-test", host="localhost:11434"))
        result = client.analyze("نوبت می‌خوام")
        self.assertEqual(result.intent, Intent.BOOK_APPOINTMENT)
        request = mocked.call_args.args[0]
        sent = json.loads(request.data)
        self.assertEqual(sent["model"], "qwen-test")
        self.assertFalse(sent["stream"])
        self.assertFalse(sent["format"]["additionalProperties"])
        self.assertEqual(sent["options"]["temperature"], 0)

    @patch("src.agent.llm.urlopen")
    def test_invalid_model_json_is_rejected(self, mocked):
        mocked.return_value = FakeResponse({"message": {"content": "not-json"}})
        with self.assertRaises(OllamaError):
            OllamaClient().analyze("سلام")


if __name__ == "__main__":
    unittest.main()
