"""Deterministic Day 5 appointment orchestration and tool calling."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any
from zoneinfo import ZoneInfo

from src.database.models import AppointmentSlot, Booking
from src.database.persian_calendar import format_persian_date_long, to_persian_digits
from src.database.repository import BookingConflict, PostgresRepository
from src.tools.appointments import (
    cancel_confirmed_appointment,
    list_booked_appointments,
    reschedule_confirmed_appointment,
)
from src.tools.availability import get_available_slots
from src.tools.booking import book_confirmed_appointment
from .agent import AgentTurn, PersianReceptionistAgent
from .memory import ConversationSession, ConversationState, SessionStore
from .schemas import AgentAnalysis, Intent


PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
ORDINALS = (
    ("اول", "اولی", "یک", "یکم"),
    ("دوم", "دومی", "دو"),
    ("سوم", "سومی", "سه"),
    ("چهارم", "چهارمی", "چهار"),
    ("پنجم", "پنجمی", "پنج"),
)


@dataclass(frozen=True)
class OrchestrationTurn:
    reply: str
    state: ConversationState
    backend: str
    tool: str | None
    warning: str | None
    session: ConversationSession
    end_call: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "reply": self.reply,
            "state": self.state.value,
            "backend": self.backend,
            "tool": self.tool,
            "warning": self.warning,
            "end_call": self.end_call,
            "session": self.session.to_dict(),
        }


class AppointmentStateMachine:
    def __init__(
        self,
        *,
        agent: PersianReceptionistAgent,
        repository: PostgresRepository,
        memory: SessionStore,
        timezone: ZoneInfo | None = None,
    ) -> None:
        self.agent = agent
        self.repository = repository
        self.memory = memory
        self.timezone = timezone or ZoneInfo("Asia/Tehran")

    def greeting(self, session_id: str) -> str:
        session = self.memory.load(session_id)
        if session is None:
            self.memory.save(ConversationSession(session_id=session_id))
        return "سلام، وقتتون بخیر. برای گرفتن، لغو یا تغییر نوبت چطور می‌تونم کمکتون کنم؟"

    def reset(self, session_id: str) -> None:
        self.memory.delete(session_id)

    def handle(self, session_id: str, patient_text: str) -> OrchestrationTurn:
        if not patient_text.strip():
            raise ValueError("Patient text cannot be empty.")
        session = self.memory.load(session_id) or ConversationSession(session_id=session_id)
        if session.state is ConversationState.COMPLETED:
            session.reset_operation(keep_identity=True)
        session.turn_count += 1
        turn = self._analyze(session, patient_text)
        analysis = turn.analysis
        if analysis.patient_name:
            session.patient_name = analysis.patient_name
        if analysis.phone_number:
            session.phone_number = analysis.phone_number
        if analysis.urgent or analysis.needs_human:
            session.state = ConversationState.HUMAN_HANDOFF
            self.memory.save(session)
            return self._result(
                session,
                analysis.assistant_reply,
                turn.backend,
                warning=turn.warning,
            )
        if session.state is ConversationState.HUMAN_HANDOFF:
            self.memory.save(session)
            return self._result(
                session,
                "درخواست ارتباط با مسئول مطب ثبت شده. لطفاً منتظر بمانید.",
                turn.backend,
                warning=turn.warning,
            )
        patient_abandoned_booking = (
            session.state is ConversationState.DECLINED_BOOKING_OPTIONS
            and _does_not_want_to_book(patient_text)
        )
        next_intent = analysis.intent
        if (
            next_intent is None
            and session.state is ConversationState.DECLINED_BOOKING_OPTIONS
        ):
            next_intent = _declined_booking_intent(patient_text)
        if (
            not patient_abandoned_booking
            and next_intent is not None
            and next_intent != session.intent
        ):
            if session.intent is not None:
                session.reset_operation(keep_identity=True)
            session.intent = next_intent
        try:
            reply, tool = self._advance(session, patient_text, analysis)
        except BookingConflict as exc:
            session.last_error = str(exc)
            try:
                reply, tool = self._recover_from_conflict(session)
            except (RuntimeError, ValueError) as recovery_exc:
                session.last_error = f"{exc}; recovery failed: {recovery_exc}"
                reply = (
                    "زمان انتخاب‌شده دیگه در دسترس نیست و هیچ تغییری ثبت نشد. "
                    "لطفاً دوباره تلاش کنید یا با منشی تماس بگیرید."
                )
                tool = None
        except (RuntimeError, ValueError) as exc:
            session.last_error = str(exc)
            reply = (
                "در انجام عملیات نوبت خطایی پیش اومد و هیچ تغییری ثبت نشد. "
                "لطفاً دوباره تلاش کنید یا با منشی تماس بگیرید."
            )
            tool = None
        self.memory.save(session)
        return self._result(
            session,
            reply,
            turn.backend,
            tool=tool,
            warning=turn.warning,
        )

    def _analyze(
        self, session: ConversationSession, patient_text: str
    ) -> AgentTurn:
        turn_agent = PersianReceptionistAgent(
            self.agent.client,
            fallback_on_error=self.agent.fallback_on_error,
        )
        turn_agent.patient_name = session.patient_name
        turn_agent.phone_number = session.phone_number
        return turn_agent.handle(patient_text)

    def _advance(
        self,
        session: ConversationSession,
        patient_text: str,
        analysis: AgentAnalysis,
    ) -> tuple[str, str | None]:
        if session.state is ConversationState.DECLINED_BOOKING_OPTIONS:
            if _does_not_want_to_book(patient_text):
                session.operation_completed = True
                session.end_call = True
                session.state = ConversationState.COMPLETED
                return (
                    "باشه. از اینکه با ما تماس گرفتید متشکریم. روز خوبی داشته باشید.",
                    None,
                )
            return (
                "لطفاً بفرمایید می‌خواید نوبت رو تغییر بدید، نوبتی رو لغو کنید، "
                "یا دیگه نمی‌خواید نوبت بگیرید؟",
                None,
            )
        if session.intent is None:
            session.state = ConversationState.DETECT_INTENT
            return (
                "لطفاً بفرمایید برای گرفتن، لغو یا تغییر نوبت تماس گرفتید؟",
                None,
            )
        if session.intent is Intent.BOOK_APPOINTMENT:
            return self._book(session, patient_text, analysis)
        if session.intent is Intent.CANCEL_APPOINTMENT:
            return self._cancel(session, patient_text, analysis)
        return self._reschedule(session, patient_text, analysis)

    def _book(
        self,
        session: ConversationSession,
        patient_text: str,
        analysis: AgentAnalysis,
    ) -> tuple[str, str | None]:
        if not session.patient_name:
            session.state = ConversationState.COLLECT_NAME
            return "لطفاً نام و نام خانوادگی‌تون رو بفرمایید.", None
        if not session.phone_number:
            return _phone_prompt(
                session, "لطفاً شماره موبایلتون رو هم بفرمایید."
            )
        if session.state in {
            ConversationState.DETECT_INTENT,
            ConversationState.COLLECT_NAME,
            ConversationState.COLLECT_PHONE,
        }:
            return self._offer_slots(session, ConversationState.SELECT_SLOT)
        if session.state is ConversationState.SELECT_SLOT:
            selected = _parse_selection(patient_text, session.offered_slot_ids)
            if selected is None:
                return "لطفاً یکی از زمان‌ها رو با گفتن اول، دوم یا سوم انتخاب کنید.", None
            session.selected_slot_id = selected
            session.state = ConversationState.CONFIRM_BOOKING
            label = session.offered_slot_labels[str(selected)]
            return (
                f"نوبت {label} به نام {session.patient_name} و شماره "
                f"{session.phone_number} ثبت بشه؟ لطفاً بله یا خیر بگید.",
                None,
            )
        if session.state is ConversationState.CONFIRM_BOOKING:
            if analysis.confirmation is None:
                return "برای ثبت نهایی لطفاً بله یا خیر بگید.", None
            if analysis.confirmation is False:
                session.patient_confirmed = False
                session.selected_slot_id = None
                session.state = ConversationState.DECLINED_BOOKING_OPTIONS
                return (
                    "باشه. می‌خواید نوبت رو تغییر بدید، نوبتی رو لغو کنید، "
                    "یا دیگه نمی‌خواید نوبت بگیرید؟",
                    None,
                )
            session.patient_confirmed = True
            booking = book_confirmed_appointment(
                self.repository,
                slot_id=_required(session.selected_slot_id, "selected_slot_id"),
                patient_name=session.patient_name,
                phone=session.phone_number,
                patient_confirmed=True,
            )
            session.operation_completed = True
            session.end_call = True
            session.state = ConversationState.COMPLETED
            return (
                f"نوبت شما با موفقیت ثبت شد. شماره نوبت {booking.appointment.id} است. "
                f"زمان نوبت: {_slot_label(booking.slot, self.timezone)}. "
                "از اینکه با ما تماس گرفتید متشکریم. روز خوبی داشته باشید.",
                "book_appointment",
            )
        session.state = ConversationState.DETECT_INTENT
        return "لطفاً درخواست نوبت رو دوباره بفرمایید.", None

    def _cancel(
        self,
        session: ConversationSession,
        patient_text: str,
        analysis: AgentAnalysis,
    ) -> tuple[str, str | None]:
        if not session.phone_number:
            return _phone_prompt(
                session,
                "برای پیدا کردن نوبت، لطفاً شماره موبایلتون رو بفرمایید.",
            )
        if session.state in {
            ConversationState.DETECT_INTENT,
            ConversationState.COLLECT_PHONE,
        }:
            return self._offer_appointments(session)
        if session.state is ConversationState.SELECT_APPOINTMENT:
            selected = _parse_selection(patient_text, session.offered_appointment_ids)
            if selected is None:
                return "لطفاً نوبتی که باید لغو بشه رو با گفتن اول، دوم یا سوم انتخاب کنید.", None
            session.selected_appointment_id = selected
            session.state = ConversationState.CONFIRM_CANCELLATION
            label = session.offered_appointment_labels[str(selected)]
            return f"نوبت {label} لغو بشه؟ لطفاً بله یا خیر بگید.", None
        if session.state is ConversationState.CONFIRM_CANCELLATION:
            if analysis.confirmation is None:
                return "برای لغو نهایی لطفاً بله یا خیر بگید.", None
            if analysis.confirmation is False:
                session.state = ConversationState.COMPLETED
                return "باشه، نوبت شما لغو نشد.", None
            session.patient_confirmed = True
            cancelled = cancel_confirmed_appointment(
                self.repository,
                appointment_id=_required(
                    session.selected_appointment_id, "selected_appointment_id"
                ),
                phone=session.phone_number,
                patient_confirmed=True,
            )
            session.operation_completed = True
            session.state = ConversationState.COMPLETED
            return (
                f"نوبت شماره {cancelled.appointment.id} با موفقیت لغو شد.",
                "cancel_appointment",
            )
        return self._offer_appointments(session)

    def _reschedule(
        self,
        session: ConversationSession,
        patient_text: str,
        analysis: AgentAnalysis,
    ) -> tuple[str, str | None]:
        if not session.phone_number:
            return _phone_prompt(
                session,
                "برای پیدا کردن نوبت، لطفاً شماره موبایلتون رو بفرمایید.",
            )
        if session.state in {
            ConversationState.DETECT_INTENT,
            ConversationState.COLLECT_PHONE,
        }:
            return self._offer_appointments(session)
        if session.state is ConversationState.SELECT_APPOINTMENT:
            selected = _parse_selection(patient_text, session.offered_appointment_ids)
            if selected is None:
                return "لطفاً نوبتی که باید تغییر کنه رو با گفتن اول، دوم یا سوم انتخاب کنید.", None
            session.selected_appointment_id = selected
            return self._offer_slots(session, ConversationState.SELECT_NEW_SLOT)
        if session.state is ConversationState.SELECT_NEW_SLOT:
            selected = _parse_selection(patient_text, session.offered_slot_ids)
            if selected is None:
                return "لطفاً زمان جدید رو با گفتن اول، دوم یا سوم انتخاب کنید.", None
            session.selected_slot_id = selected
            session.state = ConversationState.CONFIRM_RESCHEDULE
            old_label = session.offered_appointment_labels[
                str(_required(session.selected_appointment_id, "selected_appointment_id"))
            ]
            new_label = session.offered_slot_labels[str(selected)]
            return (
                f"نوبت {old_label} به {new_label} تغییر کنه؟ لطفاً بله یا خیر بگید.",
                None,
            )
        if session.state is ConversationState.CONFIRM_RESCHEDULE:
            if analysis.confirmation is None:
                return "برای تغییر نهایی لطفاً بله یا خیر بگید.", None
            if analysis.confirmation is False:
                session.selected_slot_id = None
                session.state = ConversationState.SELECT_NEW_SLOT
                return "باشه. لطفاً یک زمان جدید دیگه انتخاب کنید.", None
            session.patient_confirmed = True
            moved = reschedule_confirmed_appointment(
                self.repository,
                appointment_id=_required(
                    session.selected_appointment_id, "selected_appointment_id"
                ),
                new_slot_id=_required(session.selected_slot_id, "selected_slot_id"),
                phone=session.phone_number,
                patient_confirmed=True,
            )
            session.operation_completed = True
            session.state = ConversationState.COMPLETED
            return (
                "نوبت شما با موفقیت تغییر کرد. زمان جدید: "
                f"{_slot_label(moved.slot, self.timezone)}.",
                "reschedule_appointment",
            )
        return self._offer_appointments(session)

    def _offer_slots(
        self,
        session: ConversationSession,
        next_state: ConversationState,
    ) -> tuple[str, str | None]:
        slots = get_available_slots(
            self.repository,
            from_time=datetime.now(self.timezone),
            limit=3,
        )
        if not slots:
            session.state = ConversationState.COMPLETED
            return (
                "در حال حاضر زمان خالی پیدا نشد. لطفاً بعداً دوباره تلاش کنید یا با منشی تماس بگیرید.",
                "get_available_slots",
            )
        session.offered_slot_ids = [slot.id for slot in slots]
        session.offered_slot_labels = {
            str(slot.id): _slot_label(slot, self.timezone) for slot in slots
        }
        session.selected_slot_id = None
        session.state = next_state
        return (
            "این زمان‌ها خالی هستند:\n" + _numbered_options(
                session.offered_slot_ids, session.offered_slot_labels
            ) + "\nکدوم زمان براتون مناسبه؟",
            "get_available_slots",
        )

    def _offer_appointments(
        self, session: ConversationSession
    ) -> tuple[str, str | None]:
        bookings = list_booked_appointments(
            self.repository,
            phone=_required(session.phone_number, "phone_number"),
            limit=3,
        )
        if not bookings:
            session.state = ConversationState.COMPLETED
            return "نوبت فعال آینده‌ای برای این شماره پیدا نشد.", "list_booked_appointments"
        session.offered_appointment_ids = [item.appointment.id for item in bookings]
        session.offered_appointment_labels = {
            str(item.appointment.id): _slot_label(item.slot, self.timezone)
            for item in bookings
        }
        session.selected_appointment_id = None
        session.state = ConversationState.SELECT_APPOINTMENT
        return (
            "این نوبت‌های فعال پیدا شد:\n" + _numbered_options(
                session.offered_appointment_ids,
                session.offered_appointment_labels,
            ) + "\nکدوم نوبت رو انتخاب می‌کنید؟",
            "list_booked_appointments",
        )

    def _recover_from_conflict(
        self, session: ConversationSession
    ) -> tuple[str, str | None]:
        if session.intent is Intent.BOOK_APPOINTMENT:
            reply, tool = self._offer_slots(session, ConversationState.SELECT_SLOT)
            return "زمان انتخاب‌شده دیگه در دسترس نیست.\n" + reply, tool
        if session.intent is Intent.RESCHEDULE_APPOINTMENT:
            reply, tool = self._offer_slots(session, ConversationState.SELECT_NEW_SLOT)
            return "زمان جدید دیگه در دسترس نیست و نوبت قبلی شما حفظ شد.\n" + reply, tool
        session.selected_appointment_id = None
        reply, tool = self._offer_appointments(session)
        return "این نوبت دیگه قابل لغو نیست.\n" + reply, tool

    @staticmethod
    def _result(
        session: ConversationSession,
        reply: str,
        backend: str,
        *,
        tool: str | None = None,
        warning: str | None = None,
    ) -> OrchestrationTurn:
        return OrchestrationTurn(
            reply=reply,
            state=session.state,
            backend=backend,
            tool=tool,
            warning=warning,
            session=session,
            end_call=session.end_call,
        )


def _parse_selection(text: str, offered_ids: list[int]) -> int | None:
    normalized = text.translate(PERSIAN_DIGITS).strip()
    for index, words in enumerate(ORDINALS):
        if index < len(offered_ids) and any(
            re.search(rf"(?:^|\s){re.escape(word)}(?:\s|ی|[،,.؟?!]|$)", normalized)
            for word in words
        ):
            return offered_ids[index]
    numbers = [int(value) for value in re.findall(r"(?<!\d)\d+(?!\d)", normalized)]
    for number in numbers:
        if number in offered_ids:
            return number
    for number in numbers:
        if 1 <= number <= len(offered_ids):
            return offered_ids[number - 1]
    return None


def _slot_label(slot: AppointmentSlot, timezone: ZoneInfo) -> str:
    start = slot.starts_at.astimezone(timezone)
    end = slot.ends_at.astimezone(timezone)
    date_label = format_persian_date_long(start.date())
    start_time = to_persian_digits(start.strftime("%H:%M"))
    end_time = to_persian_digits(end.strftime("%H:%M"))
    return f"{date_label} از ساعت {start_time} تا {end_time}"


def _numbered_options(ids: list[int], labels: dict[str, str]) -> str:
    return "\n".join(
        f"{to_persian_digits(index)}) {labels[str(item_id)]}"
        for index, item_id in enumerate(ids, start=1)
    )


def _required(value: Any, name: str) -> Any:
    if value is None:
        raise RuntimeError(f"Missing required session value: {name}.")
    return value


def _phone_prompt(
    session: ConversationSession, initial_prompt: str
) -> tuple[str, None]:
    is_retry = session.state is ConversationState.COLLECT_PHONE
    session.state = ConversationState.COLLECT_PHONE
    if is_retry:
        return (
            "شماره تلفن واردشده معتبر نیست. لطفاً شماره موبایل رو دوباره وارد کنید.",
            None,
        )
    return initial_prompt, None


def _does_not_want_to_book(text: str) -> bool:
    normalized = _normalize_choice_text(text)
    phrases = (
        "نوبت نمی خوام",
        "نوبت نمی خواهم",
        "نمی خوام نوبت",
        "نمی خواهم نوبت",
        "دیگه نوبت نمی خوام",
        "دیگر نوبت نمی خواهم",
        "نمی خوام نوبت بگیرم",
        "نمی خواهم نوبت بگیرم",
        "منصرف شدم",
        "هیچ کدام",
        "هیچکدام",
        "بی خیال",
    )
    return any(phrase in normalized for phrase in phrases)


def _declined_booking_intent(text: str) -> Intent | None:
    normalized = _normalize_choice_text(text)
    if any(word in normalized for word in ("لغو", "کنسل")):
        return Intent.CANCEL_APPOINTMENT
    if any(
        word in normalized
        for word in ("تغییر", "جابجا", "جابه جا", "عوض", "زمان دیگه")
    ):
        return Intent.RESCHEDULE_APPOINTMENT
    return None


def _normalize_choice_text(text: str) -> str:
    normalized = (
        text.translate(PERSIAN_DIGITS)
        .replace("ي", "ی")
        .replace("ك", "ک")
        .replace("‌", " ")
    )
    return " ".join(normalized.split())
