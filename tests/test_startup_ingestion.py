"""Startup lifecycle tests for configured auto-ingestion validation."""

from __future__ import annotations

import json
import zipfile
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI

import app.main as main_module
from app.rag.ingestion import IngestionReport


class _FakePool:
    pass


class _FakeEmbedder:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def warmup(self) -> None:
        self.events.append("embedder.warmup")

    async def aclose(self) -> None:
        self.events.append("embedder.close")


class _FakeLLM:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def aclose(self) -> None:
        self.events.append("llm.close")


class _FakeRepo:
    def __init__(self, chunk_count: int) -> None:
        self.chunk_count = chunk_count
        self.writes: list[str] = []

    async def count_chunks(self) -> int:
        return self.chunk_count

    async def upsert_document_with_chunks(self, *_args: Any, **_kwargs: Any) -> None:
        self.writes.append("upsert")

    async def prune_documents(self, _keep_paths: Any) -> int:
        self.writes.append("prune")
        return 0

    async def clear_all_documents(self) -> None:
        self.writes.append("clear")

    async def delete_document_by_path(self, _source_path: str) -> None:
        self.writes.append("delete")


def _ingest_returning(report: IngestionReport):
    async def _impl(*_args: Any, **_kwargs: Any) -> IngestionReport:
        return report

    return _impl


def _ingest_raising(exc: Exception):
    async def _impl(*_args: Any, **_kwargs: Any) -> IngestionReport:
        raise exc

    return _impl


