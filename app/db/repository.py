"""Postgres repository: documents, chunks, conversations, and hybrid search."""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from psycopg.types.json import Jsonb

if TYPE_CHECKING:
    from psycopg_pool import AsyncConnectionPool

logger = logging.getLogger(__name__)

_MESSAGE_ROLES = ("user", "assistant")
RRF_K = 60.0
TRGM_MIN_SIMILARITY = 0.12
_WORD_RE = re.compile(r"[\w]+")
_FTS_MAX_TOKENS = 12
_FTS_STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "but",
        "not",
        "you",
        "your",
        "our",
        "can",
        "has",
        "had",
        "was",
        "were",
        "will",
        "with",
        "this",
        "that",
        "from",
        "have",
        "what",
        "when",
        "where",
        "which",
        "who",
        "how",
        "why",
        "does",
        "did",
        "is",
        "in",
        "on",
        "at",
        "to",
        "of",
        "it",
        "my",
        "we",
        "me",
        "do",
        "be",
        "or",
        "an",
        "as",
        "by",
        "if",
        "so",
        "no",
        "up",
        "about",
        "please",
        "tell",
        "very",
        "just",
    }
)

_HYBRID_SEARCH_SQL = """
WITH q AS (
    SELECT
        %s::vector AS query_embedding,
        CASE
            WHEN %s = '' THEN NULL::tsquery
            ELSE to_tsquery('simple', %s)
        END AS query_ts,
        %s::text AS query_text,
        %s::double precision AS min_vector_score
),
vector_ranked AS (
    SELECT
        c.id AS id,
        1.0 - (c.embedding <=> q.query_embedding) AS vector_score,
        ROW_NUMBER() OVER (
            ORDER BY c.embedding <=> q.query_embedding ASC, c.id ASC
        ) AS rnk
    FROM chunks AS c
    CROSS JOIN q
    WHERE 1.0 - (c.embedding <=> q.query_embedding) >= q.min_vector_score
    ORDER BY c.embedding <=> q.query_embedding ASC, c.id ASC
    LIMIT %s
),
fts_ranked AS (
    SELECT
        c.id AS id,
        ts_rank_cd(c.tsv, q.query_ts) AS fts_score,
        ROW_NUMBER() OVER (
            ORDER BY ts_rank_cd(c.tsv, q.query_ts) DESC, c.id ASC
        ) AS rnk
    FROM chunks AS c
    CROSS JOIN q
    WHERE q.query_ts IS NOT NULL AND q.query_ts @@ c.tsv
    ORDER BY ts_rank_cd(c.tsv, q.query_ts) DESC, c.id ASC
    LIMIT %s
),
trgm_ranked AS (
    SELECT
        c.id AS id,
        similarity(c.content, q.query_text) AS trgm_score,
        ROW_NUMBER() OVER (
            ORDER BY similarity(c.content, q.query_text) DESC, c.id ASC
        ) AS rnk
    FROM chunks AS c
    CROSS JOIN q
    WHERE similarity(c.content, q.query_text) > 0.12
    ORDER BY similarity(c.content, q.query_text) DESC, c.id ASC
    LIMIT %s
),
fused AS (
    SELECT
        id,
        SUM(weight) AS score,
        MAX(vector_score) AS vector_score,
        MAX(fts_score) AS fts_score,
        MAX(trgm_score) AS trgm_score
    FROM (
        SELECT
            id,
            1.0 / (60.0 + rnk::double precision) AS weight,
            vector_score,
            0.0::double precision AS fts_score,
            0.0::double precision AS trgm_score
        FROM vector_ranked
        UNION ALL
        SELECT
            id,
            1.0 / (60.0 + rnk::double precision) AS weight,
            0.0::double precision AS vector_score,
            fts_score,
            0.0::double precision AS trgm_score
        FROM fts_ranked
        UNION ALL
        SELECT
            id,
            1.0 / (60.0 + rnk::double precision) AS weight,
            0.0::double precision AS vector_score,
            0.0::double precision AS fts_score,
            trgm_score
        FROM trgm_ranked
    ) AS per_channel
    GROUP BY id
)
SELECT
    c.id,
    c.document_id,
    d.source_path,
    d.title,
    c.section_path,
    c.content,
    f.score,
    f.vector_score,
    f.fts_score,
    f.trgm_score
FROM fused AS f
JOIN chunks AS c ON c.id = f.id
JOIN documents AS d ON d.id = c.document_id
ORDER BY f.score DESC, f.vector_score DESC, c.id ASC
LIMIT %s
"""


