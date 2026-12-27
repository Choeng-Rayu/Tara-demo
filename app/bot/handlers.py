"""Telegram handlers for the Tara Angkor Hotel assistant."""

from __future__ import annotations

import asyncio
import contextlib
import io
import logging
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from app.bot.booking import (
    booking_cta_keyboard,
    cancel_booking_command,
    clear_booking_session,
    handle_booking_callback,
    handle_booking_text,
    handle_staff_callback,
    should_offer_booking_button,
    start_booking_command,
    start_menu_keyboard,
)
from app.bot.formatting import (
    format_response_html,
    format_response_plain,
    split_and_format_html,
    telegram_text_length,
)
from app.rag.audio import is_non_speech_transcript

logger = logging.getLogger(__name__)

MAX_TELEGRAM_MESSAGE_LENGTH = 4096
RESPONSE_CHUNK_LENGTH = 3800
TYPING_INTERVAL_SECONDS = 4.0
MAX_VOICE_FILE_BYTES = 20 * 1024 * 1024

HOTEL_EMAIL = "reservation@taraangkorhotel.com"
HOTEL_PHONE = "+855 63 966 661"
HOTEL_WEBSITE = "taraangkorhotel.com"
HOTEL_TELEGRAM = "@taraangkor"
HOTEL_CHANNEL = "@taraangkorchannel"

START_TEXT = (
    "👋 Welcome to the Tara Angkor Hotel assistant!\n"
    "សូមស្វាគមន៍មកកាន់ជំនួយការ Tara Angkor Hotel!\n\n"
    "💬 Just type your question — or send a voice note 🎙️ — about rooms, packages, "
    "dining, spa, cooking class and hotel services.\n"
    "គ្រាន់តែវាយសំណួររបស់អ្នក — ឬផ្ញើសារជាសំឡេង 🎙️ — អំពីបន្ទប់ កញ្ចប់សេវាកម្ម "
    "ភោជនីយដ្ឋាន ស្ប៉ា ថ្នាក់ចម្អិនម្ហូប និងសេវាកម្មរបស់សណ្ឋាគារ។\n\n"
    "For example / ឧទាហរណ៍:\n"
    "• “What time is breakfast?”\n"
    "• “Romantic Package price”\n\n"
    "Or tap a quick button below 👇\n"
    "ឬចុចប៊ូតុងខាងក្រោម 👇\n\n"
    f"📧 {HOTEL_EMAIL}\n"
    f"📞 {HOTEL_PHONE}\n"
    f"💬 {HOTEL_TELEGRAM} · {HOTEL_CHANNEL}"
)

HELP_TEXT = (
    "🧭 How to use this assistant / របៀបប្រើប្រាស់ជំនួយការ\n\n"
    "/start – Welcome message / សារស្វាគមន៍\n"
    "/book – Interactive demo booking / សាកល្បងកក់បន្ទប់ (Demo)\n"
    "/cancel – Cancel booking demo / បោះបង់ការសាកល្បងកក់\n"
    "/new – Clear conversation memory / សម្អាតការចងចាំសន្ទនា\n"
    "/help – Show this help / បង្ហាញជំនួយនេះ\n\n"
    "Send a text question or a voice note about rooms, packages, dining, spa, cooking class, "
    "or hotel services.\n"
    "ផ្ញើសំណួរជាអក្សរ ឬសារជាសំឡេងអំពីបន្ទប់ កញ្ចប់សេវាកម្ម ភោជនីយដ្ឋាន ស្ប៉ា ថ្នាក់ចម្អិនម្ហូប "
    "ឬសេវាកម្មរបស់សណ្ឋាគារ។\n\n"
    "Contact / ទំនាក់ទំនង:\n"
    f"📧 {HOTEL_EMAIL}\n"
    f"📞 {HOTEL_PHONE}\n"
    f"💬 {HOTEL_TELEGRAM} · {HOTEL_CHANNEL}\n"
    f"🌐 {HOTEL_WEBSITE}"
)

NEW_CHAT_TEXT = (
    "🧹 Conversation memory cleared. You can start a new question.\n"
    "បានសម្អាតការចងចាំសន្ទនារួចរាល់។ អ្នកអាចចាប់ផ្តើមសំណួរថ្មីបាន។"
)

