"""Tests for the staff group notification card, start text and query rewrite gate."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from telegram.constants import ParseMode

from app.bot.booking import (
    BookingSession,
    _confirm_booking,
    _notify_staff_group,
    render_staff_notification_html,
)
from app.bot.handlers import HOTEL_EMAIL, HOTEL_PHONE, START_TEXT

# ---------------------------------------------------------------------------
# Fake Telegram helpers
# ---------------------------------------------------------------------------


class _FakeBot:
    def __init__(self, error: Exception | None = None) -> None:
        self.sent: list[dict[str, Any]] = []
        self.error = error

    async def send_message(self, chat_id: str, text: str, **kwargs: Any) -> None:
        if self.error is not None:
            raise self.error
        self.sent.append({"chat_id": chat_id, "text": text, **kwargs})


class _FakeQuery:
    def __init__(self, user: Any) -> None:
        self.from_user = user
        self.message = SimpleNamespace(photo=None)
        self.edited: list[dict[str, Any]] = []

    async def edit_message_text(self, text: str, **kwargs: Any) -> None:
        self.edited.append({"text": text, **kwargs})


def _bot_data(chat_id: str = "") -> dict[str, Any]:
    return {
        "settings": SimpleNamespace(booking_staff_chat_id=chat_id),
        "booking_sessions": {},
    }


def _context(bot_data: dict[str, Any], *, error: Exception | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        bot=_FakeBot(error),
        application=SimpleNamespace(bot_data=bot_data),
    )


def _telegram_user() -> SimpleNamespace:
    return SimpleNamespace(
        first_name="Dara", last_name="Sok", username="dara_sok", id=123456789
    )


def _session() -> BookingSession:
    return BookingSession(
        user_id=123456789,
        chat_id=987654321,
        selection_type="package",
        selection_id="romantic",
        selection_name="Romantic Package",
        room_tier="Deluxe",
        price_label="$447",
        check_in_date=date(2027, 1, 10),
        nights=3,
        guests_label="2 Adults",
        guest_name="<script>alert('x')</script> & Co",
        contact="guest@example.com & <b>",
        special_request="<script>boom</script>",
    )


# ---------------------------------------------------------------------------
# render_staff_notification_html
# ---------------------------------------------------------------------------


def test_render_staff_notification_html_escapes_fields_and_includes_details() -> None:
    text = render_staff_notification_html(_session(), "TARA-DEMO-ABC123", _telegram_user())

    assert "🔔 <b>New Demo Booking Request</b>" in text
    assert "<code>TARA-DEMO-ABC123</code>" in text
    assert "Romantic Package" in text
    assert "($447)" in text
    assert "10 Jan 2027 → 13 Jan 2027 (3 nights)" in text
    assert "2 Adults" in text
    assert "Dara Sok" in text
    assert "(@dara_sok)" in text
    assert "<i>ℹ️ Demo request sent from Tara Angkor AI assistant.</i>" in text

    assert "<script>" not in text
    assert "&lt;script&gt;" in text
    assert "guest@example.com &amp; &lt;b&gt;" in text


def test_render_staff_notification_html_falls_back_to_telegram_id() -> None:
    user = SimpleNamespace(first_name="", last_name="", username=None, id=555)
    text = render_staff_notification_html(_session(), "TARA-DEMO-XYZ789", user)

    assert "ID 555" in text
    assert "(@" not in text


def test_render_staff_notification_html_omits_telegram_line_without_user() -> None:
    text = render_staff_notification_html(_session(), "TARA-DEMO-XYZ789")

    assert "Telegram User" not in text
    assert "TARA-DEMO-XYZ789" in text


# ---------------------------------------------------------------------------
# _notify_staff_group
# ---------------------------------------------------------------------------


async def test_notify_staff_group_sends_html_message_to_configured_chat() -> None:
    context = _context(_bot_data("-1001234567890"))
    query = _FakeQuery(_telegram_user())
    session = _session()

    notified = await _notify_staff_group(query, context, session, "TARA-DEMO-ABC123")

    assert notified is True
    assert len(context.bot.sent) == 1
    sent = context.bot.sent[0]
    assert sent["chat_id"] == "-1001234567890"
    assert sent["parse_mode"] == ParseMode.HTML
    assert sent["text"] == render_staff_notification_html(
        session, "TARA-DEMO-ABC123", query.from_user
    )


async def test_notify_staff_group_skips_when_chat_id_blank() -> None:
    context = _context(_bot_data("   "))
    query = _FakeQuery(_telegram_user())

    notified = await _notify_staff_group(query, context, _session(), "TARA-DEMO-ABC123")

    assert notified is False
    assert context.bot.sent == []


async def test_notify_staff_group_swallows_telegram_errors() -> None:
    context = _context(_bot_data("-1001234567890"), error=RuntimeError("telegram down"))
    query = _FakeQuery(_telegram_user())

    notified = await _notify_staff_group(query, context, _session(), "TARA-DEMO-ABC123")

    assert notified is False


# ---------------------------------------------------------------------------
# _confirm_booking forwards to staff and notes it on the receipt
# ---------------------------------------------------------------------------


async def test_confirm_booking_appends_forwarded_note_when_staff_notified() -> None:
    bot_data = _bot_data("-1001234567890")
    session = _session()
    bot_data["booking_sessions"][(session.user_id, session.chat_id)] = session
    context = _context(bot_data)
    query = _FakeQuery(_telegram_user())

    await _confirm_booking(query, context, session)

    assert len(context.bot.sent) == 1
    assert len(query.edited) == 1
    receipt = query.edited[0]["text"]
    assert "forwarded to our Reservations team group" in receipt
    assert "not sent anywhere" not in receipt
    assert bot_data["booking_sessions"] == {}


async def test_confirm_booking_keeps_guest_receipt_when_staff_send_fails() -> None:
    bot_data = _bot_data("-1001234567890")
    session = _session()
    context = _context(bot_data, error=RuntimeError("telegram down"))
    query = _FakeQuery(_telegram_user())

    await _confirm_booking(query, context, session)

    assert len(query.edited) == 1
    receipt = query.edited[0]["text"]
    assert "forwarded to our Reservations team group" not in receipt
    assert "not sent anywhere" in receipt


# ---------------------------------------------------------------------------
# START_TEXT feedback #5
# ---------------------------------------------------------------------------


def test_start_text_invites_typing_before_quick_buttons() -> None:
    lowered = START_TEXT.lower()

    assert "type your question" in lowered
    assert "quick button" in lowered
    assert lowered.index("type your question") < lowered.index("quick button")
    assert "គ្រាន់តែវាយសំណួរ" in START_TEXT
    assert "ចុចប៊ូតុង" in START_TEXT
    assert START_TEXT.index("គ្រាន់តែវាយសំណួរ") < START_TEXT.index("ចុចប៊ូតុង")


def test_start_text_is_bilingual_with_examples_and_contacts() -> None:
    assert "What time is breakfast?" in START_TEXT
    assert "Romantic Package price" in START_TEXT
    assert "voice" in START_TEXT.lower()
    assert "សំឡេង" in START_TEXT
    assert HOTEL_EMAIL in START_TEXT
    assert HOTEL_PHONE in START_TEXT
    assert len(START_TEXT) <= 1024


# ---------------------------------------------------------------------------
# needs_query_rewrite
# ---------------------------------------------------------------------------


def _needs_query_rewrite():
    from app.rag import llm

    rewrite_gate = getattr(llm, "needs_query_rewrite", None)
    if rewrite_gate is None:
        pytest.skip("needs_query_rewrite is not available yet")
    return rewrite_gate


@pytest.mark.parametrize(
    "question",
    [
        "What time is breakfast?",
        "How much is the Romantic Package in a Deluxe room?",
        "Do you have a room tonight?",
        "តើ Tara Spa បើកម៉ោងប៉ុន្មាន?",
        "តើអាហារព្រឹក នៅភោជនីយដ្ឋាន Tong Tara បើកម៉ោងប៉ុន្មាន?",
        "",
    ],
)
def test_needs_query_rewrite_false_for_standalone_questions(question: str) -> None:
    assert _needs_query_rewrite()(question) is False


@pytest.mark.parametrize(
    "question",
    [
        "How much is it?",
        "What about the spa?",
        "Tell me more about that package",
        "ចុះតម្លៃវិញ?",
        "តើវាមានតម្លៃប៉ុន្មាន?",
        "ហើយកញ្ចប់នោះ?",
    ],
)
def test_needs_query_rewrite_true_for_short_or_pronoun_follow_ups(question: str) -> None:
    assert _needs_query_rewrite()(question) is True
