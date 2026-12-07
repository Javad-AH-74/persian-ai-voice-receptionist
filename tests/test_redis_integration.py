import os
import unittest
from uuid import uuid4

from src.agent.memory import ConversationSession, ConversationState, RedisSessionStore
from src.agent.schemas import Intent


@unittest.skipUnless(os.getenv("TEST_REDIS_URL"), "TEST_REDIS_URL is not configured")
class RedisIntegrationTests(unittest.TestCase):
    def test_session_round_trip_and_delete(self):
        store = RedisSessionStore(os.environ["TEST_REDIS_URL"], ttl_seconds=60)
        store.ping()
        session_id = f"test-{uuid4()}"
        session = ConversationSession(
            session_id=session_id,
            state=ConversationState.CONFIRM_BOOKING,
            intent=Intent.BOOK_APPOINTMENT,
            patient_name="بیمار آزمایشی",
            phone_number="09120000999",
            offered_slot_ids=[11, 12, 13],
            selected_slot_id=12,
        )
        try:
            store.save(session)
            loaded = store.load(session_id)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.to_dict(), session.to_dict())
        finally:
            store.delete(session_id)
        self.assertIsNone(store.load(session_id))


if __name__ == "__main__":
    unittest.main()