RATE_LIMIT_TEXT = (
    "⏳ You are sending messages too quickly. Please wait a moment and try again.\n"
    "អ្នកផ្ញើសារលឿនពេក។ សូមរង់ចាំបន្តិច ហើយព្យាយាមម្តងទៀត។"
)

NON_TEXT_TEXT = (
    "I can read text messages and listen to voice messages. Please send your question as text "
    "or a voice note.\n"
    "ខ្ញុំអាចអានសារជាអក្សរ និងស្តាប់សារជាសំឡេងបាន។ សូមផ្ញើសំណួររបស់អ្នកជាអក្សរ ឬជាសារសំឡេង។"
)

LISTENING_VOICE_TEXT = "🎧 Tara Angkor AI is listening to your voice..."

VOICE_DISABLED_TEXT = (
    "🎙️ Voice messages are currently disabled. Please send your question as text.\n"
    "សារជាសំឡេងត្រូវបានបិទបណ្ដោះអាសន្ន។ សូមផ្ញើសំណួរជាអក្សរ។"
)

VOICE_TOO_LONG_TEXT = (
    "⏳ That voice message is too long (max {max_seconds}s). Please send a shorter voice note "
    "or type your question.\n"
    "សារជាសំឡេងវែងពេក (អតិបរមា {max_seconds} វិនាទី)។ សូមផ្ញើសារខ្លីជាងនេះ ឬសរសេរជាអក្សរ។"
)

VOICE_TOO_LARGE_TEXT = (
    "⏳ That audio file is too large (max 20 MB). Please send a smaller voice note "
    "or type your question.\n"
    "ឯកសារសំឡេងធំពេក (អតិបរមា 20 MB)។ សូមផ្ញើសារតូចជាងនេះ ឬសរសេរជាអក្សរ។"
)

VOICE_UNCLEAR_TEXT = (
    "🎙️ I couldn't hear that clearly. Please try sending your voice message again or type your "
    "question.\n"
    "ខ្ញុំមិនអាចស្តាប់បានច្បាស់ទេ។ សូមព្យាយាមផ្ញើសំឡេងម្តងទៀត ឬសរសេរជាអក្សរ។"
)

VOICE_ERROR_TEXT = (
    "⚠️ Sorry, I couldn't process your voice message right now. Please try again or send a text "
    "message.\n"
    "សូមអភ័យទោស មិនអាចដំណើរការសារជាសំឡេងបានទេ។ សូមព្យាយាមម្តងទៀត ឬសរសេរជាអក្សរ។"
)

ERROR_TEXT = (
    "⚠️ Sorry, something went wrong while answering your question. Please try again in a moment.\n"
    "សូមអភ័យទោស មានបញ្ហាបច្ចេកទេសក្នុងការឆ្លើយសំណួររបស់អ្នក។ សូមព្យាយាមម្តងទៀតបន្តិចទៀត។\n\n"
    f"📧 {HOTEL_EMAIL} · 📞 {HOTEL_PHONE} · 🌐 {HOTEL_WEBSITE}"
)


