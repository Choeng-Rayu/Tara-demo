# Tara Angkor Bot — 26 Dec 2026 Feedback Follow-up

_Internal follow-up to Paul's 26 December 2026 29-case report. This is not the historical 14-case acceptance document and does not replace `docs/TEST_RESULTS.md`._

## Reported baseline (Paul's report — not our result)

- **29 English/Khmer questions:** **22 pass, 6 minor, 1 fail** as reported by Paul on 26 December 2026.
- Prices, times, taxes, package rules and Khmer/English parity were reported correct; the bot did not invent prices, discounts, availability or unpublished policies, and refused to disclose its underlying model.
- Flagged issues: a Khmer booking reply was cut off mid-line (**D7**), replies added details outside the guest information, raw Markdown characters leaked (`*is*`, `**`), booking replies were not ordered price-first, and replies could be shorter.

## Five fixes

1. **Khmer booking truncation (D7).** Answer completions now reject non-`stop` finishes, use a larger Khmer budget (3200 tokens; 2000 for English), allow at most one shorter regeneration, and never return partial text. If generation still fails, the service sends a localized safe fallback without persisting partial output.
2. **Guest-information-only knowledge base.** The KB is restricted to Part 1 of the approved 26 Dec 2026 guest information. Flagged legacy details were removed, and `tests/test_kb_hygiene.py` now forbids them while asserting the current published values.
3. **Raw formatting leaks.** `app/bot/formatting.py` parses common Markdown emphasis into Telegram-safe HTML, tolerates dangling delimiters, preserves literal prices/URLs, closes and reopens markup across chunk boundaries, and keeps a clean plain-text fallback. Voice captions use Telegram's UTF-16 length check with plain-caption fallback.
4. **Booking reply order.** For direct booking requests in English or Khmer, replies now give the published room rate and inclusions first, then the details to send (arrival/departure dates, guest count, name), then Reservations contact once. The bot never claims live availability or confirms a booking, and does not guess missing fields.
5. **Shorter, focused replies.** Both languages now lead with concise key facts, avoid unsolicited background, menus, marketing or repeated contacts, and use conversation history only to resolve intent — never as a factual source.

## Source findings

- The original KB inherited in the initial git version contained flagged details: **Golden River**, **Tong Tara seats 150**, **119 m²**, **hair dryer**, **soft duvet setup**, **Frangipani flower namesake**, **shakes/juices**, and **Guest Relations languages**.
- These fact-sheet/legacy details are **no longer retained, even where accurate**; Part 1 of the 26 Dec 2026 guest information is the guest-facing source of truth.
- **Ground floor**, **dial 0**, and **concierge buying temple passes** were not found in the KB versions checked or approved Part 1; the combined claim is forbidden by tests. No exact model-cause is speculated.

## Verification and limits

| Check | Result |
| --- | --- |
| Approved KB ingestion | Six approved Part 1 files ingested with real multilingual embeddings into disposable pgvector: **65 chunks, zero errors**. |
| Legacy chunk content | SQL check of stored chunk content after ingestion returned **0** rows for representative flagged legacy phrases. |
| Full test suite (integrated hardened tree) | **631 passed, 0 skipped** with separate disposable pgvector DBs. Supersedes the earlier 565-passed run from before startup-ingestion hardening. |
| Evaluation grader | **91 tests passed**. Stricter grading checks exact guest-information answers and rejects unsupported claims; passing is not a guarantee of live model answers. |
| Lint and whitespace | `.venv/bin/ruff check app scripts tests` and `git diff --check` pass. |
| D7 CLI | **1/1** against the actual guest documents and real Postgres with the gateway disabled on localhost — **no model call**. |
| D7 original mocked truncation | The original truncation replay (Telegram text handler → RagService → RayuCodeLLM wrapper → real Postgres, with model and Telegram mocked; reply complete, no partial message sent or stored, passed in **0.88s**) remains separately tested and is not replaced by the CLI run. |
| Real handler with Telegram mocked | Confirmed the handler path with Telegram mocked. |
| Unchanged index re-ingest | **6 approved files / 65 chunks / 0 errors**; a repeat run skips all **6** files and preserves all **65** chunks. |
| Docker (final rerun) | Image build and `docker run --rm --network none` smoke both exited **0**; `app.main` imported, with the six numbered guest guides plus `scripts/ingest.py` present and `docs/`, `tests/` and `scripts/eval_rag.py` absent. An English sample booking produced **$180** using the packaged documents. Offline packaging/smoke check only — not live Telegram startup or deployment. |

### Hardening summary

- **Optional startup integrity:** with `AUTO_INGEST_ON_STARTUP=true`, startup **refuses to boot** if ingestion raises, a document fails to load, no documents are found, or the index has zero chunks (`StartupIngestionError` in `app/main.py`); strict load aborts and pruning is skipped when errors were recorded. Setting it `false` is intended only for a verified index.
- **No-evidence fallback:** when no guest-information evidence supports an answer, the service declines with a safe localized fallback instead of inventing details.
- **Stricter grading:** the evaluation grader now checks exact answers and rejects unsupported extra details.

These checks do **not** guarantee live model answers, and no production tests were run.

## Follow-up accuracy

Measured checks above pass on the integrated hardened tree, with the caveats below. The **28 other reconstructed scenarios** were not run live (only D7 was exercised via the CLI), and the **canonical 14-case acceptance suite was not rerun**. No live model answer accuracy result is claimed beyond what is listed here.

**Transparent limits:** the 29 reconstructed scenarios are our regression suite, not Paul's verbatim questions, and none were run against the live bot, including D7. D7 ran via the local CLI with the gateway disabled, so no live model call was made; the original mocked truncation replay remains a fixture with model and Telegram mocked, not a real guest answer. No production bot messages, tests, deployment, commit or push were performed. The local final Docker result above is an offline smoke check, not an earlier or live run and not live Telegram startup or deployment.
