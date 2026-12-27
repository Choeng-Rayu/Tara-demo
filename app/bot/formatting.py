"""Telegram message formatting helpers for the Tara Angkor Hotel bot."""

from __future__ import annotations

import html
import re
from bisect import bisect_right
from collections import deque
from dataclasses import dataclass

MAX_TELEGRAM_MESSAGE_LENGTH = 4096

_Segment = tuple[str, tuple[str, ...]]

_TOKEN_RE = re.compile(
    r"(?P<code>`[^`]+`)"
    r"|(?P<url>(?:https?://|www\.)[^\s<>\"'*~]+)"
    r"|(?P<marker>[*_~]+)"
)
_MARKER_STYLE = {
    "**": "b",
    "__": "b",
    "*": "i",
    "_": "i",
    "~~": "s",
}
_TAG = {"b": "b", "i": "i", "s": "s", "code": "code"}


@dataclass
class _Token:
    kind: str
    text: str = ""
    marker: str = ""
    paired: bool = False


def telegram_text_length(text: str) -> int:
    """Return the length Telegram uses for message limits (UTF-16 code units)."""
    return len(text.encode("utf-16-le")) // 2


def format_response_html(text: str, sources: list[str] | None = None) -> str:
    """Return Telegram-safe HTML for a plain-text assistant reply.

    Source text is escaped first so untrusted content can never inject markup.
    Common Markdown emphasis (``**bold**``, ``*italic*``, ``__bold__``,
    ``_italic_``, ``~~strike~~`` and `` `code` ``) is converted to Telegram HTML.
    Unmatched delimiters are tolerated rather than leaked, while literal
    asterisks/underscores in prices, arithmetic, identifiers and URLs are kept.
    """
    rendered = _render_html_segments(_parse_segments(text or ""))
    return _with_footer(rendered, _sources_footer_html(sources))


def format_response_plain(text: str, sources: list[str] | None = None) -> str:
    """Return clean plain text (no Markdown markers or HTML escaping)."""
    plain = _plain_text(_parse_segments(text or ""))
    return _with_footer(plain, _sources_footer_plain(sources))


def _with_footer(text: str, footer: str) -> str:
    if not footer:
        return text
    return f"{text}\n\n{footer}" if text else footer


def split_telegram_message(text: str, max_length: int = MAX_TELEGRAM_MESSAGE_LENGTH) -> list[str]:
    """Split text into chunks of at most ``max_length`` characters.

    Tries paragraph boundaries first, then line boundaries, then spaces, and
    finally falls back to a hard cut for a single oversized token. Every
    character of the original text is preserved.
    """
    return [text[start:end] for start, end in _split_ranges(text, max_length)]


