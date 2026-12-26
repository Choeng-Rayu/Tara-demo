"""Inline-button demo booking wizard for the Tara Angkor Telegram assistant.

The wizard is intentionally a *demo*: it collects a guest's preferences, keeps
them in memory, and produces a clearly badged demo reference. No payment is
taken and no real reservation is created by this module.
"""

from __future__ import annotations

import contextlib
import html
import logging
import re
import secrets
import string
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

DEMO_REFERENCE_PREFIX = "TARA-DEMO-"
ROOM_PRICE_LABEL = "Published rate — Reservations confirm dates"
ROOM_RATE_NOTE = (
    "Rates include 10% government tax, 2% accommodation tax and breakfast. "
    "Prices can change without notice."
)
PACKAGE_SEASON_NOTE = "1 Oct 2026 – 31 Mar 2027 · tax & service included"
SESSION_TTL_SECONDS = 3600
SESSION_KEY = "booking_sessions"
_ICT = timezone(timedelta(hours=7))
_STAFF_STATUS_RE = re.compile(r"📌 <b>Status:</b> .*")

DEMO_BADGE = "🧪 DEMO ONLY — Not a real reservation & no payment is taken."
CONTACT_EMAIL = "reservation@taraangkorhotel.com"
CONTACT_PHONE = "+855 63 966 661"
WEBSITE = "taraangkorhotel.com"
WEBSITE_URL = "https://taraangkorhotel.com"

PackageTier = tuple[str, str, str]  # (tier_id, tier_name, price_label)


@dataclass(frozen=True)
class RoomOption:
    id: str
    name: str
    details: str
    price_label: str = ROOM_PRICE_LABEL


@dataclass(frozen=True)
class PackageOption:
    id: str
    name: str
    nights: int
    tiers: tuple[PackageTier, ...]
    season: str = PACKAGE_SEASON_NOTE


ROOM_OPTIONS: tuple[RoomOption, ...] = (
    RoomOption(
        "studio",
        "Studio Room",
        "30 m² · 1–2 guests",
        "$35/night green season (Apr–Sep) · $45/night high season (Oct–Mar)",
    ),
    RoomOption("superior", "Superior Room", "30 m² · 2–3 guests", "$140/night"),
    RoomOption("deluxe", "Deluxe Room", "35 m² · 2–3 guests", "$180/night"),
    RoomOption("exec", "Executive Suite", "57 m² · 2–4 guests", "$200/night"),
    RoomOption("family", "Family Suite", "75 m² · 2–4 guests", "$240/night"),
    RoomOption("tara", "Tara Suite", "115 m² · Hot Tub", "$280/night"),
)

PACKAGE_OPTIONS: tuple[PackageOption, ...] = (
    PackageOption(
        "staycation",
        "Staycation Package",
        2,
        (
            ("superior", "Superior", "$220"),
            ("deluxe", "Deluxe", "$245"),
            ("exec", "Executive Suite", "$350"),
        ),
    ),
    PackageOption(
        "spa",
        "Spa Retreat Package",
        2,
        (
            ("superior", "Superior", "$240"),
            ("deluxe", "Deluxe", "$265"),
            ("exec", "Executive Suite", "$370"),
        ),
    ),
    PackageOption(
        "cooking",
        "Tara Cooking Class Package",
        2,
        (
            ("superior", "Superior", "$310"),
            ("deluxe", "Deluxe", "$335"),
            ("exec", "Executive Suite", "$440"),
        ),
    ),
    PackageOption(
        "family",
        "Family Holidays Package",
        2,
        (
            ("sup_conn", "Superior Connecting", "$362"),
            ("family_suite", "Family Suite", "$492"),
        ),
    ),
    PackageOption(
        "winter",
        "Winter Getaway Package",
        3,
        (
            ("superior", "Superior", "$377"),
            ("deluxe", "Deluxe", "$413"),
            ("exec", "Executive Suite", "$572"),
        ),
    ),
    PackageOption(
        "romantic",
        "Romantic Package",
        3,
        (
            ("superior", "Superior", "$410"),
            ("deluxe", "Deluxe", "$447"),
            ("exec", "Executive Suite", "$605"),
        ),
    ),
)

GUEST_OPTIONS: tuple[str, ...] = (
    "1 Adult",
    "2 Adults",
    "2 Adults + 1 Child",
    "2 Adults + 2 Children",
    "3 Adults",
    "4 Adults",
)

SPECIAL_REQUEST_OPTIONS: tuple[str, ...] = (
    "Airport Shuttle",
    "Honeymoon Setup",
    "Late Check-out",
    "Quiet Room",
    "None",
)

_ROOMS_BY_ID = {room.id: room for room in ROOM_OPTIONS}
_PACKAGES_BY_ID = {pkg.id: pkg for pkg in PACKAGE_OPTIONS}

_REFUSAL_PHRASES: tuple[str, ...] = (
    "can't assist with",
    "can’t assist with",
    "can't help with",
    "can’t help with",
    "cannot assist with",
    "cannot help with",
    "only help with",
    "only assist with",
)

