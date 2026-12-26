"""Tests for the staff group notification card, start text and query rewrite gate."""

from __future__ import annotations

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from telegram import Chat, Message, Update, User
from telegram.constants import ParseMode
from telegram.ext import filters

from app.bot.booking import (
    ROOM_OPTIONS,
    ROOM_RATE_NOTE,
    BookingSession,
    _confirm_booking,
    _is_non_private_or_staff_chat,
    _notify_staff_group,
    cancel_booking_command,
    extra_guest_note,
    format_selection_label,
    handle_staff_callback,
    render_staff_notification_html,
    render_summary_html,
    staff_action_keyboard,
    start_booking_command,
)
from app.bot.handlers import (
    HOTEL_CHANNEL,
    HOTEL_EMAIL,
    HOTEL_PHONE,
    HOTEL_TELEGRAM,
    START_TEXT,
    _is_staff_group,
    _should_ignore_chat,
    handle_non_text,
    handle_text,
    handle_voice,
    help_command,
    new_chat_command,
    register_handlers,
    start_command,
)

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


class _StaffQuery:
    def __init__(self, data: str, user: Any, message: Any) -> None:
        self.data = data
        self.from_user = user
        self.message = message
        self.answers: list[dict[str, Any]] = []
        self.edited: list[dict[str, Any]] = []

    async def answer(self, text: str | None = None, **kwargs: Any) -> None:
        self.answers.append({"text": text, **kwargs})

    async def edit_message_text(self, text: str, **kwargs: Any) -> None:
        self.edited.append({"text": text, **kwargs})


class _FakeMessage:
    def __init__(self, chat_id: int, *, text: str | None = None, voice: Any = None) -> None:
        self.chat_id = chat_id
        self.chat = SimpleNamespace(id=chat_id)
        self.text = text
        self.voice = voice
        self.audio = None
        self.replies: list[dict[str, Any]] = []

    async def reply_text(self, text: str, **kwargs: Any) -> None:
        self.replies.append({"text": text, **kwargs})

    async def reply_photo(
        self,
        photo: Any = None,
        caption: str | None = None,
        **kwargs: Any,
    ) -> None:
        self.replies.append({"photo": photo, "caption": caption, **kwargs})


class _DenyingRateLimiter:
    async def allow(self, user_id: int) -> bool:
        return False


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


def _staff_update(
    data: str,
    *,
    chat_id: str = "-1001234567890",
    message_text: str | None = None,
    user: Any | None = None,
) -> tuple[SimpleNamespace, _StaffQuery, Any]:
    actor = user or _telegram_user()
    message = SimpleNamespace(
        chat_id=chat_id,
        text=message_text
        if message_text is not None
        else render_staff_notification_html(_session(), "TARA-DEMO-ABC123", actor),
        text_html=None,
    )
    query = _StaffQuery(data, actor, message)
    update = SimpleNamespace(
        callback_query=query,
        effective_message=message,
        effective_user=actor,
    )
    return update, query, message


