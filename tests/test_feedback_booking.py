"""End-to-end D7 regression: Telegram text handler -> RagService -> RayuCodeLLM -> Postgres.

Boundary exercised here (no live Telegram, LLM or network traffic):
- real ``handle_text`` and ``send_safe_reply`` with a fake Telegram update/message/bot
- real ``RagService`` in ``full_doc`` mode over the current guest-facing knowledge base
- real ``RayuCodeLLM`` with only its SDK chat-completions transport mocked
- real ``Repository`` on the disposable Postgres at ``TEST_FEEDBACK_DATABASE_URL``

The test is non-destructive: migrations are applied idempotently (tables are never
reset) and the conversation uses fresh synthetic Telegram IDs.
"""

from __future__ import annotations

import os
import re
import secrets
import sys
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from telegram.constants import ParseMode

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.bot.formatting import (  # noqa: E402
    MAX_TELEGRAM_MESSAGE_LENGTH,
    format_response_plain,
    telegram_text_length,
)
from app.bot.handlers import (  # noqa: E402
    ERROR_TEXT,
    SlidingWindowRateLimiter,
    handle_text,
)
from app.config import Settings  # noqa: E402
from app.db.migrations import run_migrations  # noqa: E402
from app.db.pool import check_db_health, close_pool, create_pool, open_pool  # noqa: E402
from app.db.repository import Repository  # noqa: E402
from app.rag.llm import (  # noqa: E402
    _LENGTH_RETRY_PROMPT,
    ANSWER_MAX_TOKENS_KM,
    MAX_ANSWER_TOKENS,
    RayuCodeLLM,
)
from app.rag.service import RagService, contains_khmer, load_full_kb_documents  # noqa: E402

KB_DIR = ROOT / "data" / "knowledge_base"
TEST_FEEDBACK_DATABASE_URL = os.environ.get("TEST_FEEDBACK_DATABASE_URL", "").strip()

D7_QUESTION = "ខ្ញុំចង់ធ្វើការកក់បន្ទប់ Deluxe ដោយចាប់ផ្តើមថ្ងៃទី 10 ខែមករា។"
OUT_OF_ROUTE_KM_QUESTION = "តើអាហារពេលព្រឹកបម្រើនៅម៉ោងប៉ុន្មាន?"
TORN_PARTIAL = "**អាហារព្រឹក៖** បម្រើពីម៉ោង 6:00 ... ចាប់ពី\n\n**គេហទំព័រ"
OUT_OF_ROUTE_COMPLETED = (
    "**អាហារព្រឹក៖** បម្រើនៅភោជនីយដ្ឋាន Tong Tara ពីម៉ោង 6:00 ដល់ម៉ោង 10:00 "
    "ជារៀងរាល់ថ្ងៃ។"
)
COMPLETED_ANSWER = (
    "**អត្រាបន្ទប់ Deluxe៖** $180 ក្នុងមួយយប់ សម្រាប់ភ្ញៀវ 1–2 នាក់ "
    "រួមទាំងពន្ធរដ្ឋាភិបាល 10% ពន្ធស្នាក់នៅ 2% និងអាហារព្រឹកប៊ូហ្វេអន្តរជាតិ។ "
    "តម្លៃដែលបានផ្សាយអាចផ្លាស់ប្តូរដោយមិនជូនដំណឹង ហើយផ្នែកកក់បន្ទប់នឹងបញ្ជាក់តម្លៃសម្រាប់កាលបរិច្ឆេទរបស់អ្នក។\n\n"
    "**ព័ត៌មានសម្រាប់ការកក់៖** សូមផ្ញើថ្ងៃមកដល់ និងថ្ងៃចេញ "
    "(ចាប់ពីថ្ងៃទី 10 ខែមករា) ចំនួនភ្ញៀវ និងឈ្មោះរបស់អ្នក។\n\n"
    "**ទំនាក់ទំនងកក់បន្ទប់៖** reservation@taraangkorhotel.com"
)