_BOOKING_KEYWORDS: tuple[str, ...] = (
    "stay",
    "room",
    "suite",
    "package",
    "price",
    "book",
    "reserve",
    "availab",
    "check-in",
    "romantic",
    "family",
    "staycation",
    "spa retreat",
    "បន្ទប់",
    "កក់",
    "តម្លៃ",
    "កញ្ចប់",
    "ទំនេរ",
    "ស្នាក់",
    "ស្វីត",
)

_DATE_FORMATS: tuple[str, ...] = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d %b",
    "%d %B",
)


@dataclass
class BookingSession:
    user_id: int
    chat_id: int
    selection_type: str = ""
    selection_id: str = ""
    selection_name: str = ""
    room_tier: str = ""
    price_label: str = ""
    check_in_date: date | None = None
    nights: int = 0
    guests_label: str = ""
    guest_name: str = ""
    contact: str = ""
    special_request: str = "None"
    awaiting_field: str | None = None
    updated_at: float = field(default_factory=time.monotonic)


def format_selection_label(session: BookingSession) -> str:
    """Return room/package label, including room tier for packages."""
    name = session.selection_name or "—"
    if session.selection_type == "package" and session.room_tier:
        return f"{name}, {session.room_tier}"
    return name


def _parse_guest_count(guests_label: str) -> int:
    return sum(int(n) for n in re.findall(r"\d+", guests_label or ""))


def extra_guest_note(session: BookingSession) -> str:
    """Note when a non-Family package has more than 2 guests."""
    if (
        session.selection_type == "package"
        and session.selection_id != "family"
        and _parse_guest_count(session.guests_label) > 2
    ):
        return (
            "Packages are for 2 people — the hotel will confirm the extra person "
            "and any additional charge."
        )
    return ""


def generate_demo_reference() -> str:
    """Return a demo reference code such as ``TARA-DEMO-7K2Q9Z``."""
    alphabet = string.ascii_uppercase + string.digits
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{DEMO_REFERENCE_PREFIX}{suffix}"


def parse_check_in_date(text: str, today: date | None = None) -> date | None:
    """Parse a guest-supplied check-in date, returning ``None`` if invalid."""
    reference = today or date.today()
    raw = " ".join((text or "").split())
    if not raw or len(raw) > 40:
        return None

    parsed: date | None = None
    for fmt in _DATE_FORMATS:
        try:
            candidate = datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
        if "%Y" not in fmt:
            candidate = candidate.replace(year=reference.year)
            if candidate < reference:
                try:
                    candidate = candidate.replace(year=reference.year + 1)
                except ValueError:
                    return None
        parsed = candidate
        break

    if parsed is None or parsed < reference:
        return None
    return parsed


def should_offer_booking_button(user_text: str, answer_text: str) -> bool:
    """Decide if the booking CTA should be attached to an assistant answer."""
    combined = f"{user_text}\n{answer_text}".lower()
    answer_lower = (answer_text or "").lower()
    if any(phrase in answer_lower for phrase in _REFUSAL_PHRASES):
        return False
    return any(keyword in combined for keyword in _BOOKING_KEYWORDS)


# ---------------------------------------------------------------------------
# Keyboards
# ---------------------------------------------------------------------------


def start_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🏨 Book a Room (Demo)", callback_data="book:start")],
            [
                InlineKeyboardButton("🛏️ Rooms & Suites", callback_data="quick:rooms"),
                InlineKeyboardButton("🎁 Packages", callback_data="quick:packages"),
            ],
            [
                InlineKeyboardButton("🍽️ Dining & Bars", callback_data="quick:dining"),
                InlineKeyboardButton("💆 Tara Spa", callback_data="quick:spa"),
            ],
        ]
    )


def booking_cta_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🏨 Book a Room (Demo)", callback_data="book:start")]]
    )


def _cancel_button() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton("❌ Cancel", callback_data="book:cancel")]


def _start_choices_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🛏️ Rooms & Suites", callback_data="book:type"),
                InlineKeyboardButton("🎁 Packages", callback_data="book:pkglist"),
            ],
            _cancel_button(),
        ]
    )