def _handler_context(staff_chat_id: str = "-1001234567890") -> SimpleNamespace:
    bot_data = {
        "settings": SimpleNamespace(
            booking_staff_chat_id=staff_chat_id, voice_enabled=False
        ),
        "booking_sessions": {},
        "rate_limiter": _DenyingRateLimiter(),
        "rag_service": SimpleNamespace(),
    }
    return SimpleNamespace(
        bot=_FakeBot(),
        application=SimpleNamespace(bot_data=bot_data),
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


def _package_session(
    *,
    selection_id: str = "staycation",
    selection_name: str = "Staycation Package",
    room_tier: str = "Superior",
    price_label: str = "$220",
    guests_label: str = "2 Adults",
) -> BookingSession:
    return BookingSession(
        user_id=123456789,
        chat_id=987654321,
        selection_type="package",
        selection_id=selection_id,
        selection_name=selection_name,
        room_tier=room_tier,
        price_label=price_label,
        check_in_date=date(2027, 1, 10),
        nights=2,
        guests_label=guests_label,
        guest_name="Dara Sok",
        contact="guest@example.com",
        special_request="None",
    )


# ---------------------------------------------------------------------------
# Package room tier and extra-guest note helpers
# ---------------------------------------------------------------------------


def test_format_selection_label_includes_room_tier_for_packages() -> None:
    assert format_selection_label(_package_session()) == "Staycation Package, Superior"


def test_format_selection_label_returns_bare_room_name() -> None:
    room = BookingSession(
        user_id=1,
        chat_id=2,
        selection_type="room",
        selection_id="deluxe",
        selection_name="Deluxe Room",
        room_tier="35 m² · 2–3 guests",
    )

    assert format_selection_label(room) == "Deluxe Room"


def test_render_staff_notification_html_includes_package_room_tier() -> None:
    text = render_staff_notification_html(_package_session(), "TARA-DEMO-ABC123")

    assert "🛏️ <b>Room / Package:</b> Staycation Package, Superior ($220)" in text


def test_render_summary_html_includes_package_room_tier_without_tier_line() -> None:
    text = render_summary_html(_package_session())

    assert "• <b>Package:</b> Staycation Package, Superior" in text
    assert "Room tier:" not in text


@pytest.mark.parametrize(
    ("selection_id", "selection_name", "room_tier", "price_label"),
    [
        ("staycation", "Staycation Package", "Superior", "$220"),
        ("romantic", "Romantic Package", "Deluxe", "$447"),
        ("spa", "Spa Retreat Package", "Superior", "$240"),
    ],
)
@pytest.mark.parametrize("guests_label", ["2 Adults + 1 Child", "3 Adults", "4 Adults"])
def test_extra_guest_note_for_non_family_packages_over_two_guests(
    selection_id: str,
    selection_name: str,
    room_tier: str,
    price_label: str,
    guests_label: str,
) -> None:
    session = _package_session(
        selection_id=selection_id,
        selection_name=selection_name,
        room_tier=room_tier,
        price_label=price_label,
        guests_label=guests_label,
    )

    assert extra_guest_note(session) != ""


@pytest.mark.parametrize("guests_label", ["1 Adult", "2 Adults"])
def test_extra_guest_note_empty_for_one_or_two_guests(guests_label: str) -> None:
    assert extra_guest_note(_package_session(guests_label=guests_label)) == ""


def test_extra_guest_note_empty_for_family_package() -> None:
    session = _package_session(
        selection_id="family",
        selection_name="Family Holidays Package",
        room_tier="Family Suite",
        price_label="$492",
        guests_label="2 Adults + 2 Children",
    )

    assert extra_guest_note(session) == ""


def test_renderers_include_extra_guest_note_for_package_over_two_guests() -> None:
    session = _package_session(guests_label="3 Adults")

    assert "⚠️ <i>Packages are for 2 people" in render_summary_html(session)
    assert "⚠️ <b>Extra Guest:</b> Packages are for 2 people" in (
        render_staff_notification_html(session, "TARA-DEMO-ABC123")
    )


def test_renderers_omit_extra_guest_note_for_two_guest_and_family_bookings() -> None:
    sessions = (
        _package_session(guests_label="2 Adults"),
        _package_session(
            selection_id="family",
            selection_name="Family Holidays Package",
            room_tier="Family Suite",
            price_label="$492",
            guests_label="2 Adults + 2 Children",
        ),
    )

    for session in sessions:
        assert "Packages are for 2 people" not in render_summary_html(session)
        assert "Packages are for 2 people" not in render_staff_notification_html(
            session, "TARA-DEMO-ABC123"
        )


# ---------------------------------------------------------------------------
# render_staff_notification_html
# ---------------------------------------------------------------------------


def test_render_staff_notification_html_escapes_fields_and_includes_details() -> None:
    text = render_staff_notification_html(_session(), "TARA-DEMO-ABC123", _telegram_user())

    assert "🏨 <b>New Demo Booking Request</b>" in text
    assert "📌 <b>Status:</b> 🟡 Pending Review" in text
    assert "<code>TARA-DEMO-ABC123</code>" in text
    assert "Romantic Package" in text
    assert "($447)" in text
    assert "10 Jan 2027 → 13 Jan 2027 (3 nights)" in text
    assert "2 Adults" in text
    assert "Dara Sok" in text
    assert "(@dara_sok)" in text
    assert "🕒 <b>Received:</b>" in text
    assert "ICT" in text
    assert "<i>ℹ️ Demo booking sent from Tara Angkor AI assistant.</i>" in text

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
# staff_action_keyboard
# ---------------------------------------------------------------------------


def test_staff_action_keyboard_callbacks_fit_telegram_limit() -> None:
    reference = "TARA-DEMO-XXXXXX"
    for reviewed in (False, True):
        keyboard = staff_action_keyboard(reference, reviewed=reviewed)
        callbacks = [
            button.callback_data
            for row in keyboard.inline_keyboard
            for button in row
        ]
        assert callbacks
        assert all(len(cb.encode("utf-8")) <= 64 for cb in callbacks)


def test_staff_action_keyboard_drops_review_button_after_review() -> None:
    reference = "TARA-DEMO-ABC123"
    pending = staff_action_keyboard(reference)
    pending_callbacks = [
        button.callback_data for row in pending.inline_keyboard for button in row
    ]
    assert pending_callbacks == [
        f"staff:reviewed:{reference}",
        f"staff:contacted:{reference}",
        f"staff:unavailable:{reference}",
    ]

    reviewed = staff_action_keyboard(reference, reviewed=True)
    reviewed_callbacks = [
        button.callback_data for row in reviewed.inline_keyboard for button in row
    ]
    assert reviewed_callbacks == [
        f"staff:contacted:{reference}",
        f"staff:unavailable:{reference}",
    ]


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
    markup = sent["reply_markup"]
    assert markup is not None
    callbacks = [
        button.callback_data for row in markup.inline_keyboard for button in row
    ]
    assert callbacks == [
        "staff:reviewed:TARA-DEMO-ABC123",
        "staff:contacted:TARA-DEMO-ABC123",
        "staff:unavailable:TARA-DEMO-ABC123",
    ]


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
# handle_staff_callback
# ---------------------------------------------------------------------------


async def test_handle_staff_callback_rejects_taps_outside_staff_group() -> None:
    context = _context(_bot_data("-1001234567890"))
    update, query, _ = _staff_update(
        "staff:reviewed:TARA-DEMO-ABC123", chat_id="-1009999999999"
    )

    await handle_staff_callback(update, context)

    assert query.edited == []
    assert query.answers == [{"text": "Staff group only.", "show_alert": True}]


async def test_handle_staff_callback_rejects_when_staff_chat_unconfigured() -> None:
    context = _context(_bot_data(""))
    update, query, _ = _staff_update("staff:reviewed:TARA-DEMO-ABC123")

    await handle_staff_callback(update, context)

    assert query.edited == []
    assert query.answers == [{"text": "Staff group only.", "show_alert": True}]


async def test_handle_staff_callback_marks_reviewed_and_keeps_followup_buttons() -> None:
    context = _context(_bot_data("-1001234567890"))
    update, query, _ = _staff_update("staff:reviewed:TARA-DEMO-ABC123")

    await handle_staff_callback(update, context)

    assert len(query.edited) == 1
    edit = query.edited[0]
    assert edit["parse_mode"] == ParseMode.HTML
    assert "📌 <b>Status:</b> ✅ Reviewed by @dara_sok · " in edit["text"]
    assert "ICT" in edit["text"]
    assert "🟡 Pending Review" not in edit["text"]
    assert "🏨 <b>New Demo Booking Request</b>" in edit["text"]

    markup = edit["reply_markup"]
    assert markup is not None
    callbacks = [
        button.callback_data for row in markup.inline_keyboard for button in row
    ]
    assert callbacks == [
        "staff:contacted:TARA-DEMO-ABC123",
        "staff:unavailable:TARA-DEMO-ABC123",
    ]
    assert query.answers[-1] == {"text": "Marked as reviewed"}


async def test_handle_staff_callback_marks_contacted_and_clears_buttons() -> None:
    context = _context(_bot_data("-1001234567890"))
    update, query, _ = _staff_update("staff:contacted:TARA-DEMO-ABC123")

    await handle_staff_callback(update, context)

    assert len(query.edited) == 1
    edit = query.edited[0]
    assert "📌 <b>Status:</b> 📞 Contacted by @dara_sok · " in edit["text"]
    assert "ICT" in edit["text"]
    assert "🟡 Pending Review" not in edit["text"]
    assert edit["reply_markup"] is None
    assert query.answers[-1] == {"text": "Marked as contacted"}


async def test_handle_staff_callback_marks_unavailable_with_staff_name_fallback() -> None:
    context = _context(_bot_data("-1001234567890"))
    user = SimpleNamespace(first_name="Sophea", last_name="", username=None, id=42)
    update, query, _ = _staff_update(
        "staff:unavailable:TARA-DEMO-ABC123", user=user
    )

    await handle_staff_callback(update, context)

    edit = query.edited[0]
    assert "📌 <b>Status:</b> ❌ Unavailable (Sophea · " in edit["text"]
    assert edit["reply_markup"] is None
    assert query.answers[-1] == {"text": "Marked as unavailable"}


# ---------------------------------------------------------------------------
# _is_staff_group and handler silencing
# ---------------------------------------------------------------------------


def test_is_staff_group_matches_only_configured_chat() -> None:
    context = _handler_context("-1001234567890")

    assert _is_staff_group(context, -1001234567890) is True
    assert _is_staff_group(context, 123456789) is False
    assert _is_staff_group(_handler_context(""), -1001234567890) is False


async def test_handle_text_is_silent_inside_staff_group() -> None:
    context = _handler_context("-1001234567890")
    chat_id = -1001234567890
    message = _FakeMessage(chat_id, text="Team, guest called back")
    update = SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=SimpleNamespace(id=chat_id),
    )

    await handle_text(update, context)

    assert message.replies == []
    assert context.bot.sent == []


