import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from src.agent.agent import AgentTurn
from src.agent.memory import ConversationState, InMemorySessionStore
from src.agent.schemas import AgentAnalysis, Intent
from src.agent.state_machine import AppointmentStateMachine
from src.database.models import Appointment, AppointmentSlot, Booking, Patient
from src.database.repository import BookingConflict


TIMEZONE = ZoneInfo("Asia/Tehran")


def _analysis(
    *,
    intent=None,
    name=None,
    phone=None,
    confirmation=None,
    needs_human=False,
    urgent=False,
):
    return AgentAnalysis(
        intent=intent,
        patient_name=name,
        phone_number=phone,
        requested_date=None,
        requested_time=None,
        confirmation=confirmation,
        needs_human=needs_human,
        urgent=urgent,
        confidence=1.0,
        assistant_reply="پاسخ آزمایشی",
    )


class FakeRepository:
    def __init__(self):
        start = datetime.now(TIMEZONE).replace(
            hour=11, minute=0, second=0, microsecond=0
        ) + timedelta(days=30)
        self.slots = {
            index: AppointmentSlot(
                id=index,
                starts_at=start + timedelta(days=index),
                ends_at=start + timedelta(days=index, hours=2),
                status="available",
            )
            for index in (101, 102, 103)
        }
        self.patient = Patient(1, "علی محمدی", "09121234567", datetime.now(TIMEZONE))
        self.appointments = {}
        self.calls = []
        existing_slot = AppointmentSlot(
            90,
            start - timedelta(days=1),
            start - timedelta(days=1) + timedelta(hours=2),
            "booked",
        )
        self.slots[90] = existing_slot
        self.appointments[50] = Booking(
            Appointment(50, 1, 90, "booked", datetime.now(TIMEZONE), None),
            self.patient,
            existing_slot,
        )

    def available_slots(self, *, from_time, until_time=None, limit=3):
        return [
            slot for slot in self.slots.values()
            if slot.status == "available" and slot.starts_at >= from_time
        ][:limit]

    def booked_appointments_for_patient(self, phone, *, limit=10):
        return [
            booking for booking in self.appointments.values()
            if booking.patient.phone == phone and booking.appointment.status == "booked"
        ][:limit]

    def book_appointment(self, *, slot_id, patient_name, phone, notes=None):
        self.calls.append(("book", slot_id))
        slot = self.slots[slot_id]
        if slot.status != "available":
            raise BookingConflict("slot unavailable")
        booked_slot = AppointmentSlot(slot.id, slot.starts_at, slot.ends_at, "booked")
        self.slots[slot_id] = booked_slot
        booking = Booking(
            Appointment(51, 1, slot_id, "booked", datetime.now(TIMEZONE), notes),
            Patient(1, patient_name, phone, self.patient.created_at),
            booked_slot,
        )
        self.appointments[51] = booking
        return booking

    def cancel_appointment(self, *, appointment_id, phone):
        self.calls.append(("cancel", appointment_id))
        booking = self.appointments[appointment_id]
        cancelled = Booking(
            Appointment(
                appointment_id,
                booking.patient.id,
                booking.slot.id,
                "cancelled",
                booking.appointment.confirmed_at,
                booking.appointment.notes,
                datetime.now(TIMEZONE),
            ),
            booking.patient,
            AppointmentSlot(
                booking.slot.id,
                booking.slot.starts_at,
                booking.slot.ends_at,
                "available",
            ),
        )
        self.appointments[appointment_id] = cancelled
        return cancelled

    def reschedule_appointment(self, *, appointment_id, new_slot_id, phone):
        self.calls.append(("reschedule", appointment_id, new_slot_id))
        booking = self.appointments[appointment_id]
        slot = self.slots[new_slot_id]
        if slot.status != "available":
            raise BookingConflict("slot unavailable")
        moved_slot = AppointmentSlot(slot.id, slot.starts_at, slot.ends_at, "booked")
        moved = Booking(
            Appointment(
                appointment_id,
                booking.patient.id,
                new_slot_id,
                "booked",
                datetime.now(TIMEZONE),
                booking.appointment.notes,
            ),
            booking.patient,
            moved_slot,
        )
        self.slots[new_slot_id] = moved_slot
        self.appointments[appointment_id] = moved
        return moved


