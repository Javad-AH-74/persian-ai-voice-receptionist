import os
import unittest
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from uuid import uuid4
from zoneinfo import ZoneInfo

from src.agent.agent import AgentTurn
from src.agent.memory import ConversationState, RedisSessionStore
from src.agent.schemas import AgentAnalysis, Intent
from src.agent.state_machine import AppointmentStateMachine
from src.database.repository import PostgresRepository


@unittest.skipUnless(
    os.getenv("TEST_DATABASE_URL") and os.getenv("TEST_REDIS_URL"),
    "TEST_DATABASE_URL and TEST_REDIS_URL are not configured",
)
class Day5IntegrationTests(unittest.TestCase):
    def test_redis_preserves_pending_selection_without_unconfirmed_booking(self):
        timezone = ZoneInfo("Asia/Tehran")
        repository = PostgresRepository(os.environ["TEST_DATABASE_URL"])
        repository.migrate()
        for day_offset in range(2500, 2865):
            start = datetime.combine(
                datetime.now(timezone).date() + timedelta(days=day_offset),
                time(11),
                timezone,
            )
            repository.create_slots([(start, start + timedelta(hours=2))])
            available = repository.available_slots(
                from_time=start,
                until_time=start + timedelta(minutes=1),
                limit=1,
            )
            if available:
                break
        else:
            self.fail("No future slot could be prepared for the Day 5 integration test.")

        unique_id = uuid4()
        session_id = f"day5-{unique_id}"
        test_phone = f"0912{unique_id.int % 10_000_000:07d}"
        memory = RedisSessionStore(os.environ["TEST_REDIS_URL"], ttl_seconds=60)
        machine = _IntegrationStateMachine(
            test_phone=test_phone,
            agent=SimpleNamespace(client=None, fallback_on_error=True),
            repository=repository,
            memory=memory,
            timezone=timezone,
        )
        try:
            offered = machine.handle(session_id, "book")
            self.assertEqual(offered.state, ConversationState.SELECT_SLOT)
            chosen_slot_id = offered.session.offered_slot_ids[0]

            new_process = _IntegrationStateMachine(
                test_phone=test_phone,
                agent=SimpleNamespace(client=None, fallback_on_error=True),
                repository=repository,
                memory=RedisSessionStore(
                    os.environ["TEST_REDIS_URL"], ttl_seconds=60
                ),
                timezone=timezone,
            )
            confirmation = new_process.handle(session_id, "اول")
            self.assertEqual(confirmation.state, ConversationState.CONFIRM_BOOKING)
            self.assertEqual(confirmation.session.selected_slot_id, chosen_slot_id)
            rejected = new_process.handle(session_id, "no")
            self.assertEqual(
                rejected.state, ConversationState.DECLINED_BOOKING_OPTIONS
            )
            self.assertEqual(
                repository.booked_appointments_for_patient(test_phone), []
            )
        finally:
            memory.delete(session_id)


class _IntegrationStateMachine(AppointmentStateMachine):
    def __init__(self, *, test_phone, **kwargs):
        super().__init__(**kwargs)
        self.test_phone = test_phone

    def _analyze(self, session, patient_text):
        intent = Intent.BOOK_APPOINTMENT if patient_text == "book" else None
        confirmation = False if patient_text == "no" else None
        analysis = AgentAnalysis(
            intent=intent,
            patient_name="بیمار آزمایشی" if patient_text == "book" else None,
            phone_number=self.test_phone if patient_text == "book" else None,
            requested_date=None,
            requested_time=None,
            confirmation=confirmation,
            needs_human=False,
            urgent=False,
            confidence=1.0,
            assistant_reply="پاسخ آزمایشی",
        )
        return AgentTurn(analysis=analysis, backend="integration-test")


if __name__ == "__main__":
    unittest.main()