async def test_handle_voice_is_silent_inside_staff_group() -> None:
    context = _handler_context("-1001234567890")
    chat_id = -1001234567890
    message = _FakeMessage(chat_id, voice=SimpleNamespace())
    update = SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=SimpleNamespace(id=chat_id),
    )

    await handle_voice(update, context)

    assert message.replies == []
    assert context.bot.sent == []


@pytest.mark.parametrize("chat_type", ["group", "supergroup", "channel"])
def test_should_ignore_chat_rejects_non_private_chats_when_staff_id_empty(
    chat_type: str,
) -> None:
    context = _handler_context("")
    chat = SimpleNamespace(id=-1001234567890, type=chat_type)

    assert _should_ignore_chat(context, chat) is True
    assert _should_ignore_chat(context, None, SimpleNamespace(chat=chat)) is True


@pytest.mark.parametrize("chat_type", ["group", "supergroup"])
async def test_handle_non_text_is_silent_in_group_chats_when_staff_id_empty(
    chat_type: str,
) -> None:
    context = _handler_context("")
    chat_id = -1001234567890
    message = _FakeMessage(chat_id)
    chat = SimpleNamespace(id=chat_id, type=chat_type)
    update = SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=chat,
    )

    await handle_non_text(update, context)

    assert message.replies == []
    assert context.bot.sent == []