def build_fts_or_query(text: str) -> str:
    r"""Build a safe OR-based tsquery string from free-form guest text.

    ``plainto_tsquery`` ANDs every term, so a question like
    "What time is breakfast?" becomes ``what & time & is & breakfast`` and
    matches nothing. Dropping question/grammar fillers and joining the remaining
    ``\w+`` tokens with ``|`` keeps full-text search inclusive while remaining
    safe for ``to_tsquery('simple', %s)`` because tokens cannot contain tsquery
    operators.
    """
    if not text:
        return ""

    tokens: list[str] = []
    seen: set[str] = set()
    for token in _WORD_RE.findall(text.lower()):
        if len(token) < 2 or token in _FTS_STOP_WORDS or token in seen:
            continue
        seen.add(token)
        tokens.append(token)
        if len(tokens) >= _FTS_MAX_TOKENS:
            break
    return " | ".join(tokens)


def vector_literal(values: Sequence[float]) -> str:
    """Render an embedding as a pgvector text literal, rejecting bad numbers."""
    if isinstance(values, (str, bytes, bytearray)):
        raise TypeError("embedding must be a sequence of numbers")
    try:
        iterator = iter(values)
    except TypeError as exc:
        raise TypeError("embedding must be a sequence of numbers") from exc

    parts: list[str] = []
    for value in iterator:
        if isinstance(value, bool) or isinstance(value, (str, bytes, bytearray)):
            raise TypeError(
                f"embedding values must be real numbers, got {type(value).__name__}"
            )
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise TypeError(
                f"embedding values must be real numbers, got {type(value).__name__}"
            ) from exc
        if not math.isfinite(number):
            raise ValueError("embedding values must be finite")
        parts.append(repr(number))

    if not parts:
        raise ValueError("embedding must not be empty")
    return "[" + ",".join(parts) + "]"


@dataclass
class ChatMessage:
    role: str
    content: str
    id: int | None = None
    created_at: datetime | None = None


@dataclass
class EmbeddingMeta:
    provider: str
    model_name: str
    dimension: int


@dataclass
class RetrievedChunk:
    id: UUID
    document_id: UUID
    source_path: str
    title: str
    section_path: str
    content: str
    score: float
    vector_score: float = 0.0
    fts_score: float = 0.0
    trgm_score: float = 0.0


@dataclass
class ChunkInput:
    chunk_index: int
    section_path: str
    content: str
    token_estimate: int
    metadata: dict[str, Any]
    embedding: Sequence[float]


@dataclass(frozen=True)
class DemoBookingInput:
    reference_code: str
    telegram_user_id: int
    telegram_chat_id: int
    selection_type: str
    selection_name: str
    price_label: str
    check_in_date: date
    check_out_date: date
    nights: int
    guests_label: str
    guest_name: str
    contact: str
    special_request: str = "None"


def _coerce_uuid(value: Any) -> UUID:
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


