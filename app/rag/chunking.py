"""Structure-aware chunking for the Tara Angkor Hotel knowledge base."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=។)\s*|(?<=[.!?])(?!\d)\s+")
_PARAGRAPH_SPLIT_RE = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class TextChunk:
    """One retrievable slice of a document."""

    index: int
    text: str
    section_path: str | None = None
    token_estimate: int = 0


def estimate_tokens(text: str) -> int:
    """Conservatively estimate token count for mixed ASCII / Khmer text.

    Non-ASCII scripts such as Khmer tokenize much less efficiently than English,
    so they are counted at roughly one token per two characters while ASCII is
    counted at roughly one token per four characters.
    """
    if not text:
        return 0
    non_ascii = sum(1 for char in text if ord(char) > 127)
    ascii_count = len(text) - non_ascii
    return math.ceil(non_ascii / 2 + ascii_count / 4)


def chunk_markdown(
    text: str,
    *,
    chunk_size: int = 900,
    chunk_overlap: int = 150,
) -> list[TextChunk]:
    """Split Markdown (or plain text) into heading-aware chunks.

    ``chunk_size`` is measured in characters. Markdown headings build a section
    path that is stored on every chunk and included at the top of the chunk text
    so tables and list items keep their surrounding context. Oversized sections
    are split paragraph -> line -> sentence -> character window with overlap.
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    overlap = max(0, min(chunk_overlap, chunk_size - 1))

    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []

    raw_chunks: list[tuple[str | None, str]] = []
    for section_path, body in _parse_sections(normalized):
        prefix = _section_prefix(section_path, chunk_size)
        if len(prefix) + len(body) <= chunk_size:
            raw_chunks.append((section_path, f"{prefix}{body}".strip()))
            continue

        budget = max(80, chunk_size - len(prefix))
        pieces = _split_to_fit(body, budget, overlap)
        for piece in pieces:
            raw_chunks.append((section_path, f"{prefix}{piece}".strip()))

    chunks: list[TextChunk] = []
    for _index, (section_path, chunk_text) in enumerate(raw_chunks):
        if not chunk_text:
            continue
        chunks.append(
            TextChunk(
                index=len(chunks),
                text=chunk_text,
                section_path=section_path,
                token_estimate=estimate_tokens(chunk_text),
            )
        )
    return chunks


def _parse_sections(markdown: str) -> list[tuple[str | None, str]]:
    """Split Markdown into ``(section_path, body)`` pairs using a heading stack."""
    sections: list[tuple[str | None, str]] = []
    heading_stack: list[tuple[int, str]] = []
    body_lines: list[str] = []
    in_code_fence = False

    def flush() -> None:
        nonlocal body_lines
        body = "\n".join(body_lines).strip()
        body_lines = []
        if body:
            path = " > ".join(title for _, title in heading_stack) if heading_stack else None
            sections.append((path, body))

    for raw_line in markdown.splitlines():
        line = raw_line.rstrip()
        if _FENCE_RE.match(line):
            in_code_fence = not in_code_fence
            body_lines.append(line)
            continue

        heading = None if in_code_fence else _HEADING_RE.match(line)
        if heading is None:
            body_lines.append(line)
            continue

        flush()
        level = len(heading.group(1))
        title = heading.group(2).strip()
        while heading_stack and heading_stack[-1][0] >= level:
            heading_stack.pop()
        heading_stack.append((level, title))

    flush()
    return sections


def _section_prefix(section_path: str | None, chunk_size: int) -> str:
    """Build the heading context prepended to every chunk of a section."""
    if not section_path:
        return ""
    prefix = f"{section_path}\n\n"
    if len(prefix) <= chunk_size // 3:
        return prefix

    limit = max(40, chunk_size // 3)
    short = section_path[-limit:]
    if " > " in short:
        short = short.split(" > ", 1)[1]
    return f"{short.lstrip(' >')}\n\n"


def _split_to_fit(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text into pieces of at most ``max_chars`` characters."""
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    units = _split_units(text, max_chars, overlap)
    return _pack_units(units, max_chars, overlap)


def _split_units(text: str, max_chars: int, overlap: int) -> list[str]:
    """Break text into atomic units no longer than ``max_chars``.

    Tries progressively finer boundaries: paragraphs, lines, sentences (English
    and Khmer), and finally hard character windows with overlap.
    """
    units: list[str] = []
    for paragraph in _PARAGRAPH_SPLIT_RE.split(text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= max_chars:
            units.append(paragraph)
            continue

        for line in paragraph.split("\n"):
            line = line.strip()
            if not line:
                continue
            if len(line) <= max_chars:
                units.append(line)
                continue

            for sentence in _split_sentences(line):
                if len(sentence) <= max_chars:
                    units.append(sentence)
                else:
                    units.extend(_hard_windows(sentence, max_chars, overlap))
    return units


def _split_sentences(text: str) -> list[str]:
    return [
        part.strip()
        for part in _SENTENCE_SPLIT_RE.split(text)
        if part and part.strip()
    ]


def _hard_windows(text: str, max_chars: int, overlap: int) -> list[str]:
    """Fallback splitter for text with no usable boundaries."""
    windows: list[str] = []
    length = len(text)
    start = 0
    while start < length:
        end = min(start + max_chars, length)
        if end < length:
            boundary = text.rfind(" ", start + max(1, max_chars // 2), end)
            if boundary > start:
                end = boundary

        piece = text[start:end].strip()
        if piece:
            windows.append(piece)

        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return windows


def _pack_units(units: list[str], max_chars: int, overlap: int) -> list[str]:
    """Greedily merge units into chunks, carrying overlap between chunks."""
    chunks: list[str] = []
    current = ""
    joiner = "\n"

    for unit in units:
        candidate = f"{current}{joiner}{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
            continue

        if not current:
            chunks.append(unit)
            continue

        chunks.append(current)
        budget = min(overlap, max_chars - len(unit) - len(joiner))
        tail = _overlap_tail(current, budget)
        current = f"{tail}{joiner}{unit}" if tail else unit

    if current:
        chunks.append(current)
    return chunks


def _overlap_tail(text: str, limit: int) -> str:
    if limit <= 0 or not text:
        return ""
    tail = text[-limit:]
    if len(tail) < len(text):
        boundary = tail.find(" ")
        if 0 <= boundary < len(tail) - 1:
            tail = tail[boundary + 1 :]
    return tail.strip()