KB_FILENAMES = (
    "01_overview_location_contact.md",
    "02_rooms_and_suites.md",
    "03_packages.md",
    "04_dining_and_bars.md",
    "05_spa_wellness_pool.md",
    "06_experiences_and_events.md",
)
REQUIRED_CURRENT_FACTS = (
    "213 rooms and suites",
    "| Deluxe Room | $180 |",
    "45 minutes away by car",
    "Frangipani Restaurant is open daily from 10:00 to 23:00",
    "Guests who take the cooking class get 30% off at Tara Spa.",
    "meeting packages have no fixed price",
    "@taraangkorchannel",
    "t.me/taraangkorchannel",
    "reservation@taraangkorhotel.com",
)
REMOVED_LEGACY_FACTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("old room count 206", re.compile(r"\b206\b")),
    ("old room breakdown 179 Superior", re.compile(r"\b179\s+Superior", re.IGNORECASE)),
    ("old airport transfer time 15 minutes", re.compile(r"\b15\s*min", re.IGNORECASE)),
    ("broken Telegram link", re.compile(r"t\.me/TaraAngkorHotel", re.IGNORECASE)),
    ("internal reservations handle", re.compile(r"RSVMTara", re.IGNORECASE)),
    ("stale cooking wording", re.compile(r"confirm the final price", re.IGNORECASE)),
    (
        "stale Frangipani closing time",
        re.compile(r"10:00\s*(?:to|until|[-–—])\s*22:00", re.IGNORECASE),
    ),
    (
        "stale gym closing time",
        re.compile(
            r"gym[^.\n]{0,80}(?:no\s+closing\s+time|closing\s+time[^.\n]{0,20}not\s+published)",
            re.IGNORECASE,
        ),
    ),
    (
        "stale 20% cooking-class spa discount",
        re.compile(
            r"\b20\s*%[^.\n%]{0,60}\b(?:spa|massages?|treatments?)\b",
            re.IGNORECASE,
        ),
    ),
    ("removed hair dryer detail", re.compile(r"\bhair[-\s]?dryer\b", re.IGNORECASE)),
    ("removed duvet detail", re.compile(r"\bduvet\b", re.IGNORECASE)),
    ("removed Golden River detail", re.compile(r"\bGolden\s+River\b", re.IGNORECASE)),
    (
        "removed Tong Tara 150-seat detail",
        re.compile(
            r"\b(?:seats?\s+(?:up\s+to\s+)?150\b|150\s+(?:guests?|people|seats?|covers?)\b)",
            re.IGNORECASE,
        ),
    ),
    ("removed 119 m2 pool detail", re.compile(r"\b119\b")),
    (
        "removed four-elements detail",
        re.compile(r"\bfour\s+(?:vital\s+)?elements\b", re.IGNORECASE),
    ),
    ("removed Guest Relations detail", re.compile(r"\bguest\s+relations\b", re.IGNORECASE)),
    (
        "removed evening turn-down detail",
        re.compile(r"\bevening\s+turn[-\s]?down\b", re.IGNORECASE),
    ),
    ("removed shoe shine detail", re.compile(r"\bshoe\s*shine\b", re.IGNORECASE)),
    ("removed sustainability detail", re.compile(r"\bsustainabilit(?:y|ies)\b", re.IGNORECASE)),
)


class _TelegramHTMLValidator(HTMLParser):
    """Check rendered Telegram HTML uses only balanced, allowed tags."""

    _ALLOWED_TAGS = frozenset({"b", "i", "s", "code"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._stack: list[str] = []
        self._text: list[str] = []
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in self._ALLOWED_TAGS or attrs:
            self.errors.append(f"unexpected start tag {tag!r} with attrs {attrs!r}")
        self._stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        if not self._stack or self._stack[-1] != tag:
            self.errors.append(f"unexpected closing tag </{tag}>")
            return
        self._stack.pop()

    def handle_data(self, data: str) -> None:
        self._text.append(data)

    def visible_text(self) -> str:
        assert not self.errors, self.errors
        assert not self._stack, f"unclosed tags: {self._stack}"
        return "".join(self._text)


class _FakeCompletions:
    def __init__(self, responses: list[Any]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        index = len(self.calls) - 1
        if index >= len(self.responses):
            raise AssertionError("unexpected extra SDK completion request")
        return self.responses[index]


class _FakeBot:
    def __init__(self) -> None:
        self.chat_actions: list[dict[str, Any]] = []

    async def send_chat_action(self, **kwargs: Any) -> None:
        self.chat_actions.append(kwargs)


class _FakeMessage:
    def __init__(self, chat_id: int, text: str) -> None:
        self.chat_id = chat_id
        self.chat = SimpleNamespace(id=chat_id, type="private")
        self.text = text
        self.replies: list[dict[str, Any]] = []

    async def reply_text(self, text: str, **kwargs: Any) -> None:
        self.replies.append({"text": text, **kwargs})


def _completion(content: str, finish_reason: str, completion_tokens: int) -> Any:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content),
            )
        ],
        usage=SimpleNamespace(completion_tokens=completion_tokens),
    )


