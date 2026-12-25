"""Unit tests for SQL helpers plus an optional Postgres integration test."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Allow `pytest` to be invoked from any working directory.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.db.migrations import (  # noqa: E402
    render_migration_sql,
    split_sql_statements,
)
from app.db.repository import (  # noqa: E402
    ChunkInput,
    Repository,
    build_fts_or_query,
    vector_literal,
)

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
INITIAL_MIGRATION = ROOT / "app" / "db" / "migrations" / "001_init.sql"


def test_vector_literal_formats_floats() -> None:
    assert vector_literal([0.5, -1, 2.25]) == "[0.5,-1.0,2.25]"
    assert vector_literal((1,)) == "[1.0]"


def test_build_fts_or_query_drops_question_fillers_and_ors_terms() -> None:
    assert build_fts_or_query("What time is breakfast?") == "time | breakfast"
    assert build_fts_or_query("") == ""
    assert build_fts_or_query("what is the and for?") == ""


def test_build_fts_or_query_dedupes_and_caps_tokens() -> None:
    assert build_fts_or_query("breakfast breakfast BREAKFAST time") == "breakfast | time"
    many = " ".join(f"word{index}" for index in range(20))
    assert build_fts_or_query(many).split(" | ")[:12] == [
        f"word{index}" for index in range(12)
    ]
    assert len(build_fts_or_query(many).split(" | ")) == 12


def test_build_fts_or_query_emits_only_safe_tsquery_tokens() -> None:
    query = build_fts_or_query("breakfast & (pool | spa) ! : * ' \" ; -- DROP TABLE")
    for token in query.split(" | "):
        if token:
            assert token.isalnum() or token.replace("_", "").isalnum()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_vector_literal_rejects_non_finite(bad: float) -> None:
    with pytest.raises(ValueError):
        vector_literal([0.1, bad])


def test_vector_literal_rejects_empty() -> None:
    with pytest.raises(ValueError):
        vector_literal([])


@pytest.mark.parametrize("bad", ["0.1,0.2", b"\x00", 123, None])
def test_vector_literal_rejects_non_sequences(bad: object) -> None:
    with pytest.raises(TypeError):
        vector_literal(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "bad",
    [
        [1.0, True],
        [0.1, "0.2"],
        [0.1, [0.2]],
        [None],
    ],
)
def test_vector_literal_rejects_bad_elements(bad: list[object]) -> None:
    with pytest.raises(TypeError):
        vector_literal(bad)  # type: ignore[arg-type]


def test_render_migration_sql_replaces_placeholder() -> None:
    sql = "CREATE TABLE t (embedding vector({{EMBEDDING_DIMENSION}}) NOT NULL);"
    rendered = render_migration_sql(sql, 384)
    assert rendered == "CREATE TABLE t (embedding vector(384) NOT NULL);"
    assert "{{EMBEDDING_DIMENSION}}" not in rendered


def test_render_migration_sql_accepts_bounds() -> None:
    assert "vector(64)" in render_migration_sql("vector({{EMBEDDING_DIMENSION}})", 64)
    assert "vector(4096)" in render_migration_sql(
        "vector({{EMBEDDING_DIMENSION}})", 4096
    )


@pytest.mark.parametrize("bad", [63, 0, -1, 4097, 10_000])
def test_render_migration_sql_rejects_out_of_range(bad: int) -> None:
    with pytest.raises(ValueError):
        render_migration_sql("vector({{EMBEDDING_DIMENSION}})", bad)


@pytest.mark.parametrize("bad", [True, False])
def test_render_migration_sql_rejects_bool(bad: bool) -> None:
    with pytest.raises(TypeError):
        render_migration_sql("vector({{EMBEDDING_DIMENSION}})", bad)


@pytest.mark.parametrize(
    "bad", ["384", 384.0, None, "384); DROP TABLE documents; --"]
)
def test_render_migration_sql_rejects_non_int(bad: object) -> None:
    with pytest.raises(TypeError):
        render_migration_sql("vector({{EMBEDDING_DIMENSION}})", bad)  # type: ignore[arg-type]


def test_split_sql_statements_respects_quotes_and_comments() -> None:
    sql = """
    -- leading comment with ; inside
    CREATE TABLE demo (note TEXT DEFAULT 'a;b');
    /* block ; comment */
    INSERT INTO demo (note) VALUES ($$x;y$$);
    SELECT 1
    """
    statements = split_sql_statements(sql)
    assert len(statements) == 3
    assert statements[0].startswith("-- leading comment")
    assert statements[0].endswith("'a;b');")
    assert "$$x;y$$" in statements[1]
    assert statements[2].endswith("SELECT 1")


def test_initial_migration_renders_expected_schema() -> None:
    sql = INITIAL_MIGRATION.read_text(encoding="utf-8")
    assert "{{EMBEDDING_DIMENSION}}" in sql

    rendered = render_migration_sql(sql, 384)
    assert "{{EMBEDDING_DIMENSION}}" not in rendered
    assert "embedding vector(384) NOT NULL" in rendered
    for expected in (
        "embedding_meta",
        "documents",
        "chunks",
        "conversations",
        "messages",
        "idx_chunks_embedding_hnsw",
        "idx_chunks_tsv_gin",
        "idx_chunks_content_trgm",
        "idx_conversations_active_chat",
        "idx_messages_conv_id_desc",
    ):
        assert expected in rendered
    assert len(split_sql_statements(rendered)) >= 10


def test_create_pool_accepts_settings_and_url() -> None:
    from psycopg_pool import AsyncConnectionPool

    from app.db.pool import close_pool, create_pool

    settings = Settings(
        database_url="postgresql://user:pass@localhost:5432/tara_test",
        rayucode_api_key="test-rayucode-key",
        telegram_bot_token="123456:test-token",
    )
    from_settings = create_pool(settings)
    from_url = create_pool("postgresql://user:pass@localhost:5432/tara_test")
    try:
        assert isinstance(from_settings, AsyncConnectionPool)
        assert "tara_test" in str(from_settings.conninfo)
        assert "tara_test" in str(from_url.conninfo)
        with pytest.raises(TypeError):
            create_pool(123)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            create_pool("   ")
    finally:
        asyncio.run(close_pool(from_settings))
        asyncio.run(close_pool(from_url))


def _unit_vector(dimension: int, hot_index: int) -> list[float]:
    vector = [0.0] * dimension
    vector[hot_index % dimension] = 1.0
    return vector


@pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="TEST_DATABASE_URL is not set; skipping Postgres integration test",
)
def test_repository_roundtrip_against_postgres() -> None:
    asyncio.run(_exercise_repository(TEST_DATABASE_URL))


async def _exercise_repository(dsn: str) -> None:
    from app.db.migrations import run_migrations
    from app.db.pool import check_db_health, close_pool, create_pool, open_pool

    dimension = 384
    pool = create_pool(dsn)
    await open_pool(pool)
    try:
        assert await check_db_health(pool) is True

        # TEST_DATABASE_URL must point at a disposable database: the schema is reset.
        async with pool.connection() as conn:
            async with conn.transaction():
                await conn.execute(
                    "DROP TABLE IF EXISTS messages, conversations, chunks, "
                    "documents, embedding_meta, schema_migrations CASCADE"
                )

        await run_migrations(pool, dimension)
        await run_migrations(pool, dimension)  # idempotent re-run

        repo = Repository(pool)
        assert await repo.count_chunks() == 0
        assert await repo.has_chunks() is False
        assert await repo.get_embedding_meta() is None

        await repo.set_embedding_meta("local", "intfloat/multilingual-e5-small", dimension)
        meta = await repo.get_embedding_meta()
        assert meta is not None
        assert (meta.provider, meta.model_name, meta.dimension) == (
            "local",
            "intfloat/multilingual-e5-small",
            dimension,
        )

        breakfast_vector = _unit_vector(dimension, 0)
        pool_vector = _unit_vector(dimension, 1)
        chunks = [
            ChunkInput(
                chunk_index=0,
                section_path="Breakfast",
                content="Breakfast is served from 6:00 to 10:00 at the Tara Angkor restaurant.",
                token_estimate=14,
                metadata={"page": 1},
                embedding=breakfast_vector,
            ),
            ChunkInput(
                chunk_index=1,
                section_path="Pool",
                content="The swimming pool is open daily from 7:00 to 21:00.",
                token_estimate=12,
                metadata={"page": 2},
                embedding=pool_vector,
            ),
        ]
        document_id = await repo.upsert_document_with_chunks(
            source_path="data/knowledge_base/faq.md",
            title="FAQ",
            content_hash="hash-1",
            metadata={"source": "faq"},
            chunks=chunks,
        )
        assert isinstance(document_id, UUID)
        assert await repo.count_chunks() == 2
        assert await repo.has_chunks() is True
        assert await repo.get_document_hash("data/knowledge_base/faq.md") == "hash-1"
        assert await repo.list_document_paths() == ["data/knowledge_base/faq.md"]

        results = await repo.hybrid_search(
            query_text="breakfast served",
            query_embedding=breakfast_vector,
            top_k=5,
        )
        assert results, "hybrid_search returned no rows"
        top = results[0]
        assert top.document_id == document_id
        assert top.source_path == "data/knowledge_base/faq.md"
        assert "Breakfast" in top.content
        assert top.score > 0.0
        assert top.vector_score == pytest.approx(1.0, abs=1e-6)
        assert top.fts_score > 0.0

        filtered = await repo.hybrid_search(
            query_text="breakfast served",
            query_embedding=breakfast_vector,
            top_k=5,
            min_vector_score=0.5,
        )
        assert all("swimming pool" not in chunk.content for chunk in filtered)

        # Re-ingesting replaces chunks instead of duplicating them.
        await repo.upsert_document_with_chunks(
            source_path="data/knowledge_base/faq.md",
            title="FAQ",
            content_hash="hash-2",
            metadata={"source": "faq"},
            chunks=[chunks[0]],
        )
        assert await repo.count_chunks() == 1
        assert await repo.get_document_hash("data/knowledge_base/faq.md") == "hash-2"

        # Conversations and messages.
        conversation_id = await repo.get_or_create_active_conversation(1001, 2002)
        assert (
            await repo.get_or_create_active_conversation(1001, 2002) == conversation_id
        )
        first_message_id = await repo.add_message(
            conversation_id, "user", "What time is breakfast?"
        )
        second_message_id = await repo.add_message(
            conversation_id,
            "assistant",
            "Breakfast is served from 6:00 to 10:00.",
            retrieved_chunk_ids=[top.id],
        )
        assert second_message_id > first_message_id

        recent = await repo.get_recent_messages(conversation_id, 10)
        assert [message.role for message in recent] == ["user", "assistant"]
        assert recent[0].id == first_message_id
        assert recent[0].content == "What time is breakfast?"

        new_conversation_id = await repo.reset_conversation(1001, 2002)
        assert new_conversation_id != conversation_id
        assert (
            await repo.get_or_create_active_conversation(1001, 2002)
            == new_conversation_id
        )
        assert await repo.get_recent_messages(new_conversation_id, 10) == []

        with pytest.raises(ValueError):
            await repo.add_message(conversation_id, "system", "not allowed")

        await repo.delete_document_by_path("data/knowledge_base/faq.md")
        assert await repo.count_chunks() == 0
        assert await repo.list_document_paths() == []

        await repo.upsert_document_with_chunks(
            source_path="data/knowledge_base/other.md",
            title="Other",
            content_hash="hash-3",
            metadata={},
            chunks=[],
        )
        assert await repo.list_document_paths() == ["data/knowledge_base/other.md"]
        await repo.clear_all_documents()
        assert await repo.list_document_paths() == []
    finally:
        await close_pool(pool)
