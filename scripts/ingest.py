"""CLI: ingest the Tara Angkor Hotel knowledge base into PostgreSQL/pgvector."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.db.migrations import run_migrations
from app.db.pool import close_pool, create_pool, open_pool
from app.db.repository import Repository
from app.logging_setup import configure_logging
from app.rag.embeddings import create_embedder
from app.rag.ingestion import ingest_directory


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest knowledge base documents into the vector store."
    )
    parser.add_argument(
        "--dir",
        dest="kb_dir",
        type=Path,
        default=None,
        help="Knowledge base directory (defaults to KB_DIRECTORY from settings).",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Delete stored documents whose source file no longer exists.",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Clear the index and re-embed everything (required after changing embeddings).",
    )
    return parser.parse_args(argv)


async def _close_embedder(embedder: Any) -> None:
    aclose = getattr(embedder, "aclose", None)
    if aclose is not None:
        await aclose()


async def _run(args: argparse.Namespace, settings: Any) -> int:
    pool = create_pool(settings)
    await open_pool(pool)
    embedder: Any = None
    try:
        await run_migrations(pool, settings.embedding_dimension)
        repo = Repository(pool)
        embedder = create_embedder(settings)
        await embedder.warmup()

        report = await ingest_directory(
            repo,
            embedder,
            settings,
            kb_dir=args.kb_dir,
            prune=args.prune,
            rebuild=args.rebuild,
        )
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
        return 1 if report.errors else 0
    finally:
        if embedder is not None:
            await _close_embedder(embedder)
        await close_pool(pool)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    return asyncio.run(_run(args, settings))


if __name__ == "__main__":
    sys.exit(main())