async def test_handle_text_is_silent_in_group_chat_when_staff_id_empty() -> None:
    context = _handler_context("")
    chat_id = -1001234567890
    message = _FakeMessage(chat_id, text="Hello, what is the room rate?")
    update = SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=SimpleNamespace(id=chat_id, type="group"),
    )

    await handle_text(update, context)

    assert message.replies == []
    assert context.bot.sent == []


async def test_handle_voice_is_silent_in_group_chat_when_staff_id_empty() -> None:
    context = _handler_context("")
    chat_id = -1001234567890
    message = _FakeMessage(chat_id, voice=SimpleNamespace())
    update = SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=SimpleNamespace(id=chat_id, type="group"),
    )

    await handle_voice(update, context)

    assert message.replies == []
    assert context.bot.sent == []


_COMMAND_HANDLERS = [
    pytest.param(start_command, id="/start"),
    pytest.param(help_command, id="/help"),
    pytest.param(new_chat_command, id="/new"),
    pytest.param(start_booking_command, id="/book"),
    pytest.param(cancel_booking_command, id="/cancel"),
]


def _command_update(chat_id: int, chat_type: str) -> SimpleNamespace:
    message = _FakeMessage(chat_id, text="/start")
    return SimpleNamespace(
        effective_message=message,
        effective_user=_telegram_user(),
        effective_chat=SimpleNamespace(id=chat_id, type=chat_type),
    )


