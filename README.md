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
     ├── Embedder (fastembed intfloat/multilingual-e5-small, or OpenAI embeddings)
     ├── PostgreSQL + pgvector   (chunks, embeddings, chat history)
     └── RayuCodeLLM (OpenAI-compatible chat completions)
```

- **FastAPI** (`app/main.py`) exposes `/health`, `/ready`, and `/webhook/telegram`
  and owns the application lifespan (DB pool, migrations, embedder warm-up,
  optional auto-ingest with pruning, Telegram app start/stop).
- **Knowledge base** lives in `data/knowledge_base/` (PDF/DOCX/Markdown/TXT) and is
  baked into the Docker image so redeploys are self-contained.
- **Docker Compose** runs `postgres` (pgvector) and `bot` together and is
  Coolify-native: the bot port is `expose`d internally only (no host port 8000
  conflict with Coolify's dashboard).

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
# Edit .env: set TELEGRAM_BOT_TOKEN, RAYUCODE_API_KEY and a strong POSTGRES_PASSWORD
docker compose up --build
```

The bot starts in `polling` mode and auto-ingests `data/knowledge_base/` on first
boot (`AUTO_INGEST_ON_STARTUP=true`). With startup ingestion enabled, a failed
refresh or an empty index makes the app refuse to start rather than serve stale
data — only set `AUTO_INGEST_ON_STARTUP=false` when the existing index has been
verified manually. Useful commands:

```bash
# Re-ingest the knowledge base manually (prune removes deleted files)
docker compose exec bot python -m scripts.ingest --prune

# Run the test suite
pytest -v
```

### Retrieval/answer evaluation

`scripts/eval_rag.py` is excluded from the Docker image by `.dockerignore`
(along with `docs/` and `tests/`), so run it locally from the repository root
rather than with `docker compose exec bot`. Use an **explicit isolated database**
(never the production or Compose database), a **test-authorized gateway
credential**, and a **dummy Telegram token**. Populate the isolated database
first (and after knowledge-base changes) with `scripts.ingest --prune`, and keep
the local FastEmbed cache in a writable directory:

```bash
# Quoted values are illustrative; replace them before running.
export DATABASE_URL='postgresql://postgres:your_password@localhost:5432/tara_eval'
export RAYUCODE_API_KEY='your_test_authorized_key_here'
export TELEGRAM_BOT_TOKEN='000000000:TEST_DUMMY_TOKEN'
export FASTEMBED_CACHE_PATH="$PWD/.cache/fastembed"

# Prepare the isolated eval database
python -m scripts.ingest --prune

# Run the default suite
python -m scripts.eval_rag

# Run the follow-up conversation suite
python -m scripts.eval_rag --suite followups
```

Health checks: `GET http://localhost:8000/health` (liveness) and `GET /ready`
(database + startup readiness).

## Replacing the hotel documents

- Drop new PDF / DOCX / Markdown / TXT files into `data/knowledge_base/` and
  remove outdated ones; the startup auto-ingest now prunes documents whose files
  are gone.
- **Do not** put Part 2 or internal team notes in the knowledge base. Those belong
  in `docs/` and are never ingested nor shipped in the image.
- Restart the stack (or re-run `python -m scripts.ingest --prune`) to refresh the index.
- Changing the embedding model or provider requires a re-ingest; the app verifies
  embedding compatibility against stored metadata.

## Coolify Deployment Guide

1. **Create the resource.** In Coolify: **Resource → Docker Compose**, point it at
   this repository and select `docker-compose.yml`. No `APP_PORT` or host port
   mapping is needed — the `bot` service exposes port `8000` internally only.
2. **Set the required environment variables** (Coolify → Environment Variables).
   Only three are required to go live immediately:
   - `RAYUCODE_API_KEY` — your RayuCode API key
   - `TELEGRAM_BOT_TOKEN` — token from @BotFather
   - `POSTGRES_PASSWORD` — a strong password (do not keep `change_me_strong_password`)

   `DATABASE_URL` auto-wires to `postgres:5432` from `POSTGRES_USER` /
   `POSTGRES_PASSWORD` / `POSTGRES_DB`, so you do **not** need to set it manually.
   Everything else has production defaults in `docker-compose.yml`
   (`RAYUCODE_BASE_URL=https://gateway.rayucode.com/v1`, `RAYUCODE_MODEL=gpt-6-luna`,
   `EMBEDDING_PROVIDER=local`, `EMBEDDING_MODEL=intfloat/multilingual-e5-small`,
   `EMBEDDING_DIMENSION=384`, `KB_DIR=data/knowledge_base`,
   `AUTO_INGEST_ON_STARTUP=true`, `LOG_FORMAT=json`).
3. **Deploy.** On first boot the bot downloads the ONNX embedding model into the
   named volume `fastembed_cache`, runs migrations, auto-ingests
   `data/knowledge_base/` (baked into the image) and connects to Telegram. The
   healthcheck allows a 120s start period for this. `pg_data` and
   `fastembed_cache` persist across redeploys.
