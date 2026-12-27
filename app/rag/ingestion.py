"""Knowledge base ingestion: load, chunk, embed and persist documents."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.db.repository import ChunkInput
from app.rag.chunking import chunk_markdown
from app.rag.embeddings import verify_embedding_compatibility
from app.rag.loaders import DocumentLoadError, LoadedDocument, load_directory

logger = logging.getLogger(__name__)

DEFAULT_CHUNK_SIZE = 900
DEFAULT_CHUNK_OVERLAP = 150


@dataclass
class IngestionReport:
    """Outcome of one ingestion run."""

    scanned: int = 0
    ingested: int = 0
    skipped: int = 0
    pruned: int = 0
    total_chunks: int = 0
    errors: list[str] = field(default_factory=list)


async def ingest_directory(
    repo: Any,
    embedder: Any,
    settings: Any,
    kb_dir: Path | None = None,
    prune: bool = False,
    rebuild: bool = False,
) -> IngestionReport:
    """Ingest every supported knowledge base document into ``repo``.

    Unchanged documents (same SHA-256 content hash) are skipped. ``rebuild``
    clears the index first and re-embeds everything, which is also what allows
    the embedding metadata check to pass after switching embedding settings.
    """
    report = IngestionReport()
    target_dir = _resolve_kb_dir(kb_dir, settings)
    if target_dir is None or not target_dir.is_dir():
        logger.warning(
            "Knowledge base directory %s was not found; skipping ingestion.", target_dir
        )
        return report

    try:
        documents = load_directory(target_dir, skip_readme=True, strict=True)
    except DocumentLoadError as exc:
        logger.error("Knowledge base load failed; aborting ingestion: %s", exc)
        report.errors.append(str(exc))
        return report

    report.scanned = len(documents)
    if not documents:
        logger.warning("No supported documents found in %s; skipping ingestion.", target_dir)
        return report

    await verify_embedding_compatibility(repo, embedder, allow_reset=rebuild)

    if rebuild:
        await repo.clear_all_documents()
        await repo.set_embedding_meta(
            provider=embedder.provider,
            model_name=embedder.model_name,
            dimension=embedder.dimension,
        )

    stored_hashes: dict[str, str] = {}
    if not rebuild:
        stored_hashes = await _stored_document_hashes(repo)

    chunk_size = int(getattr(settings, "chunk_size_chars", DEFAULT_CHUNK_SIZE))
    chunk_overlap = int(getattr(settings, "chunk_overlap_chars", DEFAULT_CHUNK_OVERLAP))

    for document in documents:
        if not rebuild and stored_hashes.get(document.source_path) == document.content_hash:
            report.skipped += 1
            continue

        try:
            chunk_count = await _ingest_document(
                repo, embedder, document, chunk_size=chunk_size, chunk_overlap=chunk_overlap
            )
        except Exception as exc:  # noqa: BLE001 - report per-document failures and continue
            logger.exception("Failed to ingest %s", document.source_path)
            report.errors.append(f"{document.source_path}: {exc}")
            continue

        report.ingested += 1
        report.total_chunks += chunk_count

    if prune and not report.errors:
        report.pruned = await _prune_stale_documents(
            repo, {document.source_path for document in documents}
        )

    if report.ingested or rebuild:
        await repo.set_embedding_meta(
            provider=embedder.provider,
            model_name=embedder.model_name,
            dimension=embedder.dimension,
        )

    return report


def _resolve_kb_dir(kb_dir: Path | None, settings: Any) -> Path | None:
    if kb_dir is not None:
        return Path(kb_dir)
    configured = getattr(settings, "kb_dir", None) or getattr(settings, "kb_directory", None)
    if not configured:
        return None
    return Path(configured)


async def _ingest_document(
    repo: Any,
    embedder: Any,
    document: LoadedDocument,
    *,
    chunk_size: int,
    chunk_overlap: int,
) -> int:
    chunks = chunk_markdown(
        document.text,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    if not chunks:
        logger.info("Document %s produced no chunks; skipping.", document.source_path)
        return 0

    vectors = await embedder.embed_passages([chunk.text for chunk in chunks])
    if len(vectors) != len(chunks):
        raise RuntimeError(
            f"Embedder returned {len(vectors)} vectors for {len(chunks)} chunks of "
            f"{document.source_path}."
        )

    payloads = [
        ChunkInput(
            chunk_index=chunk.index,
            section_path=chunk.section_path or "",
            content=chunk.text,
            token_estimate=chunk.token_estimate,
            metadata={},
            embedding=[float(value) for value in vector],
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]

    await repo.upsert_document_with_chunks(
        source_path=document.source_path,
        title=document.title,
        content_hash=document.content_hash,
        metadata=document.metadata,
        chunks=payloads,
    )
    logger.info("Ingested %s (%d chunks).", document.source_path, len(payloads))
    return len(payloads)


async def _stored_document_hashes(repo: Any) -> dict[str, str]:
    """Return ``{source_path: content_hash}`` for documents already stored."""
    list_paths = getattr(repo, "list_document_paths", None)
    get_hash = getattr(repo, "get_document_hash", None)
    if list_paths is not None and get_hash is not None:
        hashes: dict[str, str] = {}
        for source_path in await list_paths():
            content_hash = await get_hash(source_path)
            if source_path and content_hash:
                hashes[str(source_path)] = str(content_hash)
        return hashes

    list_documents = getattr(repo, "list_documents", None)
    if list_documents is not None:
        hashes = {}
        for document in await list_documents():
            source_path = getattr(document, "source_path", None)
            content_hash = getattr(document, "content_hash", None)
            if source_path and content_hash:
                hashes[str(source_path)] = str(content_hash)
        return hashes

    get_hashes = getattr(repo, "get_document_hashes", None)
    if get_hashes is not None:
        stored = await get_hashes()
        return {str(path): str(digest) for path, digest in dict(stored).items()}

    return {}


async def _prune_stale_documents(repo: Any, keep_paths: set[str]) -> int:
    """Delete stored documents whose source path is no longer in the KB."""
    prune_documents = getattr(repo, "prune_documents", None)
    if prune_documents is not None:
        return int(await prune_documents(keep_paths) or 0)

    delete_by_path = getattr(repo, "delete_document_by_path", None)
    if delete_by_path is not None:
        list_paths = getattr(repo, "list_document_paths", None)
        if list_paths is not None:
            stored_paths = [str(path) for path in await list_paths()]
        else:
            stored_paths = sorted(await _stored_document_hashes(repo))
        pruned = 0
        for path in sorted(stored_paths):
            if path in keep_paths:
                continue
            await delete_by_path(path)
            pruned += 1
        return pruned

    stored_hashes = await _stored_document_hashes(repo)
    stale = sorted(path for path in stored_hashes if path not in keep_paths)
    pruned = 0
    for path in stale:
        pruned += int(await repo.delete_document(path) or 0)
    return pruned
