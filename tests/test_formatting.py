"""Tests for Telegram formatting utilities and the rate limiter."""

from __future__ import annotations

import pytest

from app.bot.formatting import (
    MAX_TELEGRAM_MESSAGE_LENGTH,
    format_response_html,
    split_and_format_html,
    split_telegram_message,
)


def test_format_escapes_html_special_characters() -> None:
    raw = "Rooms < 50$ & breakfast > 6am <script>alert(1)</script>"
    rendered = format_response_html(raw)

    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "&amp;" in rendered
    assert "&gt;" in rendered


def test_format_preserves_plain_text_content() -> None:
    rendered = format_response_html("Hello <b>world</b>")
    assert rendered == "Hello &lt;b&gt;world&lt;/b&gt;"


def test_format_converts_bold_markers_after_escaping() -> None:
    rendered = format_response_html("**Rooms** & **Spa** <tag>")
    assert rendered == "<b>Rooms</b> &amp; <b>Spa</b> &lt;tag&gt;"


def test_format_escapes_bold_inner_content() -> None:
    rendered = format_response_html("**<b>nested</b>**")
    assert rendered == "<b>&lt;b&gt;nested&lt;/b&gt;</b>"


def test_format_appends_sources_footer_escaped_and_italic() -> None:
    rendered = format_response_html("Answer", sources=["Rooms <FAQ>", "Spa & Wellness"])
    assert rendered.endswith("<i>Sources: Rooms &lt;FAQ&gt;, Spa &amp; Wellness</i>")
    assert "<b>" not in rendered


def test_format_ignores_empty_sources() -> None:
    assert format_response_html("Answer", sources=[]) == "Answer"
    assert format_response_html("Answer", sources=["", "   "]) == "Answer"


def test_split_short_text_returns_single_chunk() -> None:
    assert split_telegram_message("short message") == ["short message"]


def test_split_empty_text_returns_empty_list() -> None:
    assert split_telegram_message("") == []


def test_split_rejects_non_positive_max_length() -> None:
    with pytest.raises(ValueError):
        split_telegram_message("text", max_length=0)


def test_split_prefers_paragraph_boundary() -> None:
    first = "A" * 30
    second = "B" * 30
    text = f"{first}\n\n{second}"
    chunks = split_telegram_message(text, max_length=40)

    assert chunks == [f"{first}\n\n", second]
    assert all(len(chunk) <= 40 for chunk in chunks)
    assert "".join(chunks) == text


def test_split_prefers_line_then_space_boundaries() -> None:
    text = "line one\nline two\nline three"
    chunks = split_telegram_message(text, max_length=12)

    assert all(len(chunk) <= 12 for chunk in chunks)
    assert "".join(chunks) == text


def test_split_hard_cuts_oversized_token() -> None:
    text = "X" * 25
    chunks = split_telegram_message(text, max_length=10)

    assert chunks == ["X" * 10, "X" * 10, "X" * 5]
    assert "".join(chunks) == text


def test_split_preserves_khmer_unicode_text() -> None:
    khmer = "សួស្តី! សូមស្វាគមន៍មកកាន់សណ្ឋាគារ Tara Angkor។ " * 10
    chunks = split_telegram_message(khmer, max_length=50)

    assert len(chunks) > 1
    assert all(len(chunk) <= 50 for chunk in chunks)
    assert "".join(chunks) == khmer
    assert any("សណ្ឋាគារ" in chunk for chunk in chunks)


def test_split_never_exceeds_telegram_limit() -> None:
    text = ("Paragraph with words and ខ្មែរ text.\n\n" * 400).strip()
    chunks = split_telegram_message(text)

    assert len(chunks) > 1
    assert all(len(chunk) <= MAX_TELEGRAM_MESSAGE_LENGTH for chunk in chunks)
    assert "".join(chunks) == text


def test_split_and_format_html_aligns_chunks_and_adds_sources_once() -> None:
    text = "word " * 100
    html_chunks, plain_chunks = split_and_format_html(
        text, sources=["FAQ"], max_length=60
    )

    assert len(html_chunks) == len(plain_chunks) > 1
    assert html_chunks[-1].endswith("<i>Sources: FAQ</i>")
    assert all("<i>Sources" not in chunk for chunk in html_chunks[:-1])
    assert "".join(plain_chunks) == text


def test_split_and_format_html_handles_empty_text() -> None:
    html_chunks, plain_chunks = split_and_format_html("")
    assert html_chunks == [""]
    assert plain_chunks == [""]


async def test_rate_limiter_allows_within_window() -> None:
    from app.bot.handlers import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60.0)

    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is False


async def test_rate_limiter_is_per_user() -> None:
    from app.bot.handlers import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60.0)

    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is False
    assert await limiter.allow(2) is True


async def test_rate_limiter_expires_old_requests() -> None:
    from app.bot.handlers import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=0.05)

    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is False

    import asyncio

    await asyncio.sleep(0.06)
    assert await limiter.allow(1) is True


async def test_rate_limiter_reset_clears_user_state() -> None:
    from app.bot.handlers import SlidingWindowRateLimiter

    limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=60.0)
    assert await limiter.allow(1) is True
    assert await limiter.allow(1) is False

    await limiter.reset(1)
    assert await limiter.allow(1) is True


def test_rate_limiter_validates_configuration() -> None:
    from app.bot.handlers import SlidingWindowRateLimiter

    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(max_requests=0)
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(max_requests=1, window_seconds=0)