def _test_settings() -> Settings:
    return Settings(
        app_env="test",
        database_url=TEST_FEEDBACK_DATABASE_URL,
        rayucode_api_key="test-rayucode-key",
        rayucode_base_url="http://127.0.0.1:9/v1",
        rayucode_model="test-feedback-model",
        rayucode_timeout_seconds=5.0,
        rayucode_max_retries=0,
        telegram_bot_token="123456:test-token",
        kb_dir=str(KB_DIR),
        rag_mode="full_doc",
        show_sources=False,
        booking_staff_chat_id="",
        embedding_dimension=384,
        rag_history_turns=6,
    )


def _make_update_and_context(
    settings: Settings,
    rag_service: RagService,
    text: str,
) -> tuple[Any, Any, _FakeMessage, int, int]:
    user_id = 8_000_000_000_000_000 + secrets.randbelow(1_000_000_000)
    chat_id = user_id + 1
    message = _FakeMessage(chat_id, text)
    bot = _FakeBot()
    context = SimpleNamespace(
        bot=bot,
        application=SimpleNamespace(
            bot_data={
                "settings": settings,
                "rate_limiter": SlidingWindowRateLimiter(max_requests=5),
                "rag_service": rag_service,
                "booking_sessions": {},
            }
        ),
    )
    update = SimpleNamespace(
        effective_message=message,
        effective_user=SimpleNamespace(id=user_id, first_name="Dara", username="dara"),
        effective_chat=SimpleNamespace(id=chat_id, type="private"),
    )
    return update, context, message, user_id, chat_id


@pytest.mark.skipif(
    not TEST_FEEDBACK_DATABASE_URL,
    reason="TEST_FEEDBACK_DATABASE_URL is not set; skipping disposable Postgres regression",
)
async def test_d7_khmer_booking_telegram_handler_end_to_end() -> None:
    settings = _test_settings()
    pool = create_pool(settings)
    try:
        try:
            await open_pool(pool)
        except Exception as exc:
            pytest.skip(f"disposable Postgres unavailable: {exc}")
        if not await check_db_health(pool):
            pytest.skip("disposable Postgres unavailable")

        await run_migrations(pool, settings.embedding_dimension)
        repo = Repository(pool)

        docs = load_full_kb_documents(KB_DIR)
        assert [doc.source_path for doc in docs] == list(KB_FILENAMES)

        completions = _FakeCompletions([])
        llm = RayuCodeLLM(settings)
        await llm._client.close()
        llm._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        rag_service = RagService(
            repo=repo,
            embedder=None,
            llm=llm,
            settings=settings,
        )

        update, context, message, user_id, chat_id = _make_update_and_context(
            settings, rag_service, D7_QUESTION
        )
        await repo.reset_conversation(user_id, chat_id)

        await handle_text(update, context)

        # Normal Khmer D7 is answered deterministically from the approved KB,
        # without any model call or mocked model text.
        assert completions.calls == []

        kb_text = "\n\n".join(doc.content for doc in docs)
        for fact in REQUIRED_CURRENT_FACTS:
            assert fact in kb_text
        for label, pattern in REMOVED_LEGACY_FACTS:
            assert pattern.search(kb_text) is None, label

        # Telegram handler output: one short, valid, ordered, Khmer-only HTML reply.
        assert len(message.replies) == 1
        sent = message.replies[0]
        sent_text = sent["text"]
        assert sent["parse_mode"] == ParseMode.HTML
        assert ERROR_TEXT not in sent_text
        assert "**" not in sent_text
        assert telegram_text_length(sent_text) <= MAX_TELEGRAM_MESSAGE_LENGTH

        validator = _TelegramHTMLValidator()
        validator.feed(sent_text)
        validator.close()
        visible_text = validator.visible_text()
        assert visible_text == format_response_plain(COMPLETED_ANSWER)
        assert contains_khmer(visible_text)
        assert set(re.findall(r"[A-Za-z]+", visible_text)) == {
            "Deluxe",
            "reservation",
            "taraangkorhotel",
            "com",
        }
        ordered_markers = (
            "$180",
            "ថ្ងៃមកដល់",
            "ថ្ងៃចេញ",
            "ចំនួនភ្ញៀវ",
            "ឈ្មោះ",
            "reservation@taraangkorhotel.com",
        )
        positions = [visible_text.index(marker) for marker in ordered_markers]
        assert positions == sorted(positions)
        assert len(set(positions)) == len(positions)
        assert visible_text.count("reservation@taraangkorhotel.com") == 1
        assert "ថ្ងៃទី 10 ខែមករា" in visible_text

        conversation_id = await repo.get_or_create_active_conversation(user_id, chat_id)
        stored = await repo.get_recent_messages(conversation_id, limit=10)
        assert [item.role for item in stored] == ["user", "assistant"]
        assert stored[0].content == D7_QUESTION
        assert stored[1].content == COMPLETED_ANSWER
    finally:
        await close_pool(pool)


