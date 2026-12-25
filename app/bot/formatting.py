"""Telegram message formatting helpers for the Tara Angkor Hotel bot."""

from __future__ import annotations

import html
import re

MAX_TELEGRAM_MESSAGE_LENGTH = 4096

_BOLD_PATTERN = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)


def format_response_html(text: str, sources: list[str] | None = None) -> str:
    """Return Telegram-safe HTML for a plain-text assistant reply.

    The text is escaped first so untrusted content can never inject markup.
    Simple ``**bold**`` markers are then converted to ``<b>...</b>``.
    """
    escaped = html.escape(text, quote=False)
    rendered = _BOLD_PATTERN.sub(r"<b>\1</b>", escaped)

    if sources:
        cleaned = [html.escape(source, quote=False).strip() for source in sources if source]
        cleaned = [source for source in cleaned if source]
        if cleaned:
            footer = ", ".join(cleaned)
            rendered = f"{rendered}\n\n<i>Sources: {footer}</i>"

    return rendered


def split_telegram_message(text: str, max_length: int = MAX_TELEGRAM_MESSAGE_LENGTH) -> list[str]:
    """Split text into chunks of at most ``max_length`` characters.

    Tries paragraph boundaries first, then line boundaries, then spaces, and
    finally falls back to a hard cut for a single oversized token. Every
    character of the original text is preserved.
    """
    if max_length < 1:
        raise ValueError("max_length must be positive")
    if not text:
        return []
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text

    while len(remaining) > max_length:
        window = remaining[:max_length]
        cut = _find_split_point(window)
        chunks.append(remaining[:cut])
        remaining = remaining[cut:]

    if remaining:
        chunks.append(remaining)

    return chunks


def _find_split_point(window: str) -> int:
    """Pick a boundary inside ``window`` at which to split.

    The returned index is exclusive and always in ``1..len(window)``.
    """
    for separator in ("\n\n", "\n", " "):
        index = window.rfind(separator)
        if index > 0:
            return index + len(separator)
    return len(window)


def split_and_format_html(
    text: str,
    sources: list[str] | None = None,
    max_length: int = 3800,
) -> tuple[list[str], list[str]]:
    """Return ``(html_chunks, plain_chunks)`` for a reply.

    Plain text is split first so that HTML tags or the sources footer are never
    cut in half. The HTML chunks are rendered from the same split text; both
    lists align one-to-one for plain-text fallback.
    """
    plain_chunks = split_telegram_message(text, max_length=max_length)
    if not plain_chunks:
        plain_chunks = [""]

    html_chunks: list[str] = []
    total = len(plain_chunks)
    for index, chunk in enumerate(plain_chunks):
        chunk_sources = sources if index == total - 1 else None
        html_chunks.append(format_response_html(chunk, sources=chunk_sources))

    return html_chunks, plain_chunks
