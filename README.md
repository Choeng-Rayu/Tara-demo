# Tara Angkor Hotel — Multilingual RAG Telegram Bot

A production-ready Telegram assistant for **Tara Angkor Hotel** that answers guest
questions in **English and Khmer** using a retrieval-augmented generation (RAG)
pipeline backed by PostgreSQL + pgvector, a local multilingual embedding model, and
the RayuCode (OpenAI-compatible) LLM API.

## Architecture

```
Telegram user
     │
     ▼
python-telegram-bot (polling or webhook)
     │  app/bot/handlers.py  (rate limit, typing indicator, safe HTML replies)
     ▼
RagService  (app/rag/service.py)
     ├── Embedder (fastembed multilingual-e5-small, or OpenAI embeddings)
     ├── PostgreSQL + pgvector   (chunks, embeddings, chat history)
     └── RayuCodeLLM (OpenAI-compatible chat completions)
```

- **FastAPI** (`app/main.py`) exposes `/health`, `/ready`, and `/webhook/telegram`
  and owns the application lifespan (DB pool, migrations, embedder warm-up,
  optional auto-ingest, Telegram app start/stop).
- **Knowledge base** lives in `data/knowledge_base/` (PDF/DOCX/Markdown/TXT).
- **Docker Compose** runs `postgres` (pgvector) and `bot` together and is
  Coolify-friendly.

## Security

> ⚠️ **Rotate any API key that was ever pasted into a chat, ticket, or commit.**
> Put real secrets only in `.env` (or Coolify's environment UI). `.env` is
> gitignored and dockerignored — **never commit it**. `.env.example` contains
> placeholders only.

Internal team notes live under `docs/` and are excluded from the Docker image by
`.dockerignore`. Never publish `docs/INTERNAL_TEAM_NOTES.md`.

## Local quick start

```bash
cp .env.example .env
# Edit .env and set TELEGRAM_BOT_TOKEN and RAYUCODE_API_KEY
docker compose up --build
```

The bot starts in `polling` mode and auto-ingests `data/knowledge_base/` on first
boot (`AUTO_INGEST_ON_STARTUP=true`). Useful commands:

```bash
# Re-ingest the knowledge base manually
docker compose exec bot python -m scripts.ingest

# Run a quick retrieval/answer evaluation
docker compose exec bot python -m scripts.eval_rag

# Run the test suite
pytest -v
```

Health checks: `GET http://localhost:8000/health` (liveness) and `GET /ready`
(database + startup readiness).

## Replacing the hotel documents

- Drop new PDF / DOCX / Markdown / TXT files into `data/knowledge_base/` and
  remove outdated ones.
- **Do not** put Part 2 or internal team notes in the knowledge base. Those belong
  in `docs/` and are never ingested nor shipped in the image.
- Restart the stack (or re-run `python -m scripts.ingest`) to refresh the index.
- Changing the embedding model or provider requires a re-ingest; the app verifies
  embedding compatibility against stored metadata.

## Coolify deployment (Docker Compose)

1. Create a new Coolify resource → **Docker Compose** from this repository.
2. Coolify reads `docker-compose.yml` (services `postgres` and `bot`).
3. Set environment variables in Coolify (at minimum):
   - `TELEGRAM_BOT_TOKEN`
   - `RAYUCODE_API_KEY` (`your_rayucode_api_key_here` is only a placeholder)
   - `RAYUCODE_BASE_URL`, `RAYUCODE_MODEL`
   - `EMBEDDING_PROVIDER=local`, `EMBEDDING_MODEL=multilingual-e5-small`,
     `EMBEDDING_DIMENSION=384`
   - `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
   - `DATABASE_URL` pointing at the `postgres` service
   - `AUTO_INGEST_ON_STARTUP=true` for first boot
4. Deploy. The named volumes `pg_data` and `fastembed_cache` persist the database
   and the downloaded embedding model across redeploys.
5. **Switch to webhook (recommended for production):**
   - Assign an HTTPS domain to the `bot` service in Coolify.
   - Set `TELEGRAM_MODE=webhook`.
   - Set `TELEGRAM_WEBHOOK_URL=https://<your-domain>/webhook/telegram`.
   - Set `TELEGRAM_WEBHOOK_SECRET` to a random string; Telegram echoes it in the
     `X-Telegram-Bot-Api-Secret-Token` header and the app rejects mismatches with
     `403`. Unset/invalid secret or wrong mode returns `404` on the webhook route.
6. After first boot completes ingestion, you may set
   `AUTO_INGEST_ON_STARTUP=false` to speed up restarts.

## Switching embedding providers

| Provider | `EMBEDDING_PROVIDER` | `EMBEDDING_MODEL` | `EMBEDDING_DIMENSION` |
| --- | --- | --- | --- |
| Local (no API cost, fast) | `local` | `multilingual-e5-small` | `384` |
| OpenAI API | `openai` | `text-embedding-3-small` | `1536` |

After switching providers or models you must re-ingest (`python -m scripts.ingest`)
so the stored vectors match the new dimension. The app checks compatibility on
startup and warns/fails clearly if they disagree.

## Running tests

```bash
pip install -e ".[dev]"
pytest -v
```

## Environment variables

See `.env.example` for the full, documented list. Highlights:

| Variable | Purpose |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | Bot token from @BotFather |
| `TELEGRAM_MODE` | `polling` or `webhook` |
| `TELEGRAM_WEBHOOK_URL` | Public HTTPS webhook URL (webhook mode) |
| `TELEGRAM_WEBHOOK_SECRET` | Shared secret for webhook header verification |
| `DATABASE_URL` | PostgreSQL connection string (pgvector enabled) |
| `RAYUCODE_API_KEY` | LLM API key — rotate if leaked |
| `RAYUCODE_BASE_URL` / `RAYUCODE_MODEL` | OpenAI-compatible endpoint and model |
| `EMBEDDING_PROVIDER` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSION` | Embedding configuration |
| `AUTO_INGEST_ON_STARTUP` | Ingest `KB_DIRECTORY` on startup |
| `KB_DIRECTORY` | Path to the hotel knowledge base |

### Bot commands

- `/start` — bilingual welcome, capabilities, reservations contact
- `/new` (alias `/reset`) — clear conversation memory
- `/help` — usage guide and hotel contact details
