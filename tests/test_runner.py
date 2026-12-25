"""Tests for Telegram application construction, webhook URL normalization and start_bot."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from app.bot.runner import (
    build_telegram_application,
    normalize_webhook_url,
    start_bot,
)

TOKEN = "123456:TEST-token-for-unit-tests"


def _settings(**overrides: Any) -> SimpleNamespace:
    values: dict[str, Any] = {
        "telegram_bot_token": SecretStr(TOKEN),
        "telegram_mode": "polling",
        "telegram_webhook_url": "",
        "telegram_webhook_secret": "",
        "telegram_rate_limit_per_minute": 20,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_build_telegram_application_unwraps_secret_str_token() -> None:
    settings = _settings(telegram_rate_limit_per_minute=7)

    application = build_telegram_application(settings, rag_service=object())

    assert application.bot.token == TOKEN
    assert application.bot_data["settings"] is settings
    assert application.bot_data["rate_limiter"].max_requests == 7


def test_build_telegram_application_defaults_rate_limit_when_missing() -> None:
    settings = SimpleNamespace(
        telegram_bot_token=TOKEN,
        telegram_mode="polling",
    )

    application = build_telegram_application(settings, rag_service=object())

    assert application.bot_data["rate_limiter"].max_requests == 20


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("   ", ""),
        ("https://bot.example.com", "https://bot.example.com/webhook/telegram"),
        ("https://bot.example.com/", "https://bot.example.com/webhook/telegram"),
        ("  https://bot.example.com/  ", "https://bot.example.com/webhook/telegram"),
        (
            "https://bot.example.com/webhook/telegram",
            "https://bot.example.com/webhook/telegram",
        ),
        (
            "https://bot.example.com/webhook/telegram/",
            "https://bot.example.com/webhook/telegram",
        ),
        (
            "https://bot.example.com/base/path",
            "https://bot.example.com/base/path/webhook/telegram",
        ),
    ],
)
def test_normalize_webhook_url(raw: str, expected: str) -> None:
    assert normalize_webhook_url(raw) == expected


class _FakeBot:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def delete_webhook(self, **kwargs: Any) -> bool:
        self.calls.append({"method": "delete_webhook", **kwargs})
        return True

    async def set_webhook(self, **kwargs: Any) -> bool:
        self.calls.append({"method": "set_webhook", **kwargs})
        return True


class _FakeUpdater:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def start_polling(self, **kwargs: Any) -> None:
        self.calls.append(kwargs)


class _FakeApplication:
    def __init__(self) -> None:
        self.bot = _FakeBot()
        self.updater = _FakeUpdater()
        self.initialized = False
        self.started = False

    async def initialize(self) -> None:
        self.initialized = True

    async def start(self) -> None:
        self.started = True


async def test_start_bot_polling_deletes_webhook_first() -> None:
    application = _FakeApplication()
    settings = _settings(telegram_mode="polling")

    await start_bot(application, settings)  # type: ignore[arg-type]

    assert application.initialized and application.started
    assert application.bot.calls[0] == {
        "method": "delete_webhook",
        "drop_pending_updates": True,
    }
    assert len(application.updater.calls) == 1


async def test_start_bot_webhook_normalizes_url() -> None:
    application = _FakeApplication()
    settings = _settings(
        telegram_mode="webhook",
        telegram_webhook_url="https://bot.example.com/",
        telegram_webhook_secret="secret",
    )

    await start_bot(application, settings)  # type: ignore[arg-type]

    assert application.bot.calls[0]["method"] == "set_webhook"
    assert application.bot.calls[0]["url"] == "https://bot.example.com/webhook/telegram"
    assert application.bot.calls[0]["secret_token"] == "secret"


async def test_start_bot_webhook_requires_url() -> None:
    application = _FakeApplication()
    settings = _settings(telegram_mode="webhook", telegram_webhook_url="   ")

    with pytest.raises(ValueError, match="TELEGRAM_WEBHOOK_URL"):
        await start_bot(application, settings)  # type: ignore[arg-type]


async def test_start_bot_rejects_unknown_mode() -> None:
    application = _FakeApplication()
    settings = _settings(telegram_mode="carrier-pigeon")

    with pytest.raises(ValueError, match="Unsupported TELEGRAM_MODE"):
        await start_bot(application, settings)  # type: ignore[arg-type]