@pytest.mark.parametrize("handler", _COMMAND_HANDLERS)
async def test_all_commands_are_silent_in_group_chat_when_staff_id_empty(
    handler: Any,
) -> None:
    context = _handler_context("")
    chat_id = -1001234567890
    update = _command_update(chat_id, "group")

    await handler(update, context)

    assert update.effective_message.replies == []
    assert context.bot.sent == []


@pytest.mark.parametrize("handler", _COMMAND_HANDLERS)
async def test_all_commands_are_silent_in_configured_staff_group(
    handler: Any,
) -> None:
    context = _handler_context("-1001234567890")
    chat_id = -1001234567890
    update = _command_update(chat_id, "group")

    await handler(update, context)

    assert update.effective_message.replies == []
    assert context.bot.sent == []


def test_is_non_private_or_staff_chat_blocks_configured_staff_id_without_group_type() -> None:
    context = _handler_context("-1001234567890")

    assert (
        _is_non_private_or_staff_chat(
            context, SimpleNamespace(id=-1001234567890, type="private")
        )
        is True
    )
    assert (
        _is_non_private_or_staff_chat(
            context, SimpleNamespace(id=123456789, type="private")
        )
        is False
    )
    assert _is_non_private_or_staff_chat(context, None) is False


class _RecordingApplication:
    def __init__(self) -> None:
        self.handlers: list[Any] = []
        self.error_handlers: list[Any] = []

    def add_handler(self, handler: Any) -> None:
        self.handlers.append(handler)

    def add_error_handler(self, handler: Any) -> None:
        self.error_handlers.append(handler)


def test_register_handlers_excludes_status_updates_from_non_text() -> None:
    application = _RecordingApplication()
    register_handlers(application)  # type: ignore[arg-type]

    non_text_handlers = [
        handler
        for handler in application.handlers
        if getattr(handler, "callback", None) is handle_non_text
    ]
    assert len(non_text_handlers) == 1
    assert non_text_handlers[0].filters.check_update(
        Update(
            update_id=1,
            message=Message(
                message_id=1,
                date=datetime.now(UTC),
                chat=Chat(id=-1001234567890, type="supergroup"),
                new_chat_members=[User(id=42, first_name="New", is_bot=False)],
            ),
        )
    ) is False
    assert filters.StatusUpdate.ALL.check_update(
        Update(
            update_id=2,
            message=Message(
                message_id=2,
                date=datetime.now(UTC),
                chat=Chat(id=-1001234567890, type="supergroup"),
                new_chat_members=[User(id=42, first_name="New", is_bot=False)],
            ),
        )
    ) is True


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


# ---------------------------------------------------------------------------
# Published room rates and Telegram contacts
# ---------------------------------------------------------------------------


def test_room_options_show_published_rates() -> None:
    by_id = {room.id: room for room in ROOM_OPTIONS}
    studio = by_id["studio"].price_label
    assert "$35" in studio and "$45" in studio
    assert "green season" in studio.lower() and "high season" in studio.lower()
    assert "$140" in by_id["superior"].price_label
    assert "$180" in by_id["deluxe"].price_label
    assert "$200" in by_id["exec"].price_label
    assert "$240" in by_id["family"].price_label
    assert "$280" in by_id["tara"].price_label
    assert all("Quoted by Reservations" not in room.price_label for room in ROOM_OPTIONS)


def test_room_rate_note_mentions_tax_and_breakfast() -> None:
    lowered = ROOM_RATE_NOTE.lower()
    assert "tax" in lowered
    assert "breakfast" in lowered


def test_start_text_includes_telegram_contacts_and_fits_caption_limit() -> None:
    assert HOTEL_TELEGRAM in START_TEXT
    assert HOTEL_CHANNEL in START_TEXT
    assert len(START_TEXT) <= 1024