4. **Use webhook mode (recommended for production):**
   - In Coolify, attach an HTTPS domain to the **`bot`** service and point it at
     port **`8000`**. The port is exposed internally only, so there is zero host
     port 8000 conflict with Coolify's own dashboard; Coolify's Traefik/Caddy
     proxy routes straight to it.
   - Set `TELEGRAM_MODE=webhook`.
   - Set `TELEGRAM_WEBHOOK_URL=https://<your-domain>/webhook/telegram`
     (a bare domain or trailing slash is normalized automatically).
   - Set `TELEGRAM_WEBHOOK_SECRET=<random-secret>`; Telegram echoes it in the
     `X-Telegram-Bot-Api-Secret-Token` header and the app rejects mismatches with
     `403`. Wrong mode or unset URL returns `404` on the webhook route.
5. **Polling mode (default).** Leave `TELEGRAM_MODE=polling` and no domain is
   needed. On startup the bot clears any leftover webhook before polling, so
   switching back from webhook mode never fails with Telegram `409 Conflict`.
   > ⚠️ **Never run a local `polling` instance at the same time as Coolify
   > `polling`** — Telegram allows only one polling consumer per bot token and
   > the second one will fail with `409 Conflict`.
6. After first boot completes ingestion and you have verified the index, you may
   set `AUTO_INGEST_ON_STARTUP=false` to speed up restarts. While it is `true`,
   startup fails (and the healthcheck keeps retrying) if the refresh fails or
   the index is empty, instead of starting on stale data.

## Switching embedding providers

| Provider | `EMBEDDING_PROVIDER` | `EMBEDDING_MODEL` | `EMBEDDING_DIMENSION` |
| --- | --- | --- | --- |
| Local (no API cost, fast) | `local` | `intfloat/multilingual-e5-small` | `384` |
| OpenAI API | `openai` | `text-embedding-3-small` | `1536` |

After switching providers or models you must re-ingest (`python -m scripts.ingest
--rebuild`) so the stored vectors match the new dimension. The app checks
compatibility on startup and warns/fails clearly if they disagree.

## Running tests

```bash
pip install -e ".[dev]"
pytest -v
```

## Environment variables

See `.env.example` for the full, documented list. Highlights:

| Variable | Default | Purpose |
| --- | --- | --- |
| `TELEGRAM_BOT_TOKEN` | (required) | Bot token from @BotFather |
| `TELEGRAM_MODE` | `polling` | `polling` or `webhook` |
| `TELEGRAM_WEBHOOK_URL` | empty | Public HTTPS webhook URL (webhook mode) |
| `TELEGRAM_WEBHOOK_SECRET` | empty | Shared secret for webhook header verification |
| `TELEGRAM_RATE_LIMIT_PER_MINUTE` | `20` | Per-user message rate limit |
| `DATABASE_URL` | derived in Compose | PostgreSQL connection string (pgvector enabled) |
| `POSTGRES_PASSWORD` | `change_me_strong_password` | Postgres bootstrap password — override in production |
| `RAYUCODE_API_KEY` | (required) | LLM API key — rotate if leaked |
| `RAYUCODE_BASE_URL` | `https://gateway.rayucode.com/v1` | OpenAI-compatible endpoint |
| `RAYUCODE_MODEL` | `gpt-6-luna` | Chat completion model |
| `VOICE_ENABLED` | `true` | Accept guest voice notes and reply (voice + text for English, text fallback for Khmer) |
| `RAYUCODE_STT_MODEL` | `rayu-stt` | RayuCode speech-to-text model (English, Khmer, and ~75 languages via auto language detection) |
| `RAYUCODE_TTS_MODEL` | `rayu-tts` | RayuCode text-to-speech model (`rayu-tts`); set empty to reply to voice notes with text only |
| `RAYUCODE_TTS_VOICE` | `nova` | Voice on `rayu-tts` (`alloy`, `echo`, `fable`, `onyx`, `nova`, `shimmer`) — English-based voices |
| `EMBEDDING_PROVIDER` | `local` | `local` (fastembed) or `openai` |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Embedding model |
| `EMBEDDING_DIMENSION` | `384` | Embedding vector size |
| `KB_DIR` | `data/knowledge_base` | Path to the hotel knowledge base |
| `AUTO_INGEST_ON_STARTUP` | `true` (Compose) | Ingest (and prune) `KB_DIR` on startup |
| `CHUNK_SIZE_CHARS` / `CHUNK_OVERLAP_CHARS` | `1000` / `150` | Chunking parameters |
| `RAG_TOP_K` / `RAG_HISTORY_TURNS` | `6` / `6` | Retrieval depth and chat memory |
| `HOTEL_NAME` | `Tara Angkor Hotel` | Hotel name shown to guests |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `json` | Logging configuration |

### Bot commands

- `/start` — bilingual welcome, capabilities, reservations contact
- `/new` (alias `/reset`) — clear conversation memory
- `/help` — usage guide and hotel contact details