def _split_ranges(text: str, max_length: int) -> list[tuple[int, int]]:
    if max_length < 1:
        raise ValueError("max_length must be positive")
    if not text:
        return []
    length = len(text)
    if length <= max_length:
        return [(0, length)]

    ranges: list[tuple[int, int]] = []
    start = 0
    while length - start > max_length:
        window = text[start : start + max_length]
        cut = _find_split_point(window)
        ranges.append((start, start + cut))
        start += cut
    if start < length:
        ranges.append((start, length))
    return ranges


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

    Markdown is parsed once for the whole reply, then the clean plain text is
    split so that HTML tags and the sources footer are never cut in half.
    Formatted spans crossing a chunk boundary are closed and reopened in the
    next chunk, keeping every chunk valid Telegram HTML. The plain chunks are
    clean fallback text aligned one-to-one with the HTML chunks.
    """
    if max_length < 1:
        raise ValueError("max_length must be positive")

    segments = _parse_segments(text or "")
    plain_text = _plain_text(segments)
    if not plain_text:
        return [format_response_html(text or "", sources=sources)], [""]

    footer_html = _sources_footer_html(sources)
    footer_overhead = telegram_text_length(footer_html) + 2 if footer_html else 0
    segment_ranges = _segment_ranges(segments)
    segment_ends = [end for _, end, _, _ in segment_ranges]

    pending = deque(_split_ranges(plain_text, max_length))
    ranges: list[tuple[int, int, str]] = []
    total_length = len(plain_text)
    while pending:
        start, end = pending.popleft()
        rendered = _render_html_range(segment_ranges, segment_ends, start, end)
        limit = MAX_TELEGRAM_MESSAGE_LENGTH
        if end == total_length and footer_overhead:
            limit -= footer_overhead
        if telegram_text_length(rendered) <= max(limit, 64) or end - start <= 1:
            ranges.append((start, end, rendered))
            continue

        plain_length = end - start
        scaled = int(plain_length * max(limit, 64) / max(telegram_text_length(rendered), 1))
        budget = max(1, min(plain_length - 1, scaled))
        for sub_start, sub_end in reversed(
            _split_ranges(plain_text[start:end], budget)
        ):
            pending.appendleft((start + sub_start, start + sub_end))

    plain_chunks = [plain_text[start:end] for start, end, _ in ranges]
    html_chunks = [rendered for _, _, rendered in ranges]
    if footer_html:
        html_chunks[-1] = _with_footer(html_chunks[-1], footer_html)
    return html_chunks, plain_chunks


def _parse_segments(text: str) -> list[_Segment]:
    """Parse Markdown emphasis into styled text segments in a single pass."""
    tokens: list[_Token] = []
    stack: list[int] = []

    last = 0
    for match in _TOKEN_RE.finditer(text):
        if match.start() > last:
            tokens.append(_Token("text", text=text[last : match.start()]))
        last = match.end()

        kind = match.lastgroup
        run = match.group(0)
        if kind == "code":
            tokens.append(_Token("code", text=run[1:-1]))
            continue
        if kind == "url":
            tokens.append(_Token("text", text=run))
            continue

        marker = _marker_for_run(run)
        if marker is None:
            tokens.append(_Token("text", text=run))
            continue

        start, end = match.span()
        before = text[start - 1] if start > 0 else ""
        after = text[end] if end < len(text) else ""
        intraword = _is_ascii_word(before) and _is_ascii_word(after)

        if marker.startswith("_") and intraword:
            tokens.append(_Token("text", text=run))
            continue

        can_close = bool(before) and not before.isspace()
        if can_close and stack and tokens[stack[-1]].marker == marker:
            opener = tokens[stack.pop()]
            opener.paired = True
            tokens.append(_Token("close", marker=marker, paired=True))
            continue

        if marker in ("*", "**") and (
            intraword or before.isdigit() or _is_numeric_operator(text, start, end)
        ):
            tokens.append(_Token("text", text=run))
            continue

        can_open = bool(after) and not after.isspace()
        if len(marker) == 1:
            can_open = can_open and not _is_ascii_word(before)
        if can_open and not intraword:
            idx = len(tokens)
            tokens.append(_Token("open", marker=marker))
            stack.append(idx)
            continue

        if marker == "_":
            tokens.append(_Token("text", text=run))

    if last < len(text):
        tokens.append(_Token("text", text=text[last:]))

    return _tokens_to_segments(tokens)


def _tokens_to_segments(tokens: list[_Token]) -> list[_Segment]:
    segments: list[_Segment] = []
    active: list[str] = []
    for token in tokens:
        if token.kind == "text":
            _append_segment(segments, token.text, tuple(_MARKER_STYLE[m] for m in active))
        elif token.kind == "code":
            styles = tuple(_MARKER_STYLE[m] for m in active) + ("code",)
            _append_segment(segments, token.text, styles)
        elif token.kind == "open":
            if token.paired:
                active.append(token.marker)
        elif token.kind == "close" and token.paired:
            if active and active[-1] == token.marker:
                active.pop()
    return segments


def _append_segment(segments: list[_Segment], text: str, styles: tuple[str, ...]) -> None:
    if not text:
        return
    if segments and segments[-1][1] == styles:
        segments[-1] = (segments[-1][0] + text, styles)
    else:
        segments.append((text, styles))


def _marker_for_run(run: str) -> str | None:
    char = run[0]
    if char == "~":
        return "~~" if len(run) >= 2 else None
    if char in "*_":
        return char * 2 if len(run) >= 2 else char
    return None


def _is_ascii_word(character: str) -> bool:
    return bool(character) and character.isascii() and (
        character.isalnum() or character == "_"
    )


def _is_numeric_operator(text: str, start: int, end: int) -> bool:
    """Keep spaced arithmetic like ``50 * 2`` or ``2 ** 3`` literal."""
    left = start - 1
    while left >= 0 and text[left].isspace():
        left -= 1
    right = end
    while right < len(text) and text[right].isspace():
        right += 1
    return (
        left >= 0
        and right < len(text)
        and text[left].isdigit()
        and text[right].isdigit()
    )


def _plain_text(segments: list[_Segment]) -> str:
    return "".join(text for text, _ in segments)


def _render_segment(text: str, styles: tuple[str, ...]) -> str:
    if not text:
        return ""
    escaped = html.escape(text, quote=False)
    open_tags = "".join(f"<{_TAG[style]}>" for style in styles)
    close_tags = "".join(f"</{_TAG[style]}>" for style in reversed(styles))
    return f"{open_tags}{escaped}{close_tags}"


def _render_html_segments(segments: list[_Segment]) -> str:
    return "".join(_render_segment(text, styles) for text, styles in segments)


def _segment_ranges(
    segments: list[_Segment],
) -> list[tuple[int, int, str, tuple[str, ...]]]:
    ranges: list[tuple[int, int, str, tuple[str, ...]]] = []
    position = 0
    for text, styles in segments:
        end = position + len(text)
        ranges.append((position, end, text, styles))
        position = end
    return ranges


def _render_html_range(
    segment_ranges: list[tuple[int, int, str, tuple[str, ...]]],
    segment_ends: list[int],
    start: int,
    end: int,
) -> str:
    index = bisect_right(segment_ends, start)
    parts: list[str] = []
    while index < len(segment_ranges):
        seg_start, seg_end, text, styles = segment_ranges[index]
        if seg_start >= end:
            break
        slice_start = max(start, seg_start) - seg_start
        slice_end = min(end, seg_end) - seg_start
        if slice_end > slice_start:
            parts.append(_render_segment(text[slice_start:slice_end], styles))
        index += 1
    return "".join(parts)


def _clean_sources(sources: list[str] | None) -> list[str]:
    if not sources:
        return []
    return [source.strip() for source in sources if source and source.strip()]


def _sources_footer_html(sources: list[str] | None) -> str:
    cleaned = _clean_sources(sources)
    if not cleaned:
        return ""
    raw = " · ".join(cleaned)
    max_content = MAX_TELEGRAM_MESSAGE_LENGTH - 100
    escaped = html.escape(raw, quote=False)
    if len(escaped) > max_content:
        low, high = 0, len(raw)
        while low < high:
            middle = (low + high + 1) // 2
            if len(html.escape(raw[:middle], quote=False)) <= max_content - 1:
                low = middle
            else:
                high = middle - 1
        escaped = html.escape(raw[:low].rstrip(), quote=False) + "…"
    return f"<i>📎 {escaped}</i>"


def _sources_footer_plain(sources: list[str] | None) -> str:
    cleaned = _clean_sources(sources)
    if not cleaned:
        return ""
    return f"📎 {' · '.join(cleaned)}"
