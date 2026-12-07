import unittest

from src.agent.agent import PersianReceptionistAgent, extract_name, extract_phone, rule_based_analysis
from src.agent.llm import OllamaClient, OllamaConfig, OllamaError
from src.agent.schemas import AgentAnalysis, Intent


class FakeOllama(OllamaClient):
    def __init__(self, analysis=None, error=None):
        super().__init__(OllamaConfig(model="fake", host="http://localhost"))
        self.analysis = analysis
        self.error = error

    def analyze(self, text, *, known_name=None, known_phone=None):
        if self.error:
            raise self.error
        return self.analysis


class AgentTests(unittest.TestCase):
    def test_schema_rejects_missing_or_extra_fields(self):
        with self.assertRaises(ValueError):
            AgentAnalysis.from_dict({"intent": "other"})

    def test_only_three_appointment_intents_exist(self):
        self.assertEqual(
            {intent.value for intent in Intent},
            {"book_appointment", "cancel_appointment", "reschedule_appointment"},
        )

    def test_schema_round_trip_preserves_persian(self):
        analysis = rule_based_analysis("برای ویزیت نوبت می‌خوام")
        self.assertEqual(AgentAnalysis.from_json(analysis.to_json()), analysis)

    def test_phone_extraction_normalizes_persian_digits(self):
        self.assertEqual(extract_phone("شماره من ۰۹۱۲ ۱۲۳ ۴۵۶۷ است"), "09121234567")
        self.assertEqual(extract_phone("+98 912-123-4567"), "09121234567")

    def test_rule_fallback_detects_booking_and_name(self):
        result = rule_based_analysis("من علی محمدی هستم و برای ویزیت نوبت می‌خوام")
        self.assertEqual(result.intent, Intent.BOOK_APPOINTMENT)
        self.assertEqual(result.patient_name, "علی محمدی")

    def test_name_extraction_does_not_include_copula(self):
        self.assertEqual(extract_name("اسمم سارا احمدی است"), "سارا احمدی")
        self.assertEqual(extract_name("رضا کریمی هستم، نوبت می‌خواستم"), "رضا کریمی")

    def test_standalone_full_name_is_extracted(self):
        self.assertEqual(extract_name("محمد جواد بارانی"), "محمد جواد بارانی")
        self.assertEqual(extract_name("من علي كريمي"), "علی کریمی")
        self.assertIsNone(extract_name("نوبت میخواهم"))

    def test_programmatic_name_extraction_fills_missing_llm_name(self):
        missing_name = AgentAnalysis(
            intent=Intent.BOOK_APPOINTMENT,
            patient_name=None,
            phone_number=None,
            requested_date=None,
            requested_time=None,
            confirmation=None,
            needs_human=False,
            urgent=False,
            confidence=0.8,
            assistant_reply="لطفاً نامتان را بفرمایید.",
        )
        turn = PersianReceptionistAgent(FakeOllama(analysis=missing_name)).handle(
            "محمد جواد بارانی"
        )
        self.assertEqual(turn.analysis.patient_name, "محمد جواد بارانی")

    def test_ollama_error_uses_conservative_fallback(self):
        agent = PersianReceptionistAgent(FakeOllama(error=OllamaError("offline")))
        turn = agent.handle("برای نوبت تماس گرفتم")
        self.assertEqual(turn.backend, "rules-fallback")
        self.assertEqual(turn.analysis.intent, Intent.BOOK_APPOINTMENT)
        self.assertIn("offline", turn.warning)

    def test_programmatic_emergency_override_beats_llm(self):
        wrong = AgentAnalysis(
            intent=None, patient_name=None, phone_number=None,
            requested_date=None, requested_time=None, confirmation=None,
            needs_human=False, urgent=False, confidence=0.9,
            assistant_reply="لطفاً بیشتر توضیح دهید.",
        )
        turn = PersianReceptionistAgent(FakeOllama(analysis=wrong)).handle(
            "درد قفسه سینه دارم و نفس نمی‌کشم"
        )
        self.assertIsNone(turn.analysis.intent)
        self.assertTrue(turn.analysis.urgent)
        self.assertTrue(turn.analysis.needs_human)
        self.assertIn("۱۱۵", turn.analysis.assistant_reply)


if __name__ == "__main__":
    unittest.main()