class ScriptedStateMachine(AppointmentStateMachine):
    def _analyze(self, session, patient_text):
        if patient_text == "book":
            analysis = _analysis(
                intent=Intent.BOOK_APPOINTMENT,
                name="علی محمدی",
                phone="09121234567",
            )
        elif patient_text == "cancel":
            analysis = _analysis(
                intent=Intent.CANCEL_APPOINTMENT,
                phone="09121234567",
            )
        elif patient_text == "reschedule":
            analysis = _analysis(
                intent=Intent.RESCHEDULE_APPOINTMENT,
                phone="09121234567",
            )
        elif patient_text == "book-no-phone":
            analysis = _analysis(
                intent=Intent.BOOK_APPOINTMENT,
                name="علی محمدی",
            )
        elif patient_text == "valid-phone":
            analysis = _analysis(phone="09121234567")
        elif patient_text == "yes":
            analysis = _analysis(confirmation=True)
        elif patient_text == "no":
            analysis = _analysis(confirmation=False)
        elif patient_text == "urgent":
            analysis = _analysis(needs_human=True, urgent=True)
        else:
            analysis = _analysis()
        return AgentTurn(analysis=analysis, backend="test")


class Day5StateMachineTests(unittest.TestCase):
    def setUp(self):
        self.memory = InMemorySessionStore()
        self.repository = FakeRepository()
        self.machine = ScriptedStateMachine(
            agent=SimpleNamespace(client=None, fallback_on_error=True),
            repository=self.repository,
            memory=self.memory,
            timezone=TIMEZONE,
        )

    def test_booking_requires_selection_and_confirmation(self):
        offered = self.machine.handle("call-book", "book")
        self.assertEqual(offered.state, ConversationState.SELECT_SLOT)
        self.assertEqual(offered.tool, "get_available_slots")
        self.assertNotRegex(offered.reply, r"\d{4}-\d{2}-\d{2}")
        self.assertRegex(offered.reply, r"[۰-۹]+ [آ-ی]+ [۰-۹]+")
        self.assertEqual(self.repository.calls, [])

        confirmation = self.machine.handle("call-book", "اولی")
        self.assertEqual(confirmation.state, ConversationState.CONFIRM_BOOKING)
        self.assertEqual(self.repository.calls, [])

        completed = self.machine.handle("call-book", "yes")
        self.assertEqual(completed.state, ConversationState.COMPLETED)
        self.assertEqual(completed.tool, "book_appointment")
        self.assertTrue(completed.end_call)
        self.assertIn("از اینکه با ما تماس گرفتید متشکریم", completed.reply)
        self.assertEqual(self.repository.calls, [("book", 101)])

    def test_booking_rejection_does_not_write(self):
        self.machine.handle("call-no", "book")
        self.machine.handle("call-no", "دوم")
        rejected = self.machine.handle("call-no", "no")
        self.assertEqual(
            rejected.state, ConversationState.DECLINED_BOOKING_OPTIONS
        )
        self.assertIn("تغییر", rejected.reply)
        self.assertIn("لغو", rejected.reply)
        self.assertEqual(self.repository.calls, [])

    def test_booking_rejection_can_switch_to_reschedule(self):
        self.machine.handle("call-no-move", "book")
        self.machine.handle("call-no-move", "دوم")
        self.machine.handle("call-no-move", "no")

        reschedule = self.machine.handle("call-no-move", "reschedule")

        self.assertEqual(reschedule.state, ConversationState.SELECT_APPOINTMENT)
        self.assertEqual(reschedule.session.intent, Intent.RESCHEDULE_APPOINTMENT)
        self.assertEqual(self.repository.calls, [])

    def test_booking_rejection_understands_short_persian_reschedule_choice(self):
        self.machine.handle("call-no-move-fa", "book")
        self.machine.handle("call-no-move-fa", "دوم")
        self.machine.handle("call-no-move-fa", "no")

        reschedule = self.machine.handle("call-no-move-fa", "تغییر")

        self.assertEqual(reschedule.state, ConversationState.SELECT_APPOINTMENT)
        self.assertEqual(reschedule.session.intent, Intent.RESCHEDULE_APPOINTMENT)

    def test_booking_rejection_can_switch_to_cancellation(self):
        self.machine.handle("call-no-cancel", "book")
        self.machine.handle("call-no-cancel", "اول")
        self.machine.handle("call-no-cancel", "no")

        cancellation = self.machine.handle("call-no-cancel", "cancel")

        self.assertEqual(cancellation.state, ConversationState.SELECT_APPOINTMENT)
        self.assertEqual(cancellation.session.intent, Intent.CANCEL_APPOINTMENT)
        self.assertEqual(self.repository.calls, [])

    def test_booking_rejection_can_end_the_call(self):
        self.machine.handle("call-no-booking", "book")
        self.machine.handle("call-no-booking", "اول")
        self.machine.handle("call-no-booking", "no")

        completed = self.machine.handle(
            "call-no-booking", "دیگه نمی خوام نوبت بگیرم"
        )

        self.assertEqual(completed.state, ConversationState.COMPLETED)
        self.assertTrue(completed.end_call)
        self.assertIn("متشکریم", completed.reply)
        self.assertEqual(self.repository.calls, [])

    def test_invalid_phone_retry_uses_a_clear_error_message(self):
        first = self.machine.handle("call-phone", "book-no-phone")
        self.assertEqual(first.state, ConversationState.COLLECT_PHONE)
        self.assertIn("شماره موبایلتون رو", first.reply)

        retry = self.machine.handle("call-phone", "not-a-phone")
        self.assertEqual(retry.state, ConversationState.COLLECT_PHONE)
        self.assertIn("شماره تلفن واردشده معتبر نیست", retry.reply)

        accepted = self.machine.handle("call-phone", "valid-phone")
        self.assertEqual(accepted.state, ConversationState.SELECT_SLOT)

    def test_cancellation_uses_matching_remembered_appointment(self):
        self.machine.handle("call-cancel", "cancel")
        self.machine.handle("call-cancel", "اول")
        completed = self.machine.handle("call-cancel", "yes")
        self.assertEqual(completed.tool, "cancel_appointment")
        self.assertEqual(self.repository.calls, [("cancel", 50)])

    def test_reschedule_selects_old_then_new_slot(self):
        self.machine.handle("call-move", "reschedule")
        offered = self.machine.handle("call-move", "اول")
        self.assertEqual(offered.state, ConversationState.SELECT_NEW_SLOT)
        self.machine.handle("call-move", "سوم")
        completed = self.machine.handle("call-move", "yes")
        self.assertEqual(completed.tool, "reschedule_appointment")
        self.assertEqual(self.repository.calls, [("reschedule", 50, 103)])

    def test_urgent_turn_never_calls_appointment_tools(self):
        turn = self.machine.handle("call-urgent", "urgent")
        self.assertEqual(turn.state, ConversationState.HUMAN_HANDOFF)
        self.assertEqual(self.repository.calls, [])

    def test_patient_can_switch_intent_mid_conversation(self):
        self.machine.handle("call-switch", "book")
        switched = self.machine.handle("call-switch", "cancel")
        self.assertEqual(switched.state, ConversationState.SELECT_APPOINTMENT)
        self.assertEqual(switched.session.intent, Intent.CANCEL_APPOINTMENT)
        self.assertEqual(self.repository.calls, [])

    def test_memory_returns_a_copy_of_saved_session(self):
        self.machine.handle("call-memory", "book")
        first = self.memory.load("call-memory")
        first.patient_name = "تغییر محلی"
        second = self.memory.load("call-memory")
        self.assertEqual(second.patient_name, "علی محمدی")


if __name__ == "__main__":
    unittest.main()
