"""Telegram application construction and lifecycle management."""

from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import Application

from app.bot.handlers import SlidingWindowRateLimiter, register_handlers
from app.config import Settings
from app.rag.audio import RayuCodeAudioClient
from app.rag.service import RagService

logger = logging.getLogger(__name__)

WEBHOOK_PATH_SUFFIX = "/webhook/telegram"


def normalize_webhook_url(url: str) -> str:
    """Return a canonical webhook URL ending in ``/webhook/telegram``."""
    cleaned = (url or "").strip().rstrip("/")
    if not cleaned:
        return ""
    if not cleaned.endswith(WEBHOOK_PATH_SUFFIX):
        cleaned = f"{cleaned}{WEBHOOK_PATH_SUFFIX}"
    return cleaned


def build_telegram_application(settings: Settings, rag_service: RagService) -> Application:
    """Create and configure the PTB ``Application`` with handlers and shared state."""
    raw_token = settings.telegram_bot_token
    token = (
        raw_token.get_secret_value()
        if hasattr(raw_token, "get_secret_value")
        else str(raw_token)
    )
    application = Application.builder().token(token).build()

    application.bot_data["rag_service"] = rag_service
    application.bot_data["settings"] = settings
    application.bot_data["booking_sessions"] = {}
    application.bot_data["audio_client"] = (
        RayuCodeAudioClient(settings)
        if hasattr(settings, "rayucode_base_url") and hasattr(settings, "rayucode_api_key")
        else None
    )
    application.bot_data["rate_limiter"] = SlidingWindowRateLimiter(
        max_requests=getattr(settings, "telegram_rate_limit_per_minute", 20),
        window_seconds=getattr(settings, "rate_limit_window_seconds", 60.0),
    )

    register_handlers(application)
    return application


async def start_bot(application: Application, settings: Settings) -> None:
    """Initialize the application and start receiving updates."""
    await application.initialize()
    await application.start()

    if settings.telegram_mode == "webhook":
        webhook_url = normalize_webhook_url(settings.telegram_webhook_url or "")
        if not webhook_url:
            raise ValueError(
                "TELEGRAM_WEBHOOK_URL is required when TELEGRAM_MODE=webhook"
            )
        await application.bot.set_webhook(
            url=webhook_url,
            secret_token=settings.telegram_webhook_secret or None,
            allowed_updates=Update.ALL_TYPES,
            drop_pending_updates=True,
        )
        logger.info("Telegram bot started in webhook mode: %s", webhook_url)
        return

    if settings.telegram_mode != "polling":
        raise ValueError(
            f"Unsupported TELEGRAM_MODE={settings.telegram_mode!r}; use 'polling' or 'webhook'"
        )

    if application.updater is None:
        raise RuntimeError("Application was built without an updater for polling mode")

    # Clear any leftover webhook so polling never fails with Telegram 409 Conflict.
    await application.bot.delete_webhook(drop_pending_updates=True)
    await application.updater.start_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )
    logger.info("Telegram bot started in polling mode")


async def stop_bot(application: Application) -> None:
    """Stop polling/webhook updates and shut the application down cleanly."""
    try:
        if application.updater is not None and application.updater.running:
            await application.updater.stop()
        if application.running:
            await application.stop()
    finally:
        try:
            audio_client = application.bot_data.get("audio_client")
            if audio_client is not None:
                await audio_client.close()
        finally:
            await application.shutdown()