def _install_lifespan_doubles(
    monkeypatch: pytest.MonkeyPatch,
    *,
    auto_ingest: bool,
    ingest_impl: Any = None,
    chunk_count: int = 0,
    kb_dir: str = "data/knowledge_base",
) -> SimpleNamespace:
    events: list[str] = []
    ingest_calls: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    settings = SimpleNamespace(
        log_level="INFO",
        log_format="text",
        auto_ingest_on_startup=auto_ingest,
        kb_dir=kb_dir,
        embedding_dimension=384,
    )
    pool = _FakePool()
    embedder = _FakeEmbedder(events)
    llm = _FakeLLM(events)
    repo = _FakeRepo(chunk_count)
    telegram_app = SimpleNamespace(name="telegram")

    async def open_pool(_pool: Any) -> None:
        events.append("pool.open")

    async def close_pool(_pool: Any) -> None:
        events.append("pool.close")

    async def run_migrations(*_args: Any, **_kwargs: Any) -> None:
        events.append("migrations")

    async def verify_embedding_compatibility(*_args: Any, **_kwargs: Any) -> None:
        events.append("embeddings.verify")

    original_ingest_directory = main_module.ingest_directory

    async def ingest_directory(*args: Any, **kwargs: Any) -> IngestionReport:
        events.append("ingest")
        ingest_calls.append((args, kwargs))
        if ingest_impl is None:
            return await original_ingest_directory(*args, **kwargs)
        return await ingest_impl(*args, **kwargs)

    async def start_bot(*_args: Any, **_kwargs: Any) -> None:
        events.append("bot.start")

    async def stop_bot(*_args: Any, **_kwargs: Any) -> None:
        events.append("bot.stop")

    async def check_db_health(_pool: Any) -> bool:
        return True

    def build_telegram_application(*_args: Any, **_kwargs: Any) -> Any:
        events.append("bot.build")
        return telegram_app

    monkeypatch.setattr(main_module, "get_settings", lambda: settings)
    monkeypatch.setattr(main_module, "configure_logging", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(main_module, "create_pool", lambda _settings: pool)
    monkeypatch.setattr(main_module, "open_pool", open_pool)
    monkeypatch.setattr(main_module, "run_migrations", run_migrations)
    monkeypatch.setattr(main_module, "Repository", lambda _pool: repo)
    monkeypatch.setattr(main_module, "create_embedder", lambda _settings: embedder)
    monkeypatch.setattr(
        main_module, "verify_embedding_compatibility", verify_embedding_compatibility
    )
    monkeypatch.setattr(main_module, "ingest_directory", ingest_directory)
    monkeypatch.setattr(main_module, "RayuCodeLLM", lambda _settings: llm)
    monkeypatch.setattr(main_module, "RagService", lambda **_kwargs: object())
    monkeypatch.setattr(main_module, "build_telegram_application", build_telegram_application)
    monkeypatch.setattr(main_module, "start_bot", start_bot)
    monkeypatch.setattr(main_module, "stop_bot", stop_bot)
    monkeypatch.setattr(main_module, "close_pool", close_pool)
    monkeypatch.setattr(main_module, "check_db_health", check_db_health)

    app = FastAPI(lifespan=main_module.lifespan)
    return SimpleNamespace(
        app=app,
        settings=settings,
        events=events,
        ingest_calls=ingest_calls,
        repo=repo,
        pool=pool,
        embedder=embedder,
        llm=llm,
        telegram_app=telegram_app,
    )


async def _ready_response(app: FastAPI) -> tuple[int, dict[str, str]]:
    response = await main_module.ready(SimpleNamespace(app=app))
    return response.status_code, json.loads(response.body)


@pytest.mark.parametrize(
    ("ingest_impl", "chunk_count", "match"),
    [
        pytest.param(
            _ingest_raising(RuntimeError("embedder unavailable")),
            65,
            "embedder unavailable",
            id="ingest-raises",
        ),
        pytest.param(
            _ingest_raising(FileNotFoundError("kb missing")),
            65,
            "kb missing",
            id="ingest-file-not-found",
        ),
        pytest.param(
            _ingest_returning(
                IngestionReport(scanned=2, ingested=1, errors=["guest.md: bad pdf"])
            ),
            65,
            "reported document errors",
            id="report-errors",
        ),
        pytest.param(
            _ingest_returning(IngestionReport(scanned=0, skipped=0)),
            65,
            "no knowledge base documents",
            id="missing-dir-stale-index",
        ),
        pytest.param(
            _ingest_returning(IngestionReport(scanned=2, ingested=2, total_chunks=0)),
            0,
            "no indexed chunks",
            id="empty-index",
        ),
    ],
)
async def test_startup_ingestion_failures_abort_startup(
    monkeypatch: pytest.MonkeyPatch,
    ingest_impl: Any,
    chunk_count: int,
    match: str,
) -> None:
    harness = _install_lifespan_doubles(
        monkeypatch,
        auto_ingest=True,
        ingest_impl=ingest_impl,
        chunk_count=chunk_count,
    )

    with pytest.raises(main_module.StartupIngestionError, match=match):
        async with harness.app.router.lifespan_context(harness.app):
            pass

    assert harness.app.state.ready is False
    assert harness.app.state.telegram_app is None
    assert "bot.build" not in harness.events
    assert "bot.start" not in harness.events
    assert "llm.close" not in harness.events
    assert harness.events[-2:] == ["embedder.close", "pool.close"]
    assert harness.ingest_calls[0][1] == {"prune": True}

    status, body = await _ready_response(harness.app)
    assert status == 503
    assert body == {"status": "starting"}


@pytest.mark.parametrize(
    ("report", "chunk_count"),
    [
        pytest.param(
            IngestionReport(scanned=3, ingested=0, skipped=3, total_chunks=0),
            65,
            id="all-unchanged-documents",
        ),
        pytest.param(
            IngestionReport(scanned=6, ingested=6, skipped=0, total_chunks=65),
            65,
            id="newly-ingested-documents",
        ),
    ],
)
async def test_startup_ingestion_success_starts_bot_and_is_ready(
    monkeypatch: pytest.MonkeyPatch,
    report: IngestionReport,
    chunk_count: int,
) -> None:
    harness = _install_lifespan_doubles(
        monkeypatch,
        auto_ingest=True,
        ingest_impl=_ingest_returning(report),
        chunk_count=chunk_count,
    )

    async with harness.app.router.lifespan_context(harness.app):
        assert harness.app.state.ready is True
        assert harness.app.state.telegram_app is harness.telegram_app
        assert harness.ingest_calls[0][1] == {"prune": True}
        status, body = await _ready_response(harness.app)
        assert status == 200
        assert body == {"status": "ready"}
        assert harness.events.index("ingest") < harness.events.index("bot.start")

    assert harness.app.state.ready is False
    assert "bot.stop" in harness.events
    assert harness.events[-3:] == ["llm.close", "embedder.close", "pool.close"]


async def test_startup_auto_ingest_opt_out_skips_ingestion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _unexpected_ingest(*_args: Any, **_kwargs: Any) -> IngestionReport:
        raise AssertionError("ingest_directory must not run when auto-ingest is disabled")

    harness = _install_lifespan_doubles(
        monkeypatch,
        auto_ingest=False,
        ingest_impl=_unexpected_ingest,
        chunk_count=0,
    )

    async with harness.app.router.lifespan_context(harness.app):
        assert harness.app.state.ready is True
        assert "ingest" not in harness.events
        status, body = await _ready_response(harness.app)
        assert status == 200
        assert body == {"status": "ready"}

    assert "bot.start" in harness.events
    assert harness.events[-3:] == ["llm.close", "embedder.close", "pool.close"]


async def test_startup_rejects_unloadable_kb_file_before_any_index_writes(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    kb_dir = tmp_path / "kb"
    kb_dir.mkdir()
    (kb_dir / "01_overview.md").write_text(
        "# Overview\n\nGuest information.\n", encoding="utf-8"
    )
    (kb_dir / "README.md").write_text("# Internal\n\nSkip me.\n", encoding="utf-8")
    with zipfile.ZipFile(kb_dir / "corrupt.docx", "w") as archive:
        archive.writestr("not-a-doc", "nope")

    harness = _install_lifespan_doubles(
        monkeypatch,
        auto_ingest=True,
        chunk_count=65,
        kb_dir=str(kb_dir),
    )

    with pytest.raises(main_module.StartupIngestionError, match="corrupt.docx"):
        async with harness.app.router.lifespan_context(harness.app):
            pass

    assert harness.repo.writes == []
    assert "bot.build" not in harness.events
    assert "bot.start" not in harness.events
    assert harness.ingest_calls[0][1] == {"prune": True}
    assert harness.events[-2:] == ["embedder.close", "pool.close"]
