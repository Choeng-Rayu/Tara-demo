"""RAG orchestration: conversation memory, retrieval and grounded answers."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_TURNS = 4

_EMPTY_KB_FALLBACK_EN = (
    "I'm sorry — our hotel information service is unavailable right now, so I cannot "
    "answer that reliably. Please contact our reservations team directly at {contact}; "
    "they will be happy to help."
)
_EMPTY_KB_FALLBACK_KM = (
    "សូមអភ័យទោស — ព័ត៌មានរបស់សណ្ឋាគារមិនទាន់អាចប្រើបាននៅពេលនេះទេ ដូច្នេះខ្ញុំមិនអាចឆ្លើយតប"
    "បានច្បាស់លាស់ឡើយ។ សូមទាក់ទងផ្នែកកក់បន្ទប់ដោយផ្ទាល់តាម {contact} ហើយពួកគេនឹងរីករាយជួយអ្នក។"
)


def contains_khmer(text: str) -> bool:
    """Return ``True`` when ``text`` contains Khmer script characters."""
    return any("\u1780" <= char <= "\u17ff" for char in text)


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
        answer_text = await self.llm.generate_answer(user_text, chunks, history)

        chunk_ids = [chunk.id for chunk in chunks]
        await self._persist_turn(conversation_id, user_text, answer_text, chunk_ids)
        return RagReply(
            answer=answer_text,
            sources=_dedupe_sources(chunks),
            chunk_ids=chunk_ids,
            kb_empty=False,
        )

    def _empty_kb_fallback(self, user_text: str) -> str:
        contact = (
            getattr(self.settings, "hotel_contact_fallback", "")
            or "reservation@taraangkorhotel.com"
        )
        template = _EMPTY_KB_FALLBACK_KM if contains_khmer(user_text) else _EMPTY_KB_FALLBACK_EN
        return template.format(contact=contact)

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
    """Return unique, order-preserving source labels for the retrieved chunks."""
    sources: list[str] = []
    seen: set[str] = set()
    for chunk in chunks:
        label = _source_label(chunk)
        if label and label not in seen:
            seen.add(label)
            sources.append(label)
    return sources


def _source_label(chunk: Any) -> str:
    title = str(getattr(chunk, "title", "") or "").strip()
    section = str(getattr(chunk, "section_path", "") or "").strip()
    if title and section:
        return f"{title} — {section}"
    if title:
        return title
    return str(getattr(chunk, "source_path", "") or "").strip()