class Repository:
    """Async data-access layer on top of a psycopg connection pool."""

    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    @property
    def pool(self) -> AsyncConnectionPool:
        return self._pool

    # ------------------------------------------------------------------ chats

    async def get_or_create_active_conversation(
        self, telegram_user_id: int, telegram_chat_id: int
    ) -> UUID:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """
                    INSERT INTO conversations (telegram_user_id, telegram_chat_id, is_active)
                    VALUES (%s, %s, TRUE)
                    ON CONFLICT (telegram_user_id, telegram_chat_id) WHERE is_active
                    DO NOTHING
                    RETURNING id
                    """,
                    (telegram_user_id, telegram_chat_id),
                )
                row = await cur.fetchone()
                if row is None:
                    cur = await conn.execute(
                        """
                        SELECT id
                        FROM conversations
                        WHERE telegram_user_id = %s
                          AND telegram_chat_id = %s
                          AND is_active
                        ORDER BY updated_at DESC, id DESC
                        LIMIT 1
                        """,
                        (telegram_user_id, telegram_chat_id),
                    )
                    row = await cur.fetchone()
        if row is None:
            raise RuntimeError("failed to load or create an active conversation")
        return _coerce_uuid(row[0])

    async def reset_conversation(
        self, telegram_user_id: int, telegram_chat_id: int
    ) -> UUID:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    UPDATE conversations
                    SET is_active = FALSE, updated_at = now()
                    WHERE telegram_user_id = %s
                      AND telegram_chat_id = %s
                      AND is_active
                    """,
                    (telegram_user_id, telegram_chat_id),
                )
                cur = await conn.execute(
                    """
                    INSERT INTO conversations (telegram_user_id, telegram_chat_id, is_active)
                    VALUES (%s, %s, TRUE)
                    RETURNING id
                    """,
                    (telegram_user_id, telegram_chat_id),
                )
                row = await cur.fetchone()
        if row is None:
            raise RuntimeError("failed to create a new conversation")
        return _coerce_uuid(row[0])

    async def get_recent_messages(
        self, conversation_id: UUID, limit: int
    ) -> list[ChatMessage]:
        if limit <= 0:
            return []
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                SELECT id, role, content, created_at
                FROM (
                    SELECT id, role, content, created_at
                    FROM messages
                    WHERE conversation_id = %s
                    ORDER BY id DESC
                    LIMIT %s
                ) AS recent
                ORDER BY id ASC
                """,
                (_coerce_uuid(conversation_id), int(limit)),
            )
            rows = await cur.fetchall()
        return [
            ChatMessage(
                id=int(row[0]),
                role=row[1],
                content=row[2],
                created_at=row[3],
            )
            for row in rows
        ]

    async def add_message(
        self,
        conversation_id: UUID,
        role: str,
        content: str,
        retrieved_chunk_ids: list[UUID] | None = None,
    ) -> int:
        if role not in _MESSAGE_ROLES:
            raise ValueError(f"role must be one of {_MESSAGE_ROLES}, got {role!r}")
        chunk_ids = [_coerce_uuid(chunk_id) for chunk_id in (retrieved_chunk_ids or [])]
        async with self._pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """
                    INSERT INTO messages (conversation_id, role, content, retrieved_chunk_ids)
                    VALUES (%s, %s, %s, COALESCE(%s::uuid[], ARRAY[]::uuid[]))
                    RETURNING id
                    """,
                    (_coerce_uuid(conversation_id), role, content, chunk_ids or None),
                )
                row = await cur.fetchone()
        if row is None:
            raise RuntimeError("failed to insert message")
        return int(row[0])

    # ------------------------------------------------------------- bookings

    async def save_demo_booking(self, booking: DemoBookingInput) -> UUID:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """
                    INSERT INTO demo_bookings (
                        reference_code, telegram_user_id, telegram_chat_id,
                        selection_type, selection_name, price_label,
                        check_in_date, check_out_date, nights, guests_label,
                        guest_name, contact, special_request
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        booking.reference_code,
                        int(booking.telegram_user_id),
                        int(booking.telegram_chat_id),
                        booking.selection_type,
                        booking.selection_name,
                        booking.price_label,
                        booking.check_in_date,
                        booking.check_out_date,
                        int(booking.nights),
                        booking.guests_label,
                        booking.guest_name,
                        booking.contact,
                        booking.special_request or "None",
                    ),
                )
                row = await cur.fetchone()
        if row is None:
            raise RuntimeError("failed to insert demo booking")
        return _coerce_uuid(row[0])

    async def list_recent_demo_bookings(
        self, telegram_user_id: int, limit: int = 5
    ) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                """
                SELECT
                    reference_code, selection_type, selection_name, price_label,
                    check_in_date, check_out_date, nights, guests_label,
                    guest_name, contact, special_request, status, created_at
                FROM demo_bookings
                WHERE telegram_user_id = %s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (int(telegram_user_id), int(limit)),
            )
            rows = await cur.fetchall()
        return [
            {
                "reference_code": row[0],
                "selection_type": row[1],
                "selection_name": row[2],
                "price_label": row[3],
                "check_in_date": row[4],
                "check_out_date": row[5],
                "nights": int(row[6]),
                "guests_label": row[7],
                "guest_name": row[8],
                "contact": row[9],
                "special_request": row[10],
                "status": row[11],
                "created_at": row[12],
            }
            for row in rows
        ]

    # --------------------------------------------------------------- ingest

    async def count_chunks(self) -> int:
        async with self._pool.connection() as conn:
            cur = await conn.execute("SELECT count(*) FROM chunks")
            row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def has_chunks(self) -> bool:
        async with self._pool.connection() as conn:
            cur = await conn.execute("SELECT EXISTS (SELECT 1 FROM chunks)")
            row = await cur.fetchone()
        return bool(row[0]) if row else False

    async def get_embedding_meta(self) -> EmbeddingMeta | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT provider, model_name, dimension FROM embedding_meta WHERE id = 1"
            )
            row = await cur.fetchone()
        if row is None:
            return None
        return EmbeddingMeta(provider=row[0], model_name=row[1], dimension=int(row[2]))

    async def set_embedding_meta(
        self, provider: str, model_name: str, dimension: int
    ) -> None:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    INSERT INTO embedding_meta (id, provider, model_name, dimension, updated_at)
                    VALUES (1, %s, %s, %s, now())
                    ON CONFLICT (id) DO UPDATE
                    SET provider = EXCLUDED.provider,
                        model_name = EXCLUDED.model_name,
                        dimension = EXCLUDED.dimension,
                        updated_at = now()
                    """,
                    (provider, model_name, int(dimension)),
                )

    async def get_document_hash(self, source_path: str) -> str | None:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT content_hash FROM documents WHERE source_path = %s",
                (source_path,),
            )
            row = await cur.fetchone()
        return row[0] if row else None

    async def list_document_paths(self) -> list[str]:
        async with self._pool.connection() as conn:
            cur = await conn.execute(
                "SELECT source_path FROM documents ORDER BY source_path"
            )
            rows = await cur.fetchall()
        return [row[0] for row in rows]

    async def upsert_document_with_chunks(
        self,
        source_path: str,
        title: str,
        content_hash: str,
        metadata: dict[str, Any],
        chunks: list[ChunkInput],
    ) -> UUID:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                cur = await conn.execute(
                    """
                    INSERT INTO documents (source_path, title, content_hash, metadata, updated_at)
                    VALUES (%s, %s, %s, %s, now())
                    ON CONFLICT (source_path) DO UPDATE
                    SET title = EXCLUDED.title,
                        content_hash = EXCLUDED.content_hash,
                        metadata = EXCLUDED.metadata,
                        updated_at = now()
                    RETURNING id
                    """,
                    (source_path, title, content_hash, Jsonb(metadata or {})),
                )
                row = await cur.fetchone()
                if row is None:
                    raise RuntimeError("failed to upsert document")
                document_id = _coerce_uuid(row[0])

                await conn.execute(
                    "DELETE FROM chunks WHERE document_id = %s", (document_id,)
                )
                if chunks:
                    async with conn.cursor() as cursor:
                        await cursor.executemany(
                            """
                            INSERT INTO chunks (
                                document_id, chunk_index, section_path, content,
                                token_estimate, metadata, embedding
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
                            """,
                            [
                                (
                                    document_id,
                                    int(chunk.chunk_index),
                                    chunk.section_path or "",
                                    chunk.content,
                                    int(chunk.token_estimate or 0),
                                    Jsonb(chunk.metadata or {}),
                                    vector_literal(chunk.embedding),
                                )
                                for chunk in chunks
                            ],
                        )
        logger.debug(
            "upserted document %s with %d chunks", source_path, len(chunks)
        )
        return document_id

    async def delete_document_by_path(self, source_path: str) -> None:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "DELETE FROM documents WHERE source_path = %s", (source_path,)
                )

    async def clear_all_documents(self) -> None:
        async with self._pool.connection() as conn:
            async with conn.transaction():
                await conn.execute("DELETE FROM documents")

    # --------------------------------------------------------------- search

    async def hybrid_search(
        self,
        query_text: str,
        query_embedding: list[float],
        top_k: int = 6,
        min_vector_score: float = 0.0,
    ) -> list[RetrievedChunk]:
        if top_k <= 0:
            raise ValueError("top_k must be a positive integer")
        min_score = float(min_vector_score)
        if not math.isfinite(min_score):
            raise ValueError("min_vector_score must be finite")

        vector = vector_literal(query_embedding)
        text = query_text or ""
        fts_query = build_fts_or_query(text)
        candidate_limit = max(top_k * 4, 20)

        async with self._pool.connection() as conn:
            cur = await conn.execute(
                _HYBRID_SEARCH_SQL,
                (
                    vector,
                    fts_query,
                    fts_query,
                    text,
                    min_score,
                    candidate_limit,
                    candidate_limit,
                    candidate_limit,
                    int(top_k),
                ),
            )
            rows = await cur.fetchall()

        return [
            RetrievedChunk(
                id=_coerce_uuid(row[0]),
                document_id=_coerce_uuid(row[1]),
                source_path=row[2],
                title=row[3],
                section_path=row[4] or "",
                content=row[5],
                score=float(row[6]),
                vector_score=float(row[7]),
                fts_score=float(row[8]),
                trgm_score=float(row[9]),
            )
            for row in rows
        ]
