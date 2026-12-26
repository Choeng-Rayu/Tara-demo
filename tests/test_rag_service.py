"""Tests for RagService orchestration with mocked repo, embedder and LLM."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

from app.rag.llm import _SYSTEM_PROMPT_TEMPLATE
from app.rag.service import (
    MAX_SOURCE_LABELS,
    RagReply,
    RagService,
    _dedupe_sources,
    _source_label,
    contains_khmer,
    load_full_kb_documents,
)

KB_DIR = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"

CONTACT = "reservation@taraangkorhotel.com or +855 63 966 661"


@dataclass
class _Chunk:
    id: UUID
    title: str
    section_path: str | None = None
    content: str = "chunk text"
    source_path: str = "03_packages.md"


@dataclass
class _FakeRepo:
    chunk_count: int = 1
    chunks: list[_Chunk] = field(default_factory=list)
    history: list[Any] = field(default_factory=list)
    conversation_id: Any = 7
    message_calls: list[dict[str, Any]] = field(default_factory=list)
    history_calls: list[dict[str, Any]] = field(default_factory=list)
    search_calls: list[dict[str, Any]] = field(default_factory=list)
    reset_calls: list[tuple[int, int]] = field(default_factory=list)

    async def reset_conversation(self, telegram_user_id: int, telegram_chat_id: int) -> None:
        self.reset_calls.append((telegram_user_id, telegram_chat_id))

    async def get_or_create_active_conversation(
        self, telegram_user_id: int, telegram_chat_id: int
    ) -> Any:
        return SimpleNamespace(id=self.conversation_id)

    async def get_recent_messages(self, conversation_id: Any, *, limit: int = 10) -> list[Any]:
        self.history_calls.append({"conversation_id": conversation_id, "limit": limit})
        return list(self.history)

    async def count_chunks(self) -> int:
        return self.chunk_count

    async def hybrid_search(
        self,
        query: str,
        embedding: list[float],
        *,
        top_k: int,
        min_vector_score: float,
    ) -> list[_Chunk]:
        self.search_calls.append(
            {
                "query": query,
                "embedding": embedding,
                "top_k": top_k,
                "min_vector_score": min_vector_score,
            }
        )
        return list(self.chunks)

    async def add_message(
        self,
        *,
        conversation_id: Any,
        role: str,
        content: str,
        retrieved_chunk_ids: list[UUID] | None = None,
    ) -> None:
        self.message_calls.append(
            {
                "conversation_id": conversation_id,
                "role": role,
                "content": content,
                "retrieved_chunk_ids": retrieved_chunk_ids,
            }
        )


@dataclass
class _FakeEmbedder:
    vector: list[float] = field(default_factory=lambda: [0.5, 0.25])
    queries: list[str] = field(default_factory=list)

    async def embed_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return list(self.vector)


@dataclass
class _FakeLLM:
    rewritten: str = "rewritten standalone query"
    answer: str = "Breakfast is 6:00-10:00 at Tong Tara Restaurant."
    rewrite_calls: list[dict[str, Any]] = field(default_factory=list)
    answer_calls: list[dict[str, Any]] = field(default_factory=list)

    async def rewrite_query(self, question: str, history: list[Any]) -> str:
        self.rewrite_calls.append({"question": question, "history": list(history)})
        return self.rewritten

    async def generate_answer(
        self, question: str, chunks: list[Any], history: list[Any]
    ) -> str:
        self.answer_calls.append(
            {"question": question, "chunks": list(chunks), "history": list(history)}
        )
        return self.answer


def _settings(**overrides: Any) -> SimpleNamespace:
    return SimpleNamespace(
        rag_history_turns=4,
        rag_top_k=6,
        rag_min_score=0.25,
        hotel_contact_fallback=CONTACT,
        **overrides,
    )


def _service(
    repo: _FakeRepo,
    embedder: _FakeEmbedder | None = None,
    llm: _FakeLLM | None = None,
    settings: SimpleNamespace | None = None,
) -> tuple[RagService, _FakeEmbedder, _FakeLLM]:
    embedder = embedder or _FakeEmbedder()
    llm = llm or _FakeLLM()
    settings = settings or _settings()
    service = RagService(repo=repo, embedder=embedder, llm=llm, settings=settings)
    return service, embedder, llm


def test_contains_khmer_detects_khmer_script() -> None:
    assert contains_khmer("តើអាហារពេលព្រឹកចាប់ផ្តើមម៉ោងប៉ុន្មាន?") is True
    assert contains_khmer("What time is breakfast?") is False
    assert contains_khmer("") is False
    assert contains_khmer("Breakfast starts at 6:00 — អាហារពេលព្រឹក") is True


async def test_reset_chat_delegates_to_repository() -> None:
    repo = _FakeRepo()
    service, _, _ = _service(repo)

    await service.reset_chat(11, 22)

    assert repo.reset_calls == [(11, 22)]


async def test_empty_kb_returns_english_fallback_and_persists_turns() -> None:
    repo = _FakeRepo(chunk_count=0)
    service, embedder, llm = _service(repo)

    reply = await service.answer(1, 2, "What time is breakfast?")

    assert isinstance(reply, RagReply)
    assert reply.kb_empty is True
    assert reply.sources == []
    assert reply.chunk_ids == []
    assert CONTACT in reply.answer
    assert not contains_khmer(reply.answer)
    assert llm.rewrite_calls == []
    assert llm.answer_calls == []
    assert embedder.queries == []
    assert repo.search_calls == []
    assert [call["role"] for call in repo.message_calls] == ["user", "assistant"]
    assert repo.message_calls[0]["content"] == "What time is breakfast?"
    assert repo.message_calls[1]["retrieved_chunk_ids"] == []
    assert repo.message_calls[1]["content"] == reply.answer


async def test_empty_kb_returns_khmer_fallback_for_khmer_question() -> None:
    repo = _FakeRepo(chunk_count=0)
    service, _, llm = _service(repo)

    reply = await service.answer(1, 2, "តើអាហារពេលព្រឹកចាប់ផ្តើមម៉ោងប៉ុន្មាន?")

    assert reply.kb_empty is True
    assert contains_khmer(reply.answer)
    assert CONTACT in reply.answer
    assert llm.rewrite_calls == []
    assert [call["role"] for call in repo.message_calls] == ["user", "assistant"]


async def test_follow_up_query_rewrite_drives_retrieval_and_answer() -> None:
    chunk = _Chunk(
        id=uuid4(), title="Tara Angkor Hotel — Dining", section_path="Dining > Tong Tara"
    )
    repo = _FakeRepo(chunks=[chunk], history=[SimpleNamespace(role="user", content="hi")])
    llm = _FakeLLM(rewritten="What time is breakfast at Tong Tara Restaurant?")
    service, embedder, _ = _service(repo, llm=llm)

    reply = await service.answer(10, 20, "And what time is that?")

    assert repo.history_calls == [{"conversation_id": 7, "limit": 8}]
    assert llm.rewrite_calls == [
        {"question": "And what time is that?", "history": repo.history}
    ]
    assert embedder.queries == ["What time is breakfast at Tong Tara Restaurant?"]
    assert repo.search_calls == [
        {
            "query": "What time is breakfast at Tong Tara Restaurant?",
            "embedding": [0.5, 0.25],
            "top_k": 6,
            "min_vector_score": 0.25,
        }
    ]
    assert llm.answer_calls == [
        {"question": "And what time is that?", "chunks": [chunk], "history": repo.history}
    ]
    assert reply.answer == llm.answer
    assert reply.kb_empty is False


async def test_sources_are_deduplicated_and_grounded_in_chunks() -> None:
    first_id = uuid4()
    second_id = uuid4()
    third_id = uuid4()
    repo = _FakeRepo(
        chunks=[
            _Chunk(
                id=first_id,
                title="Tara Angkor Hotel — Packages",
                section_path="Packages > Romantic Package",
            ),
            _Chunk(
                id=second_id,
                title="Tara Angkor Hotel — Packages",
                section_path="Packages > Romantic Package",
            ),
            _Chunk(
                id=third_id, title="Tara Angkor Hotel — Dining", section_path="Dining > Tong Tara"
            ),
        ]
    )
    service, _, _ = _service(repo)

    reply = await service.answer(1, 2, "How much is the Romantic Package?")

    assert reply.sources == ["Romantic Package", "Tong Tara"]
    assert reply.chunk_ids == [first_id, second_id, third_id]


async def test_title_without_section_uses_title_only_source_label() -> None:
    chunk = _Chunk(id=uuid4(), title="Tara Angkor Hotel — Overview", section_path=None)
    repo = _FakeRepo(chunks=[chunk])
    service, _, _ = _service(repo)

    reply = await service.answer(1, 2, "Where is the hotel?")

    assert reply.sources == ["Overview"]


def test_source_label_strips_duplicate_title_prefix() -> None:
    chunk = _Chunk(
        id=uuid4(),
        title="Tara Angkor Hotel — Rooms and Suites",
        section_path="Tara Angkor Hotel — Rooms and Suites > Deluxe Room",
    )

    label = _source_label(chunk)

    assert label == "Deluxe Room"
    assert "Tara Angkor Hotel" not in label
    assert "Rooms and Suites >" not in label


def test_source_label_falls_back_to_title_topic_when_section_repeats_title() -> None:
    chunk = _Chunk(
        id=uuid4(),
        title="Tara Angkor Hotel — Rooms and Suites",
        section_path="Tara Angkor Hotel — Rooms and Suites",
    )

    assert _source_label(chunk) == "Rooms and Suites"


def test_dedupe_sources_caps_labels_at_three() -> None:
    titles = ("Rooms and Suites", "Packages", "Dining and Bars", "Experiences and Events")
    chunks = [
        _Chunk(
            id=uuid4(),
            title=f"Tara Angkor Hotel — {name}",
            section_path=f"Tara Angkor Hotel — {name}",
        )
        for name in titles
    ]

    sources = _dedupe_sources(chunks)

    assert len(sources) == MAX_SOURCE_LABELS == 3
    assert sources == ["Rooms and Suites", "Packages", "Dining and Bars"]


def test_system_prompt_requires_strict_scope_guard_and_warm_support_tone() -> None:
    prompt = _SYSTEM_PROMPT_TEMPLATE.lower()

    assert "strict scope guard" in prompt
    assert "off-topic" in prompt
    assert "do not answer it" in prompt
    assert "never" in prompt and "compute math" in prompt
    assert "customer support" in prompt
    assert "warm" in prompt
    assert "**bold labels**" in prompt
    assert "{contact}" in prompt
    assert "10% vat" in prompt
    assert "5% service charge" in prompt
    assert "family holidays" in prompt
    assert "published prices can change without notice" in prompt
    assert "reservations confirm" in prompt
    assert "check-in is from 14:00" in prompt
    assert "check-out is by 12:00 noon" in prompt
    assert "meeting room" in prompt
    assert "do not invent or estimate unlisted capacities" in prompt
    assert "quote" in prompt


def test_system_prompt_requires_direct_grounded_answers_and_safe_contacts() -> None:
    prompt = _SYSTEM_PROMPT_TEMPLATE.lower()

    assert "answer directly and completely" in prompt
    assert "never say a" in prompt and "fact is unpublished" in prompt
    assert "never guess or invent details not in <context>" in prompt
    assert "standard check-in or check-out times" not in prompt
    assert "unpublished check-in" not in prompt
    assert "@taraangkor" in prompt
    assert "@taraangkorchannel" in prompt
    assert "t.me/taraangkorchannel" in prompt
    assert "non-working or internal handles" in prompt


def test_eval_cases_cover_part_two_question_set() -> None:
    import importlib.util
    import sys

    script_path = Path(__file__).resolve().parents[1] / "scripts" / "eval_rag.py"
    spec = importlib.util.spec_from_file_location("eval_rag_for_test", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    cases = module.CASES

    case_ids = [case.case_id for case in cases]
    assert len(cases) == 14
    assert case_ids == [f"EN{index}" for index in range(1, 12)] + [
        f"KM{index}" for index in range(1, 4)
    ]


async def test_answer_persists_user_and_assistant_messages_with_retrieved_chunk_ids() -> None:
    chunk_ids = [uuid4(), uuid4()]
    repo = _FakeRepo(
        chunks=[
            _Chunk(id=chunk_ids[0], title="Tara Angkor Hotel — Dining", section_path="Dining"),
            _Chunk(id=chunk_ids[1], title="Tara Angkor Hotel — Dining", section_path="Dining"),
        ],
        conversation_id="conv-42",
    )
    service, _, llm = _service(repo)

    reply = await service.answer(5, 6, "What time is breakfast?")

    assert reply.chunk_ids == chunk_ids
    assert repo.message_calls == [
        {
            "conversation_id": "conv-42",
            "role": "user",
            "content": "What time is breakfast?",
            "retrieved_chunk_ids": None,
        },
        {
            "conversation_id": "conv-42",
            "role": "assistant",
            "content": llm.answer,
            "retrieved_chunk_ids": chunk_ids,
        },
    ]


def test_load_full_kb_documents_loads_guest_facing_files_only() -> None:
    documents = load_full_kb_documents(KB_DIR)

    source_paths = [document.source_path for document in documents]
    assert len(documents) == 6
    assert all(Path(path).name[:2] in {f"0{i}" for i in range(1, 7)} for path in source_paths)
    assert all(path.endswith(".md") for path in source_paths)
    assert not any("readme" in path.lower() for path in source_paths)
    assert not any("internal_team_notes" in path.lower() for path in source_paths)

    combined = "\n".join(document.content for document in documents)
    assert "6:00 to 10:00" in combined
    assert "$447" in combined

    first = documents[0]
    assert first.id is None
    assert first.section_path == ""
    assert first.title
    assert first.content


async def test_full_doc_mode_skips_retrieval_and_sends_all_documents() -> None:
    repo = _FakeRepo(chunk_count=0, history=[SimpleNamespace(role="user", content="hi")])
    service, embedder, llm = _service(
        repo, settings=_settings(rag_mode="full_doc", kb_dir=str(KB_DIR))
    )

    reply = await service.answer(3, 4, "What time is breakfast?")

    assert reply.answer == llm.answer
    assert reply.kb_empty is False
    assert reply.chunk_ids == []
    assert reply.sources
    assert llm.rewrite_calls == []
    assert embedder.queries == []
    assert repo.search_calls == []
    assert len(llm.answer_calls) == 1
    assert llm.answer_calls[0]["question"] == "What time is breakfast?"
    assert llm.answer_calls[0]["history"] == repo.history
    assert len(llm.answer_calls[0]["chunks"]) == 6
    assert [call["role"] for call in repo.message_calls] == ["user", "assistant"]
    assert repo.message_calls[0]["retrieved_chunk_ids"] is None
    assert repo.message_calls[1]["retrieved_chunk_ids"] == []
    assert repo.message_calls[1]["content"] == reply.answer


async def test_hybrid_mode_still_runs_retrieval_path() -> None:
    chunk = _Chunk(
        id=uuid4(), title="Tara Angkor Hotel — Dining", section_path="Dining > Tong Tara"
    )
    repo = _FakeRepo(chunks=[chunk])
    service, embedder, llm = _service(
        repo, settings=_settings(rag_mode="hybrid", kb_dir=str(KB_DIR))
    )

    reply = await service.answer(3, 4, "What time is breakfast?")

    assert llm.rewrite_calls
    assert embedder.queries
    assert repo.search_calls
    assert len(llm.answer_calls) == 1
    assert llm.answer_calls[0]["chunks"] == [chunk]
    assert reply.chunk_ids == [chunk.id]
    assert reply.kb_empty is False
