"""Tests for knowledge base document loaders."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from app.rag.loaders import (
    DocumentLoadError,
    LoadedDocument,
    compute_content_hash,
    extract_title,
    load_directory,
    load_document,
    normalize_text,
)


def test_load_markdown_extracts_h1_title_and_hash(tmp_path: Path) -> None:
    path = tmp_path / "03_packages.md"
    path.write_text(
        "# Tara Angkor Hotel — Packages\n\n## Romantic Package\n\n$447\n", encoding="utf-8"
    )

    document = load_document(path, base_dir=tmp_path)

    assert document is not None
    assert isinstance(document, LoadedDocument)
    assert document.source_path == "03_packages.md"
    assert document.title == "Tara Angkor Hotel — Packages"
    assert "$447" in document.text
    assert len(document.content_hash) == 64
    assert document.metadata["extension"] == ".md"


def test_load_markdown_without_h1_falls_back_to_stem(tmp_path: Path) -> None:
    path = tmp_path / "notes.md"
    path.write_text("## Just a section\n\nSome content.\n", encoding="utf-8")

    document = load_document(path, base_dir=tmp_path)

    assert document is not None
    assert document.title == "notes"


def test_load_txt_supports_utf8_khmer(tmp_path: Path) -> None:
    path = tmp_path / "khmer.txt"
    path.write_text("អាហារពេលព្រឹកចាប់ផ្តើមម៉ោង 6:00 ។", encoding="utf-8")

    document = load_document(path, base_dir=tmp_path)

    assert document is not None
    assert document.title == "khmer"
    assert "អាហារពេលព្រឹក" in document.text


def test_readme_is_skipped_by_default(tmp_path: Path) -> None:
    readme = tmp_path / "README.md"
    readme.write_text("# Internal notes\n\nDo not ingest.\n", encoding="utf-8")
    kept = tmp_path / "01_overview.md"
    kept.write_text("# Overview\n\nHotel details.\n", encoding="utf-8")

    assert load_document(readme, base_dir=tmp_path) is None
    documents = load_directory(tmp_path)
    assert [document.source_path for document in documents] == ["01_overview.md"]

    included = load_document(readme, base_dir=tmp_path, skip_readme=False)
    assert included is not None
    assert included.title == "Internal notes"


def test_unsupported_and_empty_files_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n")
    (tmp_path / "empty.md").write_text("   \n", encoding="utf-8")

    assert load_document(tmp_path / "image.png") is None
    assert load_document(tmp_path / "empty.md") is None
    assert load_document(tmp_path / "missing.md") is None


def test_hash_is_stable_across_line_endings_and_trailing_space() -> None:
    first = compute_content_hash("Hello world\r\nSecond line   \r\n")
    second = compute_content_hash("Hello world\nSecond line\n")
    assert first == second
    assert compute_content_hash("Hello world\nSecond line\n") != compute_content_hash("changed")


def test_normalize_text_strips_bom_and_normalizes_newlines() -> None:
    normalized = normalize_text("\ufeffLine one\r\nLine two  \r\n")
    assert normalized == "Line one\nLine two\n"


def test_extract_title_returns_fallback_without_heading() -> None:
    assert extract_title("no heading here", "fallback") == "fallback"
    assert extract_title("# Real Title\n\nbody", "fallback") == "Real Title"


def test_load_csv_flattens_rows_into_readable_lines(tmp_path: Path) -> None:
    path = tmp_path / "packages.csv"
    path.write_text(
        "package,room,price\nRomantic,Deluxe,447\nWinter Getaway,Superior,377\n",
        encoding="utf-8",
    )

    document = load_document(path, base_dir=tmp_path)

    assert document is not None
    assert document.title == "packages"
    assert "package: Romantic" in document.text
    assert "price: 447" in document.text
    assert document.metadata["row_count"] == 2


def test_load_json_keeps_unicode_and_reports_root_type(tmp_path: Path) -> None:
    path = tmp_path / "faq.json"
    path.write_text(
        json.dumps({"question": "តើអាហារព្រឹកម៉ោងប៉ុន្មាន?", "answer": "6:00"}, ensure_ascii=False),
        encoding="utf-8",
    )

    document = load_document(path, base_dir=tmp_path)

    assert document is not None
    assert "តើអាហារព្រឹកម៉ោងប៉ុន្មាន?" in document.text
    assert document.metadata["root_type"] == "dict"


def test_load_docx_extracts_paragraphs_and_tables(tmp_path: Path) -> None:
    docx = pytest_import_docx()
    path = tmp_path / "packages.docx"
    document = docx.Document()
    document.add_heading("Tara Angkor Hotel Packages", level=1)
    document.add_paragraph("The Romantic Package includes a candlelight dinner.")
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Deluxe"
    table.rows[0].cells[1].text = "$447"
    document.save(str(path))

    loaded = load_document(path, base_dir=tmp_path)

    assert loaded is not None
    assert "candlelight dinner" in loaded.text
    assert "Deluxe | $447" in loaded.text
    assert loaded.metadata["extension"] == ".docx"


def test_load_pdf_uses_pypdf_reader(tmp_path: Path, monkeypatch) -> None:
    class FakePage:
        def __init__(self, text: str) -> None:
            self._text = text

        def extract_text(self) -> str:
            return self._text

    class FakeReader:
        def __init__(self, _path: str) -> None:
            self.pages = [
                FakePage("Page one about Tara Spa."),
                FakePage("Page two about Tong Tara."),
            ]

    monkeypatch.setattr("pypdf.PdfReader", FakeReader)
    path = tmp_path / "factsheet.pdf"
    path.write_bytes(b"%PDF-1.4 fake")

    loaded = load_document(path, base_dir=tmp_path)

    assert loaded is not None
    assert "Page one about Tara Spa." in loaded.text
    assert "Page two about Tong Tara." in loaded.text
    assert loaded.metadata["page_count"] == 2


def test_load_directory_is_sorted_and_skips_hidden(tmp_path: Path) -> None:
    (tmp_path / "02_rooms.md").write_text("# Rooms\n\nDeluxe.\n", encoding="utf-8")
    (tmp_path / "01_overview.md").write_text("# Overview\n\nLocation.\n", encoding="utf-8")
    nested = tmp_path / "sub"
    nested.mkdir()
    (nested / "03_spa.md").write_text("# Spa\n\nHours.\n", encoding="utf-8")
    hidden = tmp_path / ".hidden"
    hidden.mkdir()
    (hidden / "secret.md").write_text("# Secret\n\nHidden.\n", encoding="utf-8")

    documents = load_directory(tmp_path)

    assert [document.source_path for document in documents] == [
        "01_overview.md",
        "02_rooms.md",
        "sub/03_spa.md",
    ]


def test_load_directory_handles_missing_directory(tmp_path: Path) -> None:
    assert load_directory(tmp_path / "does_not_exist") == []


def test_load_directory_returns_empty_for_empty_directory(tmp_path: Path) -> None:
    assert load_directory(tmp_path) == []


def test_unreadable_markdown_is_skipped(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "broken.md"
    path.write_text("# Broken\n\nContent.\n", encoding="utf-8")

    def boom(self, *args, **kwargs):
        raise OSError("disk error")

    monkeypatch.setattr(Path, "read_text", boom)
    assert load_document(path, base_dir=tmp_path) is None


def pytest_import_docx():
    import docx

    return docx


def test_zip_based_docx_failure_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "corrupt.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("not-a-doc", "nope")
    assert load_document(path, base_dir=tmp_path) is None


def test_strict_load_directory_rejects_unloadable_file_alongside_valid_files(
    tmp_path: Path,
) -> None:
    (tmp_path / "01_overview.md").write_text(
        "# Overview\n\nGuest information.\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("# Internal\n\nSkip me.\n", encoding="utf-8")
    with zipfile.ZipFile(tmp_path / "corrupt.docx", "w") as archive:
        archive.writestr("not-a-doc", "nope")

    documents = load_directory(tmp_path)

    assert [document.source_path for document in documents] == ["01_overview.md"]
    with pytest.raises(DocumentLoadError, match="corrupt.docx"):
        load_directory(tmp_path, strict=True)


def test_strict_load_document_rejects_empty_supported_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.md"
    path.write_text("   \n", encoding="utf-8")

    assert load_document(path, base_dir=tmp_path) is None
    with pytest.raises(DocumentLoadError, match="empty.md"):
        load_document(path, base_dir=tmp_path, strict=True)


def test_strict_load_document_rejects_unreadable_supported_file(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "broken.md"
    path.write_text("# Broken\n\nContent.\n", encoding="utf-8")

    def boom(self, *args, **kwargs):
        raise OSError("disk error")

    monkeypatch.setattr(Path, "read_text", boom)
    with pytest.raises(DocumentLoadError, match="broken.md"):
        load_document(path, base_dir=tmp_path, strict=True)


def test_strict_load_directory_keeps_missing_dir_and_skip_rules(tmp_path: Path) -> None:
    assert load_directory(tmp_path / "does_not_exist", strict=True) == []

    (tmp_path / "README.md").write_text("# Internal\n\nSkip me.\n", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n")
    (tmp_path / "valid.md").write_text("# Valid\n\nGuest details.\n", encoding="utf-8")

    documents = load_directory(tmp_path, strict=True)

    assert [document.source_path for document in documents] == ["valid.md"]