@pytest.mark.skipif(
    not TEST_FEEDBACK_DATABASE_URL,
    reason="TEST_FEEDBACK_DATABASE_URL is not set; skipping disposable Postgres regression",
)
async def test_out_of_route_khmer_question_retries_through_real_wrapper() -> None:
    settings = _test_settings()
    pool = create_pool(settings)
    try:
        try:
            await open_pool(pool)
        except Exception as exc:
            pytest.skip(f"disposable Postgres unavailable: {exc}")
        if not await check_db_health(pool):
            pytest.skip("disposable Postgres unavailable")

        await run_migrations(pool, settings.embedding_dimension)
        repo = Repository(pool)

        docs = load_full_kb_documents(KB_DIR)
        assert [doc.source_path for doc in docs] == list(KB_FILENAMES)

        completions = _FakeCompletions(
            [
                _completion(TORN_PARTIAL, "length", 3200),
                _completion(OUT_OF_ROUTE_COMPLETED, "stop", 240),
            ]
        )
        llm = RayuCodeLLM(settings)
        await llm._client.close()
        llm._client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        rag_service = RagService(
            repo=repo,
            embedder=None,
            llm=llm,
            settings=settings,
        )

        update, context, message, user_id, chat_id = _make_update_and_context(
            settings, rag_service, OUT_OF_ROUTE_KM_QUESTION
        )
        await repo.reset_conversation(user_id, chat_id)

        await handle_text(update, context)

        # SDK retry: the truncated first attempt is discarded; the clean retry is used.
        assert len(completions.calls) == 2
        first_call, retry_call = completions.calls
        assert first_call["model"] == "test-feedback-model"
        assert [first_call["max_tokens"], retry_call["max_tokens"]] == [
            ANSWER_MAX_TOKENS_KM,
            MAX_ANSWER_TOKENS,
        ]
        assert retry_call["messages"][:-1] == first_call["messages"]
        assert retry_call["messages"][-1] == {
            "role": "system",
            "content": _LENGTH_RETRY_PROMPT,
        }
        assert all("គេហទំព័រ" not in str(item) for item in retry_call["messages"])
        assert "DIRECT BOOKING REQUESTS" in first_call["messages"][0]["content"]

        # The real full-doc KB reached the model, and no removed legacy fact is in it.
        context_content = first_call["messages"][-1]["content"]
        assert context_content.startswith("<context>\n")
        assert context_content.endswith(
            f"\n</context>\n\nGuest question: {OUT_OF_ROUTE_KM_QUESTION}"
        )
        for doc in docs:
            assert doc.content.strip() in context_content
        assert "This README is a maintainer guide" not in context_content
        kb_text = "\n\n".join(doc.content for doc in docs)
        for fact in REQUIRED_CURRENT_FACTS:
            assert fact in kb_text
            assert fact in context_content
        for label, pattern in REMOVED_LEGACY_FACTS:
            assert pattern.search(kb_text) is None, label
            assert pattern.search(context_content) is None, label

        assert len(message.replies) == 1
        sent = message.replies[0]
        sent_text = sent["text"]
        assert sent["parse_mode"] == ParseMode.HTML
        assert ERROR_TEXT not in sent_text
        assert TORN_PARTIAL not in sent_text
        assert "គេហទំព័រ" not in sent_text
        assert "**" not in sent_text
        assert telegram_text_length(sent_text) <= MAX_TELEGRAM_MESSAGE_LENGTH

        validator = _TelegramHTMLValidator()
        validator.feed(sent_text)
        validator.close()
        visible_text = validator.visible_text()
        assert visible_text == format_response_plain(OUT_OF_ROUTE_COMPLETED)
        assert contains_khmer(visible_text)
        assert "6:00" in visible_text
        assert "10:00" in visible_text

        conversation_id = await repo.get_or_create_active_conversation(user_id, chat_id)
        stored = await repo.get_recent_messages(conversation_id, limit=10)
        assert [item.role for item in stored] == ["user", "assistant"]
        assert stored[0].content == OUT_OF_ROUTE_KM_QUESTION
        assert stored[1].content == OUT_OF_ROUTE_COMPLETED
        assert all(TORN_PARTIAL not in item.content for item in stored)
        assert all("គេហទំព័រ" not in item.content for item in stored)
    finally:
        await close_pool(pool)