class SlidingWindowRateLimiter:
    """Async in-memory per-user sliding-window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be positive")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._requests: dict[int, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def allow(self, user_id: int) -> bool:
        """Record a request for ``user_id`` and return whether it is allowed."""
        async with self._lock:
            now = time.monotonic()
            cutoff = now - self.window_seconds
            timestamps = self._requests[user_id]

            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= self.max_requests:
                return False

            timestamps.append(now)
            return True

    async def reset(self, user_id: int) -> None:
        """Forget all recorded requests for ``user_id``."""
        async with self._lock:
            self._requests.pop(user_id, None)


async def _typing_indicator(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """Keep sending the typing action until cancelled."""
    while True:
        with contextlib.suppress(TelegramError):
            await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)
        await asyncio.sleep(TYPING_INTERVAL_SECONDS)


async def _delete_status_message(status_msg: Any) -> None:
    """Delete a transient status message, ignoring Telegram failures."""
    if status_msg is None:
        return
    with contextlib.suppress(TelegramError):
        await status_msg.delete()


def _plain_fallback(chunk: str, sources: list[str] | None) -> str:
    """Build the plain-text fallback for one chunk."""
    if sources:
        cleaned = [source.strip() for source in sources if source and source.strip()]
        if cleaned:
            chunk = f"{chunk}\n\n📎 {' · '.join(cleaned)}"
    if len(chunk) > MAX_TELEGRAM_MESSAGE_LENGTH:
        chunk = chunk[:MAX_TELEGRAM_MESSAGE_LENGTH]
    return chunk


async def send_safe_reply(
    message,
    text: str,
    sources: list[str] | None = None,
    reply_markup=None,
) -> None:
    """Send a reply as HTML, splitting long text and falling back to plain text.

    ``reply_markup`` is attached to the last chunk only, on both the HTML path
    and the plain-text fallback path.
    """
    if not text or not text.strip() or not format_response_plain(text).strip():
        text = "I don't have an answer for that right now. Please contact the hotel for assistance."

    html_chunks, plain_chunks = split_and_format_html(
        text,
        sources=sources,
        max_length=RESPONSE_CHUNK_LENGTH,
    )
    last_index = len(html_chunks) - 1

    for index, html_chunk in enumerate(html_chunks):
        markup = reply_markup if index == last_index else None
        try:
            await message.reply_text(
                html_chunk,
                parse_mode=ParseMode.HTML,
                reply_markup=markup,
            )
        except BadRequest:
            logger.warning("Telegram rejected HTML reply; falling back to plain text.")
            fallback_sources = sources if index == last_index else None
            await message.reply_text(
                _plain_fallback(plain_chunks[index], fallback_sources),
                parse_mode=None,
                reply_markup=markup,
            )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    if _should_ignore_chat(context, update.effective_chat, message):
        return

    logo_path = Path(__file__).resolve().parent / "assets" / "logo.png"
    if logo_path.is_file():
        try:
            with open(logo_path, "rb") as photo_file:
                await message.reply_photo(
                    photo=photo_file,
                    caption=START_TEXT,
                    reply_markup=start_menu_keyboard(),
                )
            return
        except (TelegramError, OSError):
            logger.warning("Failed to send /start logo; falling back to text.", exc_info=True)

    await message.reply_text(START_TEXT, reply_markup=start_menu_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_message is None:
        return
    if _should_ignore_chat(context, update.effective_chat, update.effective_message):
        return
    await update.effective_message.reply_text(HELP_TEXT)


async def new_chat_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if _should_ignore_chat(context, chat, message):
        return

    rag_service = context.application.bot_data["rag_service"]
    await rag_service.reset_chat(user.id, chat.id)
    clear_booking_session(context.application.bot_data, user.id, chat.id)
    await message.reply_text(NEW_CHAT_TEXT)


def _is_staff_group(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> bool:
    """Return whether ``chat_id`` is the configured Reservations staff group."""
    settings = context.application.bot_data.get("settings")
    staff_chat_id = str(
        getattr(settings, "booking_staff_chat_id", "") or ""
    ).strip()
    return bool(staff_chat_id) and str(chat_id) == staff_chat_id


_NON_PRIVATE_CHAT_TYPES = frozenset({"group", "supergroup", "channel"})


def _should_ignore_chat(
    context: ContextTypes.DEFAULT_TYPE,
    chat: Any | None,
    message: Any | None = None,
) -> bool:
    """Ignore the staff group and any non-private group/supergroup/channel chat."""
    resolved_chat = chat if chat is not None else getattr(message, "chat", None)
    chat_type = str(getattr(resolved_chat, "type", "") or "").lower()
    if chat_type in _NON_PRIVATE_CHAT_TYPES:
        return True
    chat_id = getattr(resolved_chat, "id", None)
    return chat_id is not None and _is_staff_group(context, chat_id)


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None or message.text is None:
        return
    if _should_ignore_chat(context, chat, message):
        return

    user_text = message.text.strip()
    if not user_text:
        return

    if await handle_booking_text(update, context):
        return

    rate_limiter: SlidingWindowRateLimiter = context.application.bot_data["rate_limiter"]
    if not await rate_limiter.allow(user.id):
        await message.reply_text(RATE_LIMIT_TEXT)
        return

    rag_service = context.application.bot_data["rag_service"]
    settings = context.application.bot_data.get("settings")
    typing_task = asyncio.create_task(_typing_indicator(context, chat.id))
    try:
        reply = await rag_service.answer(user.id, chat.id, user_text)
        await send_safe_reply(
            message,
            reply.answer,
            sources=reply.sources
            if (settings and getattr(settings, "show_sources", False))
            else None,
            reply_markup=(
                booking_cta_keyboard()
                if should_offer_booking_button(user_text, reply.answer)
                else None
            ),
        )
    except Exception:
        logger.exception(
            "Failed to answer message for user %s in chat %s", user.id, chat.id
        )
        with contextlib.suppress(TelegramError):
            await message.reply_text(ERROR_TEXT)
    finally:
        typing_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await typing_task


QUICK_QUESTIONS = {
    "quick:rooms": "Tell me about the rooms and suites at Tara Angkor Hotel",
    "quick:packages": "What packages and special offers does Tara Angkor Hotel have?",
    "quick:dining": "Tell me about the restaurants, bars, and dining options at Tara Angkor Hotel",
    "quick:spa": "Tell me about Tara Spa, swimming pool, gym, and wellness facilities",
}

QUICK_QUESTIONS_WITH_BOOKING_CTA = frozenset({"quick:rooms", "quick:packages"})


async def handle_quick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if query is None or message is None or user is None or chat is None:
        return

    data = query.data or ""
    question = QUICK_QUESTIONS.get(data)
    if question is None:
        with contextlib.suppress(TelegramError):
            await query.answer()
        return

    with contextlib.suppress(TelegramError):
        await query.answer()

    rag_service = context.application.bot_data["rag_service"]
    settings = context.application.bot_data.get("settings")
    typing_task = asyncio.create_task(_typing_indicator(context, chat.id))
    try:
        reply = await rag_service.answer(user.id, chat.id, question)
        await send_safe_reply(
            message,
            reply.answer,
            sources=reply.sources
            if (settings and getattr(settings, "show_sources", False))
            else None,
            reply_markup=(
                booking_cta_keyboard()
                if data in QUICK_QUESTIONS_WITH_BOOKING_CTA
                else None
            ),
        )
    except Exception:
        logger.exception(
            "Failed to answer %s callback for user %s in chat %s", data, user.id, chat.id
        )
        with contextlib.suppress(TelegramError):
            await message.reply_text(ERROR_TEXT)
    finally:
        typing_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await typing_task


async def handle_non_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    chat = update.effective_chat
    if _should_ignore_chat(context, chat, message):
        return
    await message.reply_text(NON_TEXT_TEXT)


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Answer a voice or audio message by transcribing it and replying in kind."""
    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if message is None or user is None or chat is None:
        return
    if _should_ignore_chat(context, chat, message):
        return

    media = message.voice or message.audio
    if media is None:
        return

    settings = context.application.bot_data.get("settings")
    if settings is not None and not getattr(settings, "voice_enabled", True):
        await message.reply_text(VOICE_DISABLED_TEXT)
        return

    audio_client = context.application.bot_data.get("audio_client")
    if audio_client is None or not getattr(audio_client, "stt_model", ""):
        await message.reply_text(VOICE_DISABLED_TEXT)
        return

    rate_limiter: SlidingWindowRateLimiter = context.application.bot_data["rate_limiter"]
    if not await rate_limiter.allow(user.id):
        await message.reply_text(RATE_LIMIT_TEXT)
        return

    max_sec = int(getattr(settings, "voice_max_duration_seconds", 120))
    if media.duration and media.duration > max_sec:
        await message.reply_text(VOICE_TOO_LONG_TEXT.format(max_seconds=max_sec))
        return

    file_size = getattr(media, "file_size", None)
    if file_size and file_size > MAX_VOICE_FILE_BYTES:
        await message.reply_text(VOICE_TOO_LARGE_TEXT)
        return

    status_msg = await message.reply_text(LISTENING_VOICE_TEXT)
    status_deleted = False
    try:
        tg_file = await media.get_file()
        audio_bytes = bytes(await tg_file.download_as_bytearray())
        filename = getattr(media, "file_name", None) or (
            "voice.ogg" if message.voice else "audio.mp3"
        )

        transcript = await audio_client.transcribe(audio_bytes, filename=filename)

        await _delete_status_message(status_msg)
        status_deleted = True

        if is_non_speech_transcript(transcript):
            await message.reply_text(VOICE_UNCLEAR_TEXT)
            return

        rag_service = context.application.bot_data["rag_service"]
        typing_task = asyncio.create_task(_typing_indicator(context, chat.id))
        try:
            reply = await rag_service.answer(user.id, chat.id, transcript)
        finally:
            typing_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await typing_task

        markup = (
            booking_cta_keyboard()
            if should_offer_booking_button(transcript, reply.answer)
            else None
        )
        sources = (
            reply.sources
            if (settings and getattr(settings, "show_sources", False))
            else None
        )

        speech_bytes = None
        if audio_client.tts_model:
            speech_bytes = await audio_client.synthesize(reply.answer, response_format="opus")

        if speech_bytes:
            voice_io = io.BytesIO(speech_bytes)
            voice_io.name = "reply.ogg"
            caption_html = format_response_html(reply.answer, sources=sources)
            has_visible_answer = bool(format_response_plain(reply.answer).strip())
            try:
                if has_visible_answer and telegram_text_length(caption_html) <= 1024:
                    try:
                        await message.reply_voice(
                            voice=voice_io,
                            caption=caption_html,
                            parse_mode=ParseMode.HTML,
                            reply_markup=markup,
                        )
                        return
                    except BadRequest as exc:
                        if "forbidden" in str(exc).lower():
                            raise
                        logger.warning(
                            "Telegram rejected voice caption; sending voice and text separately."
                        )
                        voice_io.seek(0)
                        caption_plain = format_response_plain(reply.answer, sources=sources)
                        if has_visible_answer and telegram_text_length(caption_plain) <= 1024:
                            try:
                                await message.reply_voice(
                                    voice=voice_io,
                                    caption=caption_plain,
                                    reply_markup=markup,
                                )
                                return
                            except BadRequest as plain_exc:
                                if "forbidden" in str(plain_exc).lower():
                                    raise
                                logger.warning(
                                    "Telegram rejected plain voice caption; "
                                    "sending voice and text separately."
                                )
                                voice_io.seek(0)
                        await message.reply_voice(voice=voice_io)
                else:
                    await message.reply_voice(voice=voice_io)
                await send_safe_reply(message, reply.answer, sources=sources, reply_markup=markup)
                return
            except TelegramError as exc:
                logger.warning("Could not send voice reply (%s); falling back to text.", exc)

        reply_text = f'🎙️ "{transcript}"\n\n{reply.answer}'
        await send_safe_reply(message, reply_text, sources=sources, reply_markup=markup)
    except Exception:
        logger.exception(
            "Failed to process voice message for user %s in chat %s", user.id, chat.id
        )
        with contextlib.suppress(TelegramError):
            await message.reply_text(VOICE_ERROR_TEXT)
    finally:
        if not status_deleted:
            await _delete_status_message(status_msg)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(
        "Unhandled Telegram update error",
        exc_info=context.error,
    )


def register_handlers(application: Application) -> None:
    """Register all command, message, and error handlers on the application."""
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("book", start_booking_command))
    application.add_handler(CommandHandler("cancel", cancel_booking_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler(["new", "reset"], new_chat_command))
    application.add_handler(
        CallbackQueryHandler(handle_booking_callback, pattern=r"^book:")
    )
    application.add_handler(
        CallbackQueryHandler(handle_quick_callback, pattern=r"^quick:")
    )
    application.add_handler(
        CallbackQueryHandler(handle_staff_callback, pattern=r"^staff:")
    )
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text)
    )
    application.add_handler(
        MessageHandler((filters.VOICE | filters.AUDIO) & ~filters.COMMAND, handle_voice)
    )
    application.add_handler(
        MessageHandler(
            ~filters.TEXT & ~filters.COMMAND & ~filters.StatusUpdate.ALL, handle_non_text
        )
    )
    application.add_error_handler(error_handler)