def type_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"{room.name} · {room.details}",
                callback_data=f"book:room:{room.id}",
            )
        ]
        for room in ROOM_OPTIONS
    ]
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="book:start")])
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def package_list_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"{pkg.name} · {pkg.nights} nights",
                callback_data=f"book:pkg:{pkg.id}",
            )
        ]
        for pkg in PACKAGE_OPTIONS
    ]
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="book:start")])
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def package_tier_keyboard(pkg_id: str) -> InlineKeyboardMarkup:
    pkg = _PACKAGES_BY_ID.get(pkg_id)
    rows: list[list[InlineKeyboardButton]] = []
    if pkg is not None:
        rows = [
            [
                InlineKeyboardButton(
                    f"{tier_name} · {price}",
                    callback_data=f"book:ptier:{pkg.id}:{tier_id}",
                )
            ]
            for tier_id, tier_name, price in pkg.tiers
        ]
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="book:pkglist")])
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def date_keyboard(today: date | None = None) -> InlineKeyboardMarkup:
    reference = today or date.today()
    offsets = ((1, "+1 day"), (2, "+2 days"), (3, "+3 days"), (7, "+7 days"),
               (14, "+14 days"), (30, "+30 days"))
    rows: list[list[InlineKeyboardButton]] = []
    for offset, label in offsets:
        target = reference + timedelta(days=offset)
        short = target.strftime("%d %b")
        rows.append(
            [
                InlineKeyboardButton(
                    f"📅 {label} · {short}",
                    callback_data=f"book:date:{target.isoformat()}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton("📅 Type Custom Date", callback_data="book:date:custom")
        ]
    )
    rows.append([InlineKeyboardButton("⬅️ Back", callback_data="book:start")])
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def nights_keyboard(check_in_date: date | None) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                f"{n} {'night' if n == 1 else 'nights'}",
                callback_data=f"book:nights:{n}",
            )
            for n in (1, 2, 3)
        ],
        [
            InlineKeyboardButton(
                f"{n} {'night' if n == 1 else 'nights'}",
                callback_data=f"book:nights:{n}",
            )
            for n in (4, 5, 7)
        ],
    ]
    if check_in_date is not None:
        rows.append(
            [
                InlineKeyboardButton(
                    f"⬅️ Change date ({check_in_date.strftime('%d %b')})",
                    callback_data="book:date:back",
                )
            ]
        )
    else:
        rows.append([InlineKeyboardButton("⬅️ Change date", callback_data="book:date:back")])
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def guests_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            GUEST_OPTIONS[idx],
            callback_data=f"book:guests:{idx}",
        )
        for idx in range(len(GUEST_OPTIONS))
    ]
    rows: list[list[InlineKeyboardButton]] = [
        buttons[start : start + 2] for start in range(0, len(buttons), 2)
    ]
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def skip_input_keyboard(field_name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "⏭️ Skip", callback_data=f"book:skip:{field_name}"
                )
            ],
            _cancel_button(),
        ]
    )


def special_request_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                option,
                callback_data=f"book:req:{idx}",
            )
        ]
        for idx, option in enumerate(SPECIAL_REQUEST_OPTIONS)
    ]
    rows.append(_cancel_button())
    return InlineKeyboardMarkup(rows)


def review_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✅ Confirm Demo Booking", callback_data="book:confirm")],
            [
                InlineKeyboardButton(
                    "✏️ Change Special Request", callback_data="book:req:back"
                )
            ],
            _cancel_button(),
        ]
    )


def receipt_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🌐 Visit taraangkorhotel.com", url=WEBSITE_URL)],
            [
                InlineKeyboardButton("🏨 New Demo Booking", callback_data="book:start"),
                InlineKeyboardButton("💬 Back to Chat", callback_data="book:done"),
            ],
        ]
    )


def staff_action_keyboard(reference: str, *, reviewed: bool = False) -> InlineKeyboardMarkup:
    """Build the inline action buttons shown on a staff booking card."""
    contacted = InlineKeyboardButton(
        "📞 Contacted", callback_data=f"staff:contacted:{reference}"
    )
    unavailable = InlineKeyboardButton(
        "❌ Unavailable", callback_data=f"staff:unavailable:{reference}"
    )
    if reviewed:
        rows = [[contacted, unavailable]]
    else:
        reviewed_button = InlineKeyboardButton(
            "✅ Mark Reviewed", callback_data=f"staff:reviewed:{reference}"
        )
        rows = [[reviewed_button, contacted], [unavailable]]
    return InlineKeyboardMarkup(rows)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def render_summary_html(session: BookingSession) -> str:
    """Render the review card with every user-supplied field HTML-escaped."""
    guest_name = html.escape(session.guest_name or "Guest")
    contact = html.escape(session.contact or "Not provided")
    special_request = html.escape(session.special_request or "None")
    selection_label = html.escape(format_selection_label(session))
    room_tier = html.escape(session.room_tier or "—")
    price_label = html.escape(session.price_label or ROOM_PRICE_LABEL)
    guests_label = html.escape(session.guests_label or "—")
    note = extra_guest_note(session)

    check_in = (
        session.check_in_date.strftime("%d %b %Y")
        if session.check_in_date is not None
        else "—"
    )
    if session.check_in_date is not None and session.nights > 0:
        check_out_date = session.check_in_date + timedelta(days=session.nights)
        check_out = check_out_date.strftime("%d %b %Y")
        nights_label = f"{session.nights} {'night' if session.nights == 1 else 'nights'}"
    else:
        check_out = "—"
        nights_label = "—"

    selection_type = "Package" if session.selection_type == "package" else "Room"
    lines = [
        DEMO_BADGE,
        "",
        "🏨 <b>Your Demo Booking Request</b>",
        "",
        f"• <b>{selection_type}:</b> {selection_label}",
    ]
    if session.selection_type != "package":
        lines.append(f"• <b>Details:</b> {room_tier or '—'}")
    lines.extend(
        [
            f"• <b>Price:</b> {price_label}",
            f"• <b>Check-in:</b> {check_in}",
            f"• <b>Nights:</b> {nights_label}",
            f"• <b>Check-out:</b> {check_out}",
            f"• <b>Guests:</b> {guests_label}",
        ]
    )
    if note:
        lines.append(f"⚠️ <i>{html.escape(note)}</i>")
    lines.extend(
        [
            f"• <b>Guest name:</b> {guest_name}",
            f"• <b>Contact:</b> {contact}",
            f"• <b>Special request:</b> {special_request}",
            "",
            "ℹ️ <i>A real reservation is only confirmed directly with Reservations.</i>",
        ]
    )
    return "\n".join(lines)


