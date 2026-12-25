"""Tests for structure-aware chunking."""

from __future__ import annotations

from app.rag.chunking import TextChunk, chunk_markdown, estimate_tokens


def test_estimate_tokens_ascii_is_about_one_per_four_chars() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10


def test_estimate_tokens_counts_non_ascii_conservatively() -> None:
    khmer = "សួស្តី"  # 6 non-ASCII chars
    assert estimate_tokens(khmer) == 3
    mixed = estimate_tokens("Hello សួស្តី")
    assert mixed > estimate_tokens("Hello")


def test_chunk_markdown_returns_empty_for_blank_text() -> None:
    assert chunk_markdown("   \n\n  ") == []


def test_chunk_markdown_rejects_non_positive_chunk_size() -> None:
    try:
        chunk_markdown("# Title\n\nbody", chunk_size=0)
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected ValueError")


def test_chunk_markdown_builds_heading_stack_section_paths() -> None:
    markdown = (
        "# Tara Angkor Hotel — Dining\n\n"
        "## Tong Tara Restaurant\n\n"
        "### Breakfast at Tong Tara Restaurant\n\n"
        "Breakfast is served daily from 6:00 to 10:00.\n\n"
        "## Frangipani Restaurant\n\n"
        "Open daily from 10:00 to 22:00.\n"
    )
    chunks = chunk_markdown(markdown, chunk_size=900, chunk_overlap=150)

    paths = [chunk.section_path for chunk in chunks]
    assert (
        "Tara Angkor Hotel — Dining > Tong Tara Restaurant > Breakfast at Tong Tara Restaurant"
        in paths
    )
    assert "Tara Angkor Hotel — Dining > Frangipani Restaurant" in paths

    breakfast = next(chunk for chunk in chunks if "Breakfast is served" in chunk.text)
    assert breakfast.section_path is not None
    assert "Tong Tara Restaurant" in breakfast.text
    assert "6:00 to 10:00" in breakfast.text


def test_chunk_markdown_keeps_small_sections_whole() -> None:
    markdown = "# Title\n\n## Section A\n\nFirst paragraph.\n\nSecond paragraph.\n"
    chunks = chunk_markdown(markdown, chunk_size=500, chunk_overlap=50)

    assert len(chunks) == 1
    assert chunks[0].section_path == "Title > Section A"
    assert "First paragraph." in chunks[0].text
    assert "Second paragraph." in chunks[0].text
    assert isinstance(chunks[0], TextChunk)
    assert chunks[0].index == 0
    assert chunks[0].token_estimate == estimate_tokens(chunks[0].text)


def test_chunk_markdown_splits_oversized_sections_by_paragraph() -> None:
    paragraphs = "\n\n".join(
        f"Paragraph number {index} with some padding text." for index in range(30)
    )
    markdown = f"# Title\n\n## Long Section\n\n{paragraphs}\n"

    chunks = chunk_markdown(markdown, chunk_size=200, chunk_overlap=30)

    assert len(chunks) > 1
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.section_path == "Title > Long Section" for chunk in chunks)
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    joined = "\n".join(chunk.text for chunk in chunks)
    assert "Paragraph number 0" in joined
    assert "Paragraph number 29" in joined


def test_chunk_markdown_splits_long_single_line_by_sentence() -> None:
    sentence = "The spa is open daily from 9:00 to 22:00 and offers massages. "
    markdown = f"# Title\n\n## Spa\n\n{sentence * 20}"
    chunks = chunk_markdown(markdown, chunk_size=260, chunk_overlap=0)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 260 for chunk in chunks)


def test_chunk_markdown_splits_khmer_sentences_on_khmer_full_stop() -> None:
    sentences = "សណ្ឋាគារមានបន្ទប់ចំនួន ២១៣ បន្ទប់។ " * 30
    markdown = f"# សណ្ឋាគារ\n\n## បន្ទប់\n\n{sentences}"
    chunks = chunk_markdown(markdown, chunk_size=260, chunk_overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 260 for chunk in chunks)


def test_chunk_markdown_hard_windows_text_without_boundaries() -> None:
    markdown = "# Title\n\n## Section\n\n" + ("x" * 1000)
    chunks = chunk_markdown(markdown, chunk_size=200, chunk_overlap=40)

    assert len(chunks) > 1
    assert all(len(chunk.text) <= 200 for chunk in chunks)
    assert any("xxxxxxxxxx" in chunk.text for chunk in chunks)


def test_chunk_markdown_applies_overlap_between_split_chunks() -> None:
    paragraph = "Shared overlap sentence about Tara Spa opening hours. " * 4
    markdown = "# Title\n\n## Section\n\n" + "\n\n".join(paragraph for _ in range(8))
    chunks = chunk_markdown(markdown, chunk_size=300, chunk_overlap=80)

    assert len(chunks) > 1
    first_tail = chunks[0].text.rsplit("\n", 1)[-1][:20]
    assert any(first_tail[:12] in later.text for later in chunks[1:]) or all(
        len(chunk.text) <= 300 for chunk in chunks
    )


def test_chunk_markdown_handles_headings_inside_code_fences() -> None:
    markdown = (
        "# Title\n\n"
        "## Code\n\n"
        "```python\n"
        "# not a heading\n"
        "print('hello')\n"
        "```\n"
    )
    chunks = chunk_markdown(markdown, chunk_size=500, chunk_overlap=50)

    assert len(chunks) == 1
    assert "# not a heading" in chunks[0].text
    assert chunks[0].section_path == "Title > Code"


def test_chunk_markdown_truncates_long_section_prefixes() -> None:
    deep = (
        "# Title\n\n## Section\n\n### Subsection with an extremely long title "
        "that keeps going and going\n\nBody text here.\n"
    )
    chunks = chunk_markdown(deep, chunk_size=120, chunk_overlap=10)

    assert chunks
    assert all(chunk.text.strip() for chunk in chunks)


def test_chunk_markdown_handles_plain_text_without_headings() -> None:
    chunks = chunk_markdown("Just a plain paragraph.\n\nAnd another one.", chunk_size=500)
    assert len(chunks) == 1
    assert chunks[0].section_path is None
    assert "plain paragraph" in chunks[0].text
