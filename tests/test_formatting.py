"""Tests for Telegram formatting utilities and the rate limiter."""

from __future__ import annotations

import pytest
from telegram.error import BadRequest

from app.bot.formatting import (
    MAX_TELEGRAM_MESSAGE_LENGTH,
    format_response_html,
    format_response_plain,
    split_and_format_html,
    split_telegram_message,
    telegram_text_length,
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


def test_format_renders_single_asterisk_italic_without_leaking() -> None:
    rendered = format_response_html("The price *is* 50 USD")
    assert rendered == "The price <i>is</i> 50 USD"
    assert "*" not in rendered


def test_format_renders_common_emphasis_and_code() -> None:
    rendered = format_response_html(
        "**Bold** __also__ *italic* _មាន_ ~~old~~ `x < y`"
    )
    assert rendered == (
        "<b>Bold</b> <b>also</b> <i>italic</i> <i>មាន</i> "
        "<s>old</s> <code>x &lt; y</code>"
    )


def test_format_strips_khmer_trailing_dangling_double_asterisk() -> None:
    rendered = format_response_html("សួស្តី សូមស្វាគមន៍ **")
    assert "**" not in rendered
    assert rendered.startswith("សួស្តី")
    assert format_response_html("**សួស្តី**") == "<b>សួស្តី</b>"


def test_format_strips_unmatched_opening_bold_marker() -> None:
    rendered = format_response_html("**Rooms are from $50")
    assert "**" not in rendered
    assert rendered == "Rooms are from $50"


def test_format_strips_dangling_single_asterisk_but_keeps_price_star() -> None:
    assert format_response_html("**bold*") == "bold"
    assert format_response_html("italic without open*") == "italic without open"
    assert format_response_html("Total 50*") == "Total 50*"
    assert format_response_html("a*b") == "a*b"


def test_format_marker_only_text_has_no_visible_content() -> None:
    assert format_response_html("****") == ""
    assert format_response_plain("**") == ""
    assert split_and_format_html("****") == ([""], [""])


def test_format_keeps_literal_prices_arithmetic_identifiers_and_urls() -> None:
    raw = (
        "Rate $50 * 2 nights = $100; 3*4=12; 2**3=8; 2 ** 3 = 8; total 50*; "
        "room_rate and max_guests; https://example.com/a_b?x=1*2"
    )
    rendered = format_response_html(raw)
    assert rendered == raw
    assert "room_rate" in rendered


def test_format_escapes_untrusted_html_before_rendering_emphasis() -> None:
    rendered = format_response_html(
        '**<script>alert("x")</script>** <img src=x onerror=alert(1)>'
    )
    assert "<script>" not in rendered
    assert "<img" not in rendered
    assert rendered == (
        '<b>&lt;script&gt;alert("x")&lt;/script&gt;</b> '
        "&lt;img src=x onerror=alert(1)&gt;"
    )


def test_format_appends_sources_footer_escaped_and_italic() -> None:
    rendered = format_response_html("Answer", sources=["Rooms <FAQ>", "Spa & Wellness"])
    assert rendered.endswith("<i>📎 Rooms &lt;FAQ&gt; · Spa &amp; Wellness</i>")
    assert "<b>" not in rendered


def test_format_ignores_empty_sources() -> None:
    assert format_response_html("Answer", sources=[]) == "Answer"
    assert format_response_html("Answer", sources=["", "   "]) == "Answer"


def test_format_response_plain_strips_markdown_without_escaping() -> None:
    plain = format_response_plain("**Rooms** & *Spa* <tag>", sources=["FAQ <x>"])
    assert plain == "Rooms & Spa <tag>\n\n📎 FAQ <x>"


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
    assert html_chunks[-1].endswith("<i>📎 FAQ</i>")
    assert all("<i>📎" not in chunk for chunk in html_chunks[:-1])
    assert "".join(plain_chunks) == text


def test_split_and_format_html_handles_empty_text() -> None:
    html_chunks, plain_chunks = split_and_format_html("")
    assert html_chunks == [""]
    assert plain_chunks == [""]


def test_split_and_format_html_keeps_cross_chunk_markup_valid() -> None:
    text = "Prefix " + "**" + "bold " * 20 + "end**"
    html_chunks, plain_chunks = split_and_format_html(text, max_length=20)

    assert len(html_chunks) == len(plain_chunks) > 1
    assert "".join(plain_chunks) == "Prefix " + "bold " * 20 + "end"
    assert all("**" not in chunk for chunk in html_chunks)
    assert any(chunk.startswith("<b>") for chunk in html_chunks[1:])
    assert html_chunks[0].startswith("Prefix <b>")
    for chunk in html_chunks:
        assert chunk.count("<b>") == chunk.count("</b>")


def test_split_and_format_html_plain_chunks_are_clean_fallback() -> None:
    text = "**Rooms** & *Spa* <tag> " * 5
    html_chunks, plain_chunks = split_and_format_html(text, max_length=30)

    assert len(html_chunks) == len(plain_chunks) > 1
    assert "".join(plain_chunks) == "Rooms & Spa <tag> " * 5
    for chunk in plain_chunks:
        assert "*" not in chunk
        assert "<b>" not in chunk
        assert "&amp;" not in chunk


def test_split_and_format_html_respects_telegram_limit_with_markup_and_emoji() -> None:
    text = ("**🏨 Room** " + "សួស្តី " * 5 + "*Spa* ") * 200
    html_chunks, plain_chunks = split_and_format_html(text)

    assert len(plain_chunks) > 1
    assert "".join(plain_chunks) == format_response_plain(text)
    assert all(
        telegram_text_length(chunk) <= MAX_TELEGRAM_MESSAGE_LENGTH
        for chunk in html_chunks
    )


class _RejectHtmlMessage:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def reply_text(self, text: str, **kwargs: object) -> None:
        self.calls.append((text, kwargs))
        if kwargs.get("parse_mode") is not None:
            raise BadRequest("Can't parse entities")


async def test_send_safe_reply_plain_fallback_is_clean() -> None:
    from app.bot.handlers import send_safe_reply

    message = _RejectHtmlMessage()
    await send_safe_reply(message, "**Rooms** & *Spa*", sources=["FAQ <x>"])

    assert len(message.calls) == 2
    fallback_text, fallback_kwargs = message.calls[1]
    assert fallback_kwargs["parse_mode"] is None
    assert fallback_text == "Rooms & Spa\n\n📎 FAQ <x>"


class _RecordingMessage:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def reply_text(self, text: str, **kwargs: object) -> None:
        self.calls.append((text, kwargs))


async def test_send_safe_reply_replaces_marker_only_text_with_fallback() -> None:
    from app.bot.handlers import send_safe_reply

    message = _RecordingMessage()
    await send_safe_reply(message, "****")

    assert len(message.calls) == 1
    sent_text, sent_kwargs = message.calls[0]
    assert sent_text.strip()
    assert sent_text != ""
    assert sent_kwargs["parse_mode"] is not None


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