def render_receipt_html(
    session: BookingSession, reference: str, *, forwarded: bool = False
) -> str:
    """Render the final demo receipt card."""
    summary = render_summary_html(session)
    lines = [
        summary,
        "",
        f"🧾 <b>Demo reference:</b> <code>{html.escape(reference)}</code>",
        "",
        "<b>To make it real, contact Reservations:</b>",
        f"• 📧 {html.escape(CONTACT_EMAIL)}",
        f"• 📞 {html.escape(CONTACT_PHONE)}",
        f"• 🌐 {html.escape(WEBSITE)}",
    ]
    if not forwarded:
        lines.extend(["", "<i>This demo request was not sent anywhere.</i>"])

    return "\n".join(lines)


def _render_telegram_user_html(user: Any | None) -> str:
    """Render the requesting Telegram user without trusting any of its fields."""
    if user is None:
        return ""

    full_name = " ".join(
        part
        for part in (
            (getattr(user, "first_name", "") or "").strip(),
            (getattr(user, "last_name", "") or "").strip(),
        )
        if part
    )
    username = (getattr(user, "username", "") or "").strip().lstrip("@")
    user_id = getattr(user, "id", None)

    parts: list[str] = []
    if full_name:
        parts.append(html.escape(full_name))
    if username:
        parts.append(f"(@{html.escape(username)})")
    if not parts and user_id is not None:
        parts.append(f"ID {html.escape(str(user_id))}")
    return " ".join(parts) or "—"


def render_staff_notification_html(
    session: BookingSession, reference: str, user: Any | None = None
) -> str:
    """Render the HTML card posted to the Reservations staff group."""
    selection_name = html.escape(format_selection_label(session))
    price_label = html.escape(session.price_label or ROOM_PRICE_LABEL)
    guests_label = html.escape(session.guests_label or "—")
    note = extra_guest_note(session)
    guest_name = html.escape(session.guest_name or "Guest")
    contact = html.escape(session.contact or "Not provided")
    special_request = html.escape(session.special_request or "None")

    check_in = (
        session.check_in_date.strftime("%d %b %Y")
        if session.check_in_date is not None
        else "—"
    )
    if session.check_in_date is not None and session.nights > 0:
        check_out = (session.check_in_date + timedelta(days=session.nights)).strftime(
            "%d %b %Y"
        )
        nights_label = f"{session.nights} {'night' if session.nights == 1 else 'nights'}"
    else:
        check_out = "—"
        nights_label = f"{session.nights} night(s)"

    lines = [
        "🏨 <b>New Demo Booking Request</b>",
        "📌 <b>Status:</b> 🟡 Pending Review",
        "",
        f"🧾 <b>Reference:</b> <code>{html.escape(reference)}</code>",
        f"🛏️ <b>Room / Package:</b> {selection_name} ({price_label})",
        f"📅 <b>Check-in → Check-out:</b> {check_in} → {check_out} ({nights_label})",
        f"👥 <b>Guests:</b> {guests_label}",
    ]
    if note:
        lines.append(f"⚠️ <b>Extra Guest:</b> {html.escape(note)}")
    lines.extend(
        [
            f"🧑 <b>Guest Name:</b> {guest_name}",
            f"📞 <b>Contact:</b> {contact}",
            f"📝 <b>Special Request:</b> {special_request}",
        ]
    )
    telegram_user = _render_telegram_user_html(user)
    if telegram_user:
        lines.append(f"💬 <b>Telegram User:</b> {telegram_user}")
    received = datetime.now(_ICT).strftime("%d %b %Y, %H:%M ICT")
    lines.extend(
        [
            "",
            f"🕒 <b>Received:</b> {received}",
            "",
            "<i>ℹ️ Demo booking sent from Tara Angkor AI assistant.</i>",
        ]
    )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Session helpers
# ---------------------------------------------------------------------------


def _bot_data(context: ContextTypes.DEFAULT_TYPE) -> dict:
    application = getattr(context, "application", None)
    return getattr(application, "bot_data", {}) or {}


