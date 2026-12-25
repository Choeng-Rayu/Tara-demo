"""psycopg async connection pool helpers."""

from __future__ import annotations

import logging

from psycopg_pool import AsyncConnectionPool

from app.config import Settings

logger = logging.getLogger(__name__)

_MIN_POOL_SIZE = 1
_MAX_POOL_SIZE = 10
_DB_CHECK_TIMEOUT_SECONDS = 5.0
_OPEN_TIMEOUT_SECONDS = 30.0


def create_pool(database_url_or_settings: str | Settings) -> AsyncConnectionPool:
    """Create an unopened pool from a database URL or a Settings instance."""
    if isinstance(database_url_or_settings, Settings):
        dsn = database_url_or_settings.database_url
    elif isinstance(database_url_or_settings, str):
        dsn = database_url_or_settings
    else:
        raise TypeError(
            "create_pool() expects a database URL string or a Settings instance, "
            f"got {type(database_url_or_settings).__name__}"
        )

    dsn = dsn.strip()
    if not dsn:
        raise ValueError("database_url must not be empty")

    return AsyncConnectionPool(
        conninfo=dsn,
        open=False,
        min_size=_MIN_POOL_SIZE,
        max_size=_MAX_POOL_SIZE,
    )


def _pool_is_open(pool: AsyncConnectionPool) -> bool:
    opened = getattr(pool, "opened", None)
    if opened is not None:
        return bool(opened)
    closed = getattr(pool, "closed", None)
    if closed is not None:
        return not bool(closed)
    return False


async def open_pool(pool: AsyncConnectionPool) -> None:
    """Open the pool and wait until the first connections are established."""
    if _pool_is_open(pool):
        return
    await pool.open(wait=True, timeout=_OPEN_TIMEOUT_SECONDS)


async def close_pool(pool: AsyncConnectionPool) -> None:
    """Close the pool if it is still open."""
    if not _pool_is_open(pool):
        return
    await pool.close()


async def check_db_health(pool: AsyncConnectionPool) -> bool:
    """Return True when the pool can serve a trivial query."""
    try:
        async with pool.connection(timeout=_DB_CHECK_TIMEOUT_SECONDS) as conn:
            await conn.execute("SELECT 1")
    except Exception:
        logger.debug("database health check failed", exc_info=True)
        return False
    return True
