"""RAG orchestration: conversation memory, retrieval and grounded answers."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID

from app.rag.booking_quote import build_booking_reply
from app.rag.llm import IncompleteGenerationError
from app.rag.loaders import DocumentLoadError, load_directory

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_TURNS = 4
MAX_SOURCE_LABELS = 3
MAX_SOURCE_LABEL_CHARS = 60
RESERVATIONS_CONTACT = "reservation@taraangkorhotel.com"

_TITLE_DASH_RE = re.compile(r"\s+[—–-]\s+")

_EMPTY_KB_FALLBACK_EN = (
    "I'm sorry — our hotel information service is unavailable right now, so I cannot "
    "answer that reliably. Please contact our reservations team directly at {contact}; "
    "they will be happy to help."
)
_EMPTY_KB_FALLBACK_KM = (
    "សូមអភ័យទោស — ព័ត៌មានរបស់សណ្ឋាគារមិនទាន់អាចប្រើបាននៅពេលនេះទេ ដូច្នេះខ្ញុំមិនអាចឆ្លើយតប"
    "បានច្បាស់លាស់ឡើយ។ សូមទាក់ទងផ្នែកកក់បន្ទប់ដោយផ្ទាល់តាម {contact} ហើយពួកគេនឹងរីករាយជួយអ្នក។"
)
_NO_EVIDENCE_FALLBACK_EN = (
    "I'm sorry — I could not find that in the hotel's published information. Please "
    "contact our reservations team at {contact}; they will be happy to help."
)
_NO_EVIDENCE_FALLBACK_KM = (
    "សូមអភ័យទោស — ខ្ញុំមិនអាចរកឃើញព័ត៌មាននេះនៅក្នុងព័ត៌មានដែលសណ្ឋាគារបានផ្សាយទេ។ "
    "សូមទាក់ទងផ្នែកកក់បន្ទប់តាម {contact} ហើយពួកគេនឹងរីករាយជួយអ្នក។"
)
_GENERATION_FALLBACK_EN = (
    "I'm sorry — I could not finish a complete answer just now. Please try again in a "
    "moment. If you would like to book a room, email Reservations at {contact} with your "
    "arrival and departure dates, guest count and name."
)
_GENERATION_FALLBACK_KM = (
    "សូមអភ័យទោស — ខ្ញុំមិនអាចបង្កើតចម្លើយពេញលេញបាននៅពេលនេះទេ។ "
    "សូមសាកល្បងម្តងទៀតក្នុងពេលបន្តិច។ ប្រសិនបើអ្នកចង់កក់បន្ទប់ សូមផ្ញើថ្ងៃមកដល់ ថ្ងៃចេញ "
    "ចំនួនភ្ញៀវ និងឈ្មោះរបស់អ្នក ទៅផ្នែកកក់បន្ទប់តាមអ៊ីមែល {contact}។"
)


def contains_khmer(text: str) -> bool:
    """Return ``True`` when ``text`` contains Khmer script characters."""
    return any("\u1780" <= char <= "\u17ff" for char in text)


_FULL_KB_CACHE: dict[Path, tuple[tuple[tuple[str, int, int], ...], list[SimpleNamespace]]] = {}


def load_full_kb_documents(kb_dir: str | Path) -> list[SimpleNamespace]:
    """Return the whole guest-facing KB as answer-context documents.

    Cached per directory and invalidated whenever a file's name, mtime or size
    changes, so knowledge base edits reload on the next question.
    """
    target_dir = Path(kb_dir)
    if not target_dir.is_dir():
        return []

    resolved = target_dir.resolve()
    signature: list[tuple[str, int, int]] = []
    for path in sorted(resolved.rglob("*")):
        if not path.is_file():
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        signature.append((path.as_posix(), stat.st_mtime_ns, stat.st_size))

    signature_key = tuple(signature)
    cached = _FULL_KB_CACHE.get(resolved)
    if cached is not None and cached[0] == signature_key:
        return list(cached[1])

    try:
        loaded_documents = load_directory(target_dir, skip_readme=True, strict=True)
    except DocumentLoadError:
        logger.warning(
            "Knowledge base in %s contains an unreadable or empty supported file; "
            "refusing to serve a partial knowledge base.",
            target_dir,
            exc_info=True,
        )
        return []

    documents = [
        SimpleNamespace(
            id=None,
            source_path=document.source_path,
            title=document.title,
            section_path="",
            content=document.text,
        )
        for document in loaded_documents
    ]
    _FULL_KB_CACHE[resolved] = (signature_key, documents)
    return list(documents)


@dataclass
class RagReply:
    """One assistant reply plus the knowledge base evidence behind it."""

    answer: str
    sources: list[str] = field(default_factory=list)
    chunk_ids: list[UUID] = field(default_factory=list)
    kb_empty: bool = False


class RagService:
    """Coordinates conversation state, retrieval and answer generation."""

    def __init__(self, repo: Any, embedder: Any, llm: Any, settings: Any) -> None:
        self.repo = repo
        self.embedder = embedder
        self.llm = llm
        self.settings = settings

    async def reset_chat(self, telegram_user_id: int, telegram_chat_id: int) -> None:
        """Forget the conversation history for one Telegram user/chat pair."""
        await self.repo.reset_conversation(telegram_user_id, telegram_chat_id)

    async def answer(
        self,
        telegram_user_id: int,
        telegram_chat_id: int,
        user_text: str,
    ) -> RagReply:
        """Answer a guest message, grounded in retrieved knowledge base chunks."""
        user_text = user_text.strip()
        conversation = await self.repo.get_or_create_active_conversation(
            telegram_user_id, telegram_chat_id
        )
        conversation_id = getattr(conversation, "id", conversation)
        history_limit = int(getattr(self.settings, "rag_history_turns", DEFAULT_HISTORY_TURNS)) * 2
        history = await self.repo.get_recent_messages(conversation_id, limit=history_limit)

        rag_mode = str(getattr(self.settings, "rag_mode", "hybrid") or "hybrid").strip().lower()
        if rag_mode == "full_doc":
            kb_dir = getattr(self.settings, "kb_dir", "data/knowledge_base")
            full_docs = load_full_kb_documents(kb_dir)
            if not full_docs:
                logger.warning(
                    "full_doc mode has no loadable knowledge base documents in %s; "
                    "returning unavailable fallback without hybrid retrieval.",
                    kb_dir,
                )
                answer_text = self._empty_kb_fallback(user_text)
                await self._persist_turn(conversation_id, user_text, answer_text, [])
                return RagReply(answer=answer_text, sources=[], chunk_ids=[], kb_empty=True)

            booking_text = build_booking_reply(user_text, full_docs)
            if booking_text is not None:
                await self._persist_turn(conversation_id, user_text, booking_text, [])
                return RagReply(
                    answer=booking_text,
                    sources=_dedupe_sources(full_docs),
                    chunk_ids=[],
                    kb_empty=False,
                )
            answer_text = await self._generate_answer(user_text, full_docs, history)
            await self._persist_turn(conversation_id, user_text, answer_text, [])
            return RagReply(
                answer=answer_text,
                sources=_dedupe_sources(full_docs),
                chunk_ids=[],
                kb_empty=False,
            )

        if await self.repo.count_chunks() == 0:
            answer_text = self._empty_kb_fallback(user_text)
            await self._persist_turn(conversation_id, user_text, answer_text, [])
            return RagReply(answer=answer_text, sources=[], chunk_ids=[], kb_empty=True)

        search_query = await self.llm.rewrite_query(user_text, history)
        query_vector = await self.embedder.embed_query(search_query)
        chunks = await self.repo.hybrid_search(
            search_query,
            query_vector,
            top_k=self.settings.rag_top_k,
            min_vector_score=self.settings.rag_min_score,
        )
        if not chunks:
            logger.info(
                "Hybrid retrieval returned no chunks for the guest question; "
                "returning localized no-evidence fallback without calling the model."
            )
            answer_text = self._no_evidence_fallback(user_text)
            await self._persist_turn(conversation_id, user_text, answer_text, [])
            return RagReply(answer=answer_text, sources=[], chunk_ids=[], kb_empty=False)

        answer_text = await self._generate_answer(user_text, chunks, history)

        chunk_ids = [chunk.id for chunk in chunks]
        await self._persist_turn(conversation_id, user_text, answer_text, chunk_ids)
        return RagReply(
            answer=answer_text,
            sources=_dedupe_sources(chunks),
            chunk_ids=chunk_ids,
            kb_empty=False,
        )

    def _empty_kb_fallback(self, user_text: str) -> str:
        template = _EMPTY_KB_FALLBACK_KM if contains_khmer(user_text) else _EMPTY_KB_FALLBACK_EN
        return template.format(contact=RESERVATIONS_CONTACT)

    def _no_evidence_fallback(self, user_text: str) -> str:
        template = (
            _NO_EVIDENCE_FALLBACK_KM if contains_khmer(user_text) else _NO_EVIDENCE_FALLBACK_EN
        )
        return template.format(contact=RESERVATIONS_CONTACT)

    async def _generate_answer(
        self,
        user_text: str,
        chunks: list[Any],
        history: list[Any],
    ) -> str:
        try:
            return await self.llm.generate_answer(user_text, chunks, history)
        except IncompleteGenerationError as exc:
            logger.warning(
                "Answer generation incomplete (finish_reason=%s, attempts=%s); "
                "using localized fallback without returning partial output.",
                exc.finish_reason,
                exc.attempts,
            )
            return self._generation_fallback(user_text)

    def _generation_fallback(self, user_text: str) -> str:
        template = (
            _GENERATION_FALLBACK_KM if contains_khmer(user_text) else _GENERATION_FALLBACK_EN
        )
        return template.format(contact=RESERVATIONS_CONTACT)

    async def _persist_turn(
        self,
        conversation_id: Any,
        user_text: str,
        answer_text: str,
        chunk_ids: list[UUID],
    ) -> None:
        await self.repo.add_message(
            conversation_id=conversation_id,
            role="user",
            content=user_text,
        )
        await self.repo.add_message(
            conversation_id=conversation_id,
            role="assistant",
            content=answer_text,
            retrieved_chunk_ids=chunk_ids,
        )


def _dedupe_sources(chunks: list[Any]) -> list[str]:
    """Return up to three unique, order-preserving short source labels."""
    sources: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        label = _source_label(chunk)
        if label and label not in seen:
            seen.add(label)
            sources.append(label)
            if len(sources) >= MAX_SOURCE_LABELS:
                break
    return sources


def _source_label(chunk: Any) -> str:
    """Return a short source label that never repeats the document title."""
    title = _clean_text(getattr(chunk, "title", ""))
    section = _clean_text(getattr(chunk, "section_path", ""))
    topic = _title_topic(title)

    segments = [segment.strip() for segment in section.split(">") if segment.strip()]
    while segments and segments[0] in {title, topic}:
        segments.pop(0)

    if segments:
        label = segments[-1]
    elif topic:
        label = topic
    else:
        label = _clean_text(getattr(chunk, "source_path", ""))

    if len(label) > MAX_SOURCE_LABEL_CHARS:
        label = label[: MAX_SOURCE_LABEL_CHARS - 1].rstrip() + "…"
    return label


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").split())


def _title_topic(title: str) -> str:
    """Return the concise topic part of a title such as ``Hotel — Topic``."""
    if not title:
        return ""
    parts = [part.strip() for part in _TITLE_DASH_RE.split(title) if part.strip()]
    return parts[-1] if parts else title