def _sessions(context: ContextTypes.DEFAULT_TYPE) -> dict[tuple[int, int], BookingSession]:
    bot_data = _bot_data(context)
    sessions = bot_data.get(SESSION_KEY)
    if not isinstance(sessions, dict):
        sessions = {}
        bot_data[SESSION_KEY] = sessions
    return sessions


def _prune_sessions(sessions: dict[tuple[int, int], BookingSession]) -> None:
    cutoff = time.monotonic() - SESSION_TTL_SECONDS
    stale = [key for key, sess in sessions.items() if sess.updated_at < cutoff]
    for key in stale:
        sessions.pop(key, None)


def clear_booking_session(bot_data: dict, user_id: int, chat_id: int) -> None:
    sessions = bot_data.get(SESSION_KEY)
    if isinstance(sessions, dict):
        sessions.pop((user_id, chat_id), None)


def _get_session(
    context: ContextTypes.DEFAULT_TYPE, user_id: int, chat_id: int
) -> BookingSession | None:
    sessions = _sessions(context)
    _prune_sessions(sessions)
    return sessions.get((user_id, chat_id))


def _store_session(
    context: ContextTypes.DEFAULT_TYPE, session: BookingSession
) -> BookingSession:
    session.updated_at = time.monotonic()
    _sessions(context)[(session.user_id, session.chat_id)] = session
    return session


# ---------------------------------------------------------------------------
# Delivery helpers
# ---------------------------------------------------------------------------


