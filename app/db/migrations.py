"""Schema migrations rendered from SQL files and applied under an advisory lock."""

from __future__ import annotations

import contextlib
import logging
import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

EMBEDDING_DIMENSION_PLACEHOLDER = "{{EMBEDDING_DIMENSION}}"
MIN_EMBEDDING_DIMENSION = 64
MAX_EMBEDDING_DIMENSION = 4096
MIGRATION_LOCK_KEY = 72839104
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

_DOLLAR_TAG_RE = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def validate_embedding_dimension(embedding_dimension: int) -> int:
    """Validate a pgvector dimension before it is interpolated into SQL."""
    if isinstance(embedding_dimension, bool) or not isinstance(embedding_dimension, int):
        raise TypeError("embedding_dimension must be an int")
    if not MIN_EMBEDDING_DIMENSION <= embedding_dimension <= MAX_EMBEDDING_DIMENSION:
        raise ValueError(
            f"embedding_dimension must be between {MIN_EMBEDDING_DIMENSION} and "
            f"{MAX_EMBEDDING_DIMENSION}, got {embedding_dimension}"
        )
    return embedding_dimension


def render_migration_sql(sql: str, embedding_dimension: int) -> str:
    """Substitute the validated embedding dimension into a migration template."""
    if not isinstance(sql, str):
        raise TypeError("sql must be a str")
    dimension = validate_embedding_dimension(embedding_dimension)
    return sql.replace(EMBEDDING_DIMENSION_PLACEHOLDER, str(dimension))


def _has_executable_sql(statement: str) -> bool:
    """Return True when a statement fragment contains more than comments."""
    without_line_comments = "\n".join(
        line.split("--", 1)[0] for line in statement.splitlines()
    )
    without_block_comments = _BLOCK_COMMENT_RE.sub("", without_line_comments)
    return bool(without_block_comments.strip().strip(";"))


def split_sql_statements(sql: str) -> list[str]:
    """Split a migration script into individual statements.

    Handles single/double quoted literals, dollar-quoted bodies, and both
    comment styles so that semicolons inside them do not end a statement.
    """
    statements: list[str] = []
    buffer: list[str] = []
    index = 0
    length = len(sql)
    in_single_quote = False
    in_double_quote = False
    dollar_tag: str | None = None
    in_line_comment = False
    in_block_comment = False

    while index < length:
        char = sql[index]

        if in_line_comment:
            buffer.append(char)
            if char == "\n":
                in_line_comment = False
            index += 1
            continue

        if in_block_comment:
            if char == "*" and sql.startswith("*/", index):
                buffer.append("*/")
                in_block_comment = False
                index += 2
                continue
            buffer.append(char)
            index += 1
            continue

        if dollar_tag is not None:
            if sql.startswith(dollar_tag, index):
                buffer.append(dollar_tag)
                index += len(dollar_tag)
                dollar_tag = None
                continue
            buffer.append(char)
            index += 1
            continue

        if in_single_quote:
            buffer.append(char)
            if char == "'":
                if sql.startswith("''", index):
                    buffer.append("'")
                    index += 2
                    continue
                in_single_quote = False
            index += 1
            continue

        if in_double_quote:
            buffer.append(char)
            if char == '"':
                if sql.startswith('""', index):
                    buffer.append('"')
                    index += 2
                    continue
                in_double_quote = False
            index += 1
            continue

        if char == "-" and sql.startswith("--", index):
            in_line_comment = True
            buffer.append("--")
            index += 2
            continue

        if char == "/" and sql.startswith("/*", index):
            in_block_comment = True
            buffer.append("/*")
            index += 2
            continue

        if char == "'":
            in_single_quote = True
            buffer.append(char)
            index += 1
            continue

        if char == '"':
            in_double_quote = True
            buffer.append(char)
            index += 1
            continue

        if char == "$":
            match = _DOLLAR_TAG_RE.match(sql, index)
            if match:
                dollar_tag = match.group(0)
                buffer.append(dollar_tag)
                index = match.end()
                continue

        if char == ";":
            buffer.append(char)
            statement = "".join(buffer).strip()
            buffer = []
            if _has_executable_sql(statement):
                statements.append(statement)
            index += 1
            continue

        buffer.append(char)
        index += 1

    tail = "".join(buffer).strip()
    if _has_executable_sql(tail):
        statements.append(tail)
    return statements


async def run_migrations(pool: AsyncConnectionPool, embedding_dimension: int) -> None:
    """Apply every pending `*.sql` migration exactly once."""
    validate_embedding_dimension(embedding_dimension)
    migration_paths = sorted(path for path in MIGRATIONS_DIR.glob("*.sql") if path.is_file())
    if not migration_paths:
        raise RuntimeError(f"no migration files found in {MIGRATIONS_DIR}")

    async with pool.connection() as conn:
        original_autocommit = conn.autocommit
        await conn.set_autocommit(True)
        try:
            await conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_LOCK_KEY,))
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
                )
                """
            )
            cur = await conn.execute("SELECT version FROM schema_migrations")
            applied = {row[0] for row in await cur.fetchall()}

            for path in migration_paths:
                version = path.name
                if version in applied:
                    continue
                rendered = render_migration_sql(
                    path.read_text(encoding="utf-8"), embedding_dimension
                )
                async with conn.transaction():
                    for statement in split_sql_statements(rendered):
                        await conn.execute(statement)
                    await conn.execute(
                        "INSERT INTO schema_migrations (version) VALUES (%s) "
                        "ON CONFLICT (version) DO NOTHING",
                        (version,),
                    )
                logger.info("applied migration %s", version)
        finally:
            with contextlib.suppress(Exception):
                await conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_LOCK_KEY,))
            with contextlib.suppress(Exception):
                await conn.set_autocommit(original_autocommit)
