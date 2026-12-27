"""Document loaders for the Tara Angkor Hotel knowledge base."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {".md", ".txt", ".pdf", ".docx", ".csv", ".json"}
)
DEFAULT_SKIPPED_FILENAMES: frozenset[str] = frozenset({"readme.md"})

_H1_PATTERN = re.compile(r"^#\s+(.+?)\s*#*\s*$", re.MULTILINE)


class DocumentLoadError(RuntimeError):
    """Raised when a supported knowledge base file cannot be loaded."""


@dataclass(frozen=True)
class LoadedDocument:
    """A single plain-text document extracted from the knowledge base."""

    source_path: str
    title: str
    text: str
    content_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)


def normalize_text(text: str) -> str:
    """Normalize encoding artifacts, line endings and trailing whitespace."""
    text = text.replace("\ufeff", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    normalized = "\n".join(lines).strip()
    return f"{normalized}\n" if normalized else ""


def compute_content_hash(text: str) -> str:
    """Return a stable SHA-256 hex digest of the normalized UTF-8 text."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def extract_title(text: str, fallback: str) -> str:
    """Extract the first Markdown ``# Heading`` or fall back to ``fallback``."""
    match = _H1_PATTERN.search(text)
    if match:
        title = match.group(1).strip()
        if title:
            return title
    return fallback


def load_document(
    path: str | Path,
    *,
    base_dir: str | Path | None = None,
    skip_readme: bool = True,
    strict: bool = False,
) -> LoadedDocument | None:
    """Load one knowledge base file.

    Returns ``None`` for unsupported, skipped (``README.md``), unreadable or
    empty documents. When ``strict`` is true, unreadable or empty supported
    documents raise ``DocumentLoadError`` instead.
    """
    file_path = Path(path)
    if not file_path.is_file():
        return None

    suffix = file_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        return None
    if skip_readme and file_path.name.lower() in DEFAULT_SKIPPED_FILENAMES:
        return None

    source_path = _relative_source_path(file_path, base_dir)
    try:
        text, extra_metadata = _extract_text(file_path, suffix)
    except Exception as exc:
        if strict:
            raise DocumentLoadError(
                f"Failed to load {source_path}: {exc}"
            ) from exc
        return None

    text = normalize_text(text)
    if not text:
        if strict:
            raise DocumentLoadError(f"Failed to load {source_path}: document is empty.")
        return None

    title = extract_title(text, file_path.stem) if suffix == ".md" else file_path.stem
    metadata: dict[str, Any] = {"extension": suffix, "size_bytes": file_path.stat().st_size}
    metadata.update(extra_metadata)

    return LoadedDocument(
        source_path=source_path,
        title=title,
        text=text,
        content_hash=compute_content_hash(text),
        metadata=metadata,
    )


def load_directory(
    kb_dir: str | Path,
    *,
    skip_readme: bool = True,
    strict: bool = False,
) -> list[LoadedDocument]:
    """Load every supported document under ``kb_dir`` in deterministic order.

    Missing directories, unsupported files and skipped ``README.md`` files are
    ignored. Unreadable or empty files are skipped unless ``strict`` is true,
    in which case they raise ``DocumentLoadError``.
    """
    base = Path(kb_dir)
    if not base.is_dir():
        return []

    documents: list[LoadedDocument] = []
    for path in sorted(base.rglob("*")):
        relative_parts = path.relative_to(base).parts
        if any(part.startswith(".") for part in relative_parts):
            continue
        if any(part == "__pycache__" for part in relative_parts):
            continue
        document = load_document(
            path, base_dir=base, skip_readme=skip_readme, strict=strict
        )
        if document is not None:
            documents.append(document)

    documents.sort(key=lambda document: document.source_path)
    return documents


def _relative_source_path(file_path: Path, base_dir: str | Path | None) -> str:
    if base_dir is not None:
        try:
            return file_path.resolve().relative_to(Path(base_dir).resolve()).as_posix()
        except ValueError:
            pass
    return file_path.as_posix()


def _extract_text(file_path: Path, suffix: str) -> tuple[str, dict[str, Any]]:
    if suffix in {".md", ".txt"}:
        return file_path.read_text(encoding="utf-8", errors="replace"), {}
    if suffix == ".pdf":
        return _extract_pdf(file_path)
    if suffix == ".docx":
        return _extract_docx(file_path)
    if suffix == ".csv":
        return _extract_csv(file_path)
    if suffix == ".json":
        return _extract_json(file_path)
    return "", {}


def _extract_pdf(file_path: Path) -> tuple[str, dict[str, Any]]:
    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    text = "\n\n".join(page_text for page_text in pages if page_text)
    return text, {"page_count": len(reader.pages)}


def _extract_docx(file_path: Path) -> tuple[str, dict[str, Any]]:
    from docx import Document

    document = Document(str(file_path))
    blocks: list[str] = []
    for paragraph in document.paragraphs:
        stripped = paragraph.text.strip()
        if stripped:
            blocks.append(stripped)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells]
            if any(cells):
                blocks.append(" | ".join(cells))
    return "\n\n".join(blocks), {"paragraph_count": len(document.paragraphs)}


def _extract_csv(file_path: Path) -> tuple[str, dict[str, Any]]:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    rows = [row for row in csv.reader(io.StringIO(raw)) if any(cell.strip() for cell in row)]
    if not rows:
        return "", {"row_count": 0}

    header = [cell.strip() for cell in rows[0]]
    data_rows = rows[1:] if len(rows) > 1 else []
    blocks: list[str] = []
    for row in data_rows:
        cells = [cell.strip() for cell in row]
        if len(cells) == len(header) and all(header):
            lines = [
                f"- {name}: {value}"
                for name, value in zip(header, cells, strict=True)
                if value
            ]
            blocks.append("\n".join(lines) if lines else ", ".join(cells))
        else:
            blocks.append(", ".join(cell for cell in cells if cell))

    if not data_rows:
        blocks.append(", ".join(cell for cell in header if cell))

    return "\n\n".join(block for block in blocks if block), {
        "row_count": len(data_rows),
        "column_count": len(header),
    }


def _extract_json(file_path: Path) -> tuple[str, dict[str, Any]]:
    raw = file_path.read_text(encoding="utf-8", errors="replace")
    data = json.loads(raw)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    root_type = type(data).__name__
    return text, {"root_type": root_type}