async def _deliver_callback(
    query,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    message = getattr(query, "message", None)
    if message is None:
        return
    if getattr(message, "photo", None):
        await message.reply_text(
            text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        await query.edit_message_text(
            text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
        )
    except BadRequest as exc:
        if "not modified" in str(exc).lower():
            return
        raise


async def _notify_staff_group(
    query: Any,
    context: ContextTypes.DEFAULT_TYPE,
    session: BookingSession,
    reference: str,
) -> bool:
    """Post the demo booking card to the Reservations group when configured."""
    settings = _bot_data(context).get("settings")
    chat_id = str(getattr(settings, "booking_staff_chat_id", "") or "").strip()
    if not chat_id:
        return False

    text = render_staff_notification_html(
        session, reference, getattr(query, "from_user", None)
    )
    try:
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=staff_action_keyboard(reference),
        )
    except Exception:
        logger.warning(
            "Failed to notify staff group about demo booking %s.",
            reference,
            exc_info=True,
        )
        return False
    return True


def _after_date_prompt(session: BookingSession) -> tuple[str, InlineKeyboardMarkup]:
    if session.selection_type == "package":
        prompt = (
            f"👥 <b>How many guests will be staying?</b>\n"
            f"<i>{html.escape(session.selection_name)}</i>"
        )
        if session.selection_id != "family":
            prompt += (
                "\n<i>(Packages are for 2 people — the hotel will confirm any extra person.)</i>"
            )
        return prompt, guests_keyboard()
    check_in_text = (
        session.check_in_date.strftime("%d %b %Y")
        if session.check_in_date is not None
        else "—"
    )
    return (
        "🌙 <b>How many nights would you like to stay?</b>\n"
        f"<i>Check-in {check_in_text}</i>",
        nights_keyboard(session.check_in_date),
    )


def _name_prompt(session: BookingSession) -> str:
    return (
        "🧑 <b>What name should we use for the reservation?</b>\n"
        "Type the guest name, or tap Skip."
    )


def _contact_prompt(session: BookingSession) -> str:
    return (
        "📞 <b>How can Reservations reach you?</b>\n"
        "Share an email or phone number, or tap Skip."
    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _is_non_private_or_staff_chat(context: ContextTypes.DEFAULT_TYPE, chat: Any | None) -> bool:
    if chat is None:
        return False
    chat_type = str(getattr(chat, "type", "") or "").lower()
    if chat_type in {"group", "supergroup", "channel"}:
        return True
    staff_chat_id = str(
        getattr(_bot_data(context).get("settings"), "booking_staff_chat_id", "") or ""
    ).strip()
    chat_id = getattr(chat, "id", None)
    return bool(staff_chat_id) and chat_id is not None and str(chat_id) == staff_chat_id


async def start_booking_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if _is_non_private_or_staff_chat(context, chat):
        return

    session = BookingSession(user_id=user.id, chat_id=chat.id)
    _store_session(context, session)
    text = (
        "🏨 <b>Book a Room (Demo)</b>\n\n"
        f"{DEMO_BADGE}\n\n"
        "Let's pick what you'd like: a room or one of our seasonal packages."
    )
    await message.reply_text(
        text,
        reply_markup=_start_choices_keyboard(),
        parse_mode=ParseMode.HTML,
    )


async def cancel_booking_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if _is_non_private_or_staff_chat(context, chat):
        return
    clear_booking_session(_bot_data(context), user.id, chat.id)
    await message.reply_text(
        "❌ Demo booking cancelled. No reservation was made.",
        reply_markup=booking_cta_keyboard(),
    )


# ---------------------------------------------------------------------------
# Callback handler
# ---------------------------------------------------------------------------


async def handle_booking_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    data = query.data or ""
    if not data.startswith("book:"):
        return

    user = query.from_user
    message = query.message
    chat = getattr(message, "chat", None)
    if user is None or chat is None:
        return

    _prune_sessions(_sessions(context))
    key = (user.id, chat.id)

    if data == "book:done":
        clear_booking_session(_bot_data(context), user.id, chat.id)
        with contextlib.suppress(TelegramError):
            await message.delete()
        return

    if data == "book:cancel":
        clear_booking_session(_bot_data(context), user.id, chat.id)
        await _deliver_callback(
            query,
            "❌ Demo booking cancelled. No reservation was made.",
            booking_cta_keyboard(),
        )
        return

    if data == "book:start":
        session = BookingSession(user_id=user.id, chat_id=chat.id)
        _store_session(context, session)
        await _deliver_callback(
            query,
            "🏨 <b>Book a Room (Demo)</b>\n\n"
            f"{DEMO_BADGE}\n\n"
            "Let's pick what you'd like: a room or one of our seasonal packages.",
            _start_choices_keyboard(),
        )
        return

    sessions = _sessions(context)
    session = sessions.get(key)
    if session is None:
        session = BookingSession(user_id=user.id, chat_id=chat.id)
        _store_session(context, session)

    if data == "book:type":
        await _deliver_callback(
            query,
            "🛏️ <b>Choose a room or suite</b>\n"
            "<i>Published 2025–2027 rates are per room per night for 1–2 guests and "
            "include government tax, accommodation tax and breakfast.</i>",
            type_keyboard(),
        )
        return

    if data == "book:pkglist":
        await _deliver_callback(
            query,
            "🎁 <b>Seasonal packages</b>\n"
            f"<i>{html.escape(PACKAGE_SEASON_NOTE)}</i>\n\n"
            "Select a package to see room tiers and rates.",
            package_list_keyboard(),
        )
        return

    if data.startswith("book:room:"):
        room = _ROOMS_BY_ID.get(data.rsplit(":", 1)[-1])
        if room is None:
            await _deliver_callback(query, "Sorry, that room is unavailable.", type_keyboard())
            return
        session.selection_type = "room"
        session.selection_id = room.id
        session.selection_name = room.name
        session.room_tier = room.details
        session.price_label = room.price_label
        session.nights = 0
        _store_session(context, session)
        await _deliver_callback(
            query,
            f"🛏️ <b>{html.escape(room.name)}</b>\n"
            f"<i>{html.escape(room.details)}</i>\n"
            f"<b>Price:</b> {html.escape(room.price_label)}\n\n"
            f"<i>{html.escape(ROOM_RATE_NOTE)}</i>\n\n"
            "📅 <b>Choose your check-in date</b>",
            date_keyboard(),
        )
        return

    if data.startswith("book:pkg:"):
        pkg = _PACKAGES_BY_ID.get(data.rsplit(":", 1)[-1])
        if pkg is None:
            await _deliver_callback(
                query, "Sorry, that package is unavailable.", package_list_keyboard()
            )
            return
        await _deliver_callback(
            query,
            f"🎁 <b>{html.escape(pkg.name)}</b>\n"
            f"<i>{pkg.nights} nights · {html.escape(pkg.season)}</i>\n\n"
            "Choose a room tier:",
            package_tier_keyboard(pkg.id),
        )
        return

    if data.startswith("book:ptier:"):
        parts = data.split(":")
        if len(parts) != 4:
            return
        _, _, pkg_id, tier_id = parts
        pkg = _PACKAGES_BY_ID.get(pkg_id)
        tier = next((t for t in pkg.tiers if t[0] == tier_id), None) if pkg else None
        if pkg is None or tier is None:
            await _deliver_callback(
                query, "Sorry, that package tier is unavailable.", package_list_keyboard()
            )
            return
        _, tier_name, price_label = tier
        session.selection_type = "package"
        session.selection_id = pkg.id
        session.selection_name = pkg.name
        session.room_tier = tier_name
        session.price_label = price_label
        session.nights = pkg.nights
        _store_session(context, session)
        await _deliver_callback(
            query,
            f"🎁 <b>{html.escape(pkg.name)}</b>\n"
            f"<i>{tier_name} · {pkg.nights} nights · {html.escape(price_label)}</i>\n\n"
            "📅 <b>Choose your check-in date</b>",
            date_keyboard(),
        )
        return

    if data == "book:date:back":
        await _deliver_callback(
            query,
            "📅 <b>Choose your check-in date</b>",
            date_keyboard(),
        )
        return

    if data == "book:date:custom":
        session.awaiting_field = "custom_date"
        _store_session(context, session)
        await _deliver_callback(
            query,
            "📅 <b>Type your check-in date</b>\n"
            "Examples: <code>2026-12-30</code>, <code>30/12/2026</code>, "
            "<code>30 Dec</code>, <code>30 Dec 2026</code>.",
            skip_input_keyboard("custom_date"),
        )
        return

    if data.startswith("book:date:"):
        raw_date = data.split("book:date:", 1)[1]
        parsed = parse_check_in_date(raw_date)
        if parsed is None:
            await _deliver_callback(
                query,
                "⚠️ That date isn't valid. Please pick a future check-in date.",
                date_keyboard(),
            )
            return
        session.check_in_date = parsed
        session.awaiting_field = None
        _store_session(context, session)
        prompt, keyboard = _after_date_prompt(session)
        await _deliver_callback(query, prompt, keyboard)
        return

    if data.startswith("book:nights:"):
        try:
            nights = int(data.rsplit(":", 1)[-1])
        except ValueError:
            return
        if nights < 1 or nights > 30:
            await _deliver_callback(
                query,
                "Please choose between 1 and 30 nights.",
                nights_keyboard(session.check_in_date),
            )
            return
        session.nights = nights
        _store_session(context, session)
        check_in = (
            session.check_in_date.strftime("%d %b %Y")
            if session.check_in_date is not None
            else "—"
        )
        await _deliver_callback(
            query,
            f"👥 <b>How many guests will be staying?</b>\n"
            f"<i>Check-in {check_in} · {nights} nights</i>",
            guests_keyboard(),
        )
        return

    if data.startswith("book:guests:"):
        try:
            idx = int(data.rsplit(":", 1)[-1])
        except ValueError:
            return
        if idx < 0 or idx >= len(GUEST_OPTIONS):
            await _deliver_callback(query, "Please choose a valid guest count.", guests_keyboard())
            return
        session.guests_label = GUEST_OPTIONS[idx]
        session.awaiting_field = "name"
        _store_session(context, session)
        prompt = _name_prompt(session)
        if note := extra_guest_note(session):
            prompt = f"⚠️ <i>{html.escape(note)}</i>\n\n{prompt}"
        await _deliver_callback(query, prompt, skip_input_keyboard("name"))
        return

    if data.startswith("book:skip:"):
        field_name = data.rsplit(":", 1)[-1]
        if field_name == "custom_date":
            session.awaiting_field = None
            _store_session(context, session)
            await _deliver_callback(
                query, "📅 <b>Choose your check-in date</b>", date_keyboard()
            )
            return
        if field_name == "name":
            session.guest_name = ""
            session.awaiting_field = "contact"
            _store_session(context, session)
            await _deliver_callback(
                query, _contact_prompt(session), skip_input_keyboard("contact")
            )
            return
        if field_name == "contact":
            session.contact = ""
            session.awaiting_field = None
            _store_session(context, session)
            await _deliver_callback(
                query,
                "✨ <b>Any special requests?</b>",
                special_request_keyboard(),
            )
            return
        return

    if data == "book:req:back":
        await _deliver_callback(
            query,
            "✨ <b>Any special requests?</b>",
            special_request_keyboard(),
        )
        return

    if data.startswith("book:req:"):
        try:
            idx = int(data.rsplit(":", 1)[-1])
        except ValueError:
            return
        if idx < 0 or idx >= len(SPECIAL_REQUEST_OPTIONS):
            await _deliver_callback(
                query,
                "Please choose a special request option.",
                special_request_keyboard(),
            )
            return
        session.special_request = SPECIAL_REQUEST_OPTIONS[idx]
        session.awaiting_field = None
        _store_session(context, session)
        await _deliver_callback(
            query,
            render_summary_html(session),
            review_keyboard(),
        )
        return

    if data == "book:confirm":
        await _confirm_booking(query, context, session)
        return


async def _confirm_booking(
    query,
    context: ContextTypes.DEFAULT_TYPE,
    session: BookingSession,
) -> None:
    reference = generate_demo_reference()
    if session.check_in_date is None:
        session.check_in_date = date.today()
    if session.nights <= 0:
        session.nights = 1

    check_out = session.check_in_date + timedelta(days=session.nights)
    repo = _lookup_repo(context)
    if repo is not None:
        try:
            from app.db.repository import DemoBookingInput

            booking = DemoBookingInput(
                reference_code=reference,
                telegram_user_id=session.user_id,
                telegram_chat_id=session.chat_id,
                selection_type=session.selection_type or "room",
                selection_name=format_selection_label(session),
                price_label=session.price_label or ROOM_PRICE_LABEL,
                check_in_date=session.check_in_date,
                check_out_date=check_out,
                nights=session.nights,
                guests_label=session.guests_label or "Not specified",
                guest_name=session.guest_name,
                contact=session.contact,
                special_request=session.special_request or "None",
            )
            await repo.save_demo_booking(booking)
        except Exception:
            logger.warning(
                "Failed to persist demo booking %s; continuing with receipt only.",
                reference,
                exc_info=True,
            )

    notified = await _notify_staff_group(query, context, session, reference)

    receipt = render_receipt_html(session, reference, forwarded=notified)
    if notified:
        receipt = (
            f"{receipt}\n\n"
            "📨 <i>Your demo request has been forwarded to our Reservations team group.</i>"
        )
    clear_booking_session(_bot_data(context), session.user_id, session.chat_id)
    await _deliver_callback(query, receipt, receipt_keyboard())


def _lookup_repo(context: ContextTypes.DEFAULT_TYPE) -> object | None:
    bot_data = _bot_data(context)
    rag_service = bot_data.get("rag_service")
    repo = getattr(rag_service, "repo", None)
    if repo is None:
        return None
    if not hasattr(repo, "save_demo_booking"):
        return None
    return repo


# ---------------------------------------------------------------------------
# Staff group callbacks
# ---------------------------------------------------------------------------


async def handle_staff_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Update the status line of a staff booking card from its inline buttons."""
    query = update.callback_query
    message = update.effective_message
    user = update.effective_user
    if query is None or message is None or user is None:
        return

    settings = _bot_data(context).get("settings")
    staff_chat_id = str(
        getattr(settings, "booking_staff_chat_id", "") or ""
    ).strip()
    message_chat_id = str(
        getattr(message, "chat_id", "")
        or getattr(getattr(message, "chat", None), "id", "")
    )
    if not staff_chat_id or message_chat_id != staff_chat_id:
        await query.answer("Staff group only.", show_alert=True)
        return

    parts = (query.data or "").split(":", 2)
    if len(parts) != 3:
        await query.answer("Unknown action.", show_alert=True)
        return
    _, action, reference = parts

    username = (getattr(user, "username", "") or "").strip()
    if username:
        actor = "@" + html.escape(username)
    else:
        first_name = (getattr(user, "first_name", "") or "").strip()
        actor = html.escape(first_name or "Staff")
    ts = datetime.now(_ICT).strftime("%H:%M ICT")

    if action == "reviewed":
        status_html = f"📌 <b>Status:</b> ✅ Reviewed by {actor} · {ts}"
        toast = "Marked as reviewed"
        next_markup: InlineKeyboardMarkup | None = staff_action_keyboard(
            reference, reviewed=True
        )
    elif action == "contacted":
        status_html = f"📌 <b>Status:</b> 📞 Contacted by {actor} · {ts}"
        toast = "Marked as contacted"
        next_markup = None
    elif action == "unavailable":
        status_html = f"📌 <b>Status:</b> ❌ Unavailable ({actor} · {ts})"
        toast = "Marked as unavailable"
        next_markup = None
    else:
        await query.answer("Unknown action.", show_alert=True)
        return

    current_html = (
        getattr(message, "text_html", None) or getattr(message, "text", "") or ""
    )
    updated_html, replaced = _STAFF_STATUS_RE.subn(
        lambda _match: status_html, current_html, count=1
    )
    if not replaced:
        updated_html = f"{current_html}\n{status_html}" if current_html else status_html

    with contextlib.suppress(BadRequest):
        await query.edit_message_text(
            text=updated_html,
            parse_mode=ParseMode.HTML,
            reply_markup=next_markup,
        )
    await query.answer(toast)


# ---------------------------------------------------------------------------
# Free-text entry
# ---------------------------------------------------------------------------


async def handle_booking_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return False
    raw_text = (message.text or "").strip()
    if not raw_text:
        return False

    session = _get_session(context, user.id, chat.id)
    if session is None or session.awaiting_field is None:
        return False

    field_name = session.awaiting_field
    text = raw_text[:200]

    if field_name == "custom_date":
        parsed = parse_check_in_date(text)
        if parsed is None:
            await message.reply_text(
                "⚠️ I couldn't read that date. Try <code>2026-12-30</code>, "
                "<code>30/12/2026</code>, or <code>30 Dec</code>.",
                reply_markup=skip_input_keyboard("custom_date"),
                parse_mode=ParseMode.HTML,
            )
            return True
        session.check_in_date = parsed
        session.awaiting_field = None
        _store_session(context, session)
        prompt, keyboard = _after_date_prompt(session)
        await message.reply_text(prompt, reply_markup=keyboard, parse_mode=ParseMode.HTML)
        return True

    if field_name == "name":
        session.guest_name = text
        session.awaiting_field = "contact"
        _store_session(context, session)
        prompt = _contact_prompt(session)
        if note := extra_guest_note(session):
            prompt = f"⚠️ <i>{html.escape(note)}</i>\n\n{prompt}"
        await message.reply_text(
            prompt,
            reply_markup=skip_input_keyboard("contact"),
            parse_mode=ParseMode.HTML,
        )
        return True

    if field_name == "contact":
        session.contact = text
        session.awaiting_field = None
        _store_session(context, session)
        await message.reply_text(
            "✨ <b>Any special requests?</b>",
            reply_markup=special_request_keyboard(),
            parse_mode=ParseMode.HTML,
        )
        return True

    return False
