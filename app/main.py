"""FastAPI application entrypoint and Telegram bot lifecycle."""

from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from telegram import Update

from app.bot.runner import build_telegram_application, start_bot, stop_bot
from app.config import Settings, get_settings
from app.db.migrations import run_migrations
from app.db.pool import check_db_health, close_pool, create_pool, open_pool
from app.db.repository import Repository
from app.logging_setup import configure_logging
from app.rag.embeddings import create_embedder, verify_embedding_compatibility
from app.rag.ingestion import ingest_directory
from app.rag.llm import RayuCodeLLM
from app.rag.service import RagService

logger = logging.getLogger(__name__)


class StartupIngestionError(RuntimeError):
    """Raised when configured startup ingestion fails or leaves an unusable index."""


async def _close_resource(resource: object) -> None:
    """Close a client resource regardless of whether it uses sync or async close."""
    aclose = getattr(resource, "aclose", None)
    if aclose is not None:
        await aclose()
        return
    close = getattr(resource, "close", None)
    if close is not None:
        result = close()
        if hasattr(result, "__await__"):
            await result


async def _verify_embeddings(repo: Repository, embedder: object) -> None:
    """Verify stored chunk embeddings match the configured embedder, if any exist."""
    await verify_embedding_compatibility(repo, embedder)


async def _run_startup_ingestion(
    repo: Repository, embedder: object, settings: Settings
) -> None:
    """Run configured startup ingestion and fail hard on errors or an empty index."""
    try:
        report = await ingest_directory(repo, embedder, settings, prune=True)
    except Exception as exc:
        raise StartupIngestionError(f"Startup ingestion failed: {exc}") from exc

    logger.info("Auto-ingest report: %s", report)

    errors = list(getattr(report, "errors", ()) or ())
    if errors:
        detail = "; ".join(str(error) for error in errors)
        raise StartupIngestionError(
            f"Startup ingestion reported document errors: {detail}"
        )

    scanned = int(getattr(report, "scanned", 0) or 0)
    if scanned <= 0:
        kb_dir = getattr(settings, "kb_dir", None)
        raise StartupIngestionError(
            f"Startup ingestion found no knowledge base documents in {kb_dir!r}."
        )

    chunk_count = await repo.count_chunks()
    if chunk_count <= 0:
        raise StartupIngestionError(
            "Startup ingestion left no indexed chunks; refusing to start with an empty index."
        )

    logger.info(
        "Startup ingestion verified: %d scanned, %d ingested, %d skipped, %d indexed chunks.",
        scanned,
        int(getattr(report, "ingested", 0) or 0),
        int(getattr(report, "skipped", 0) or 0),
        chunk_count,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    app.state.settings = settings
    app.state.ready = False
    app.state.pool = None
    app.state.embedder = None
    app.state.llm = None
    app.state.telegram_app = None

    pool = None
    embedder = None
    llm = None
    telegram_app = None

    try:
        pool = create_pool(settings)
        await open_pool(pool)
        await run_migrations(pool, settings.embedding_dimension)

        repo = Repository(pool)
        embedder = create_embedder(settings)
        await embedder.warmup()
        app.state.embedder = embedder

        await _verify_embeddings(repo, embedder)

        if settings.auto_ingest_on_startup:
            await _run_startup_ingestion(repo, embedder, settings)

        llm = RayuCodeLLM(settings)
        app.state.llm = llm

        rag_service = RagService(repo=repo, embedder=embedder, llm=llm, settings=settings)

        telegram_app = build_telegram_application(settings, rag_service)
        await start_bot(telegram_app, settings)
        app.state.telegram_app = telegram_app
        app.state.pool = pool

        app.state.ready = True
        logger.info("Application startup complete.")
        yield
    finally:
        app.state.ready = False
        if telegram_app is not None:
            try:
                await stop_bot(telegram_app)
            except Exception:
                logger.exception("Error while stopping Telegram bot.")
        if llm is not None:
            try:
                await _close_resource(llm)
            except Exception:
                logger.exception("Error while closing LLM client.")
        if embedder is not None:
            try:
                await _close_resource(embedder)
            except Exception:
                logger.exception("Error while closing embedder.")
        if pool is not None:
            try:
                await close_pool(pool)
            except Exception:
                logger.exception("Error while closing database pool.")


app = FastAPI(title="Tara Angkor Hotel Assistant", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready(request: Request) -> JSONResponse:
    state = request.app.state
    if not getattr(state, "ready", False):
        return JSONResponse({"status": "starting"}, status_code=503)

    pool = getattr(state, "pool", None)
    if pool is None:
        return JSONResponse({"status": "unavailable"}, status_code=503)

    try:
        healthy = await check_db_health(pool)
    except Exception:
        logger.exception("Database health check failed.")
        healthy = False

    if not healthy:
        return JSONResponse({"status": "unhealthy"}, status_code=503)

    return JSONResponse({"status": "ready"}, status_code=200)


@app.post("/webhook/telegram")
async def telegram_webhook(request: Request):
    state = request.app.state
    settings: Settings = getattr(state, "settings", None) or get_settings()

    if settings.telegram_mode != "webhook":
        return JSONResponse({"detail": "Not found"}, status_code=404)

    secret = settings.telegram_webhook_secret
    if secret:
        provided = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(provided, secret):
            return JSONResponse({"detail": "Forbidden"}, status_code=403)

    telegram_app = getattr(state, "telegram_app", None)
    if telegram_app is None:
        return JSONResponse({"detail": "Bot not ready"}, status_code=503)

    payload = await request.json()
    update = Update.de_json(payload, telegram_app.bot)
    await telegram_app.process_update(update)
    return {"ok": True}
