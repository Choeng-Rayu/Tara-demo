"""CLI: run the canonical English + Khmer acceptance questions against the live stack."""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import dataclass
from typing import Any

from app.config import get_settings
from app.db.migrations import run_migrations
from app.db.pool import close_pool, create_pool, open_pool
from app.db.repository import Repository
from app.logging_setup import configure_logging
from app.rag.embeddings import create_embedder, verify_embedding_compatibility
from app.rag.llm import RayuCodeLLM
from app.rag.service import RagService

CONTACT_TOKENS = (
    "reservation@taraangkorhotel.com",
    "966 661",
    "966 662",
    "@taraangkor",
)


@dataclass(frozen=True)
class EvalCase:
    """One acceptance question and the token groups a grounded answer must contain."""

    case_id: str
    language: str
    question: str
    groups: tuple[tuple[str, ...], ...]
    match_all: bool = True

    def matches(self, answer: str) -> bool:
        lowered = answer.lower()
        hits = [
            any(token.lower() in lowered for token in group) for group in self.groups
        ]
        return all(hits) if self.match_all else any(hits)


CASES: tuple[EvalCase, ...] = (
    EvalCase(
        "EN1",
        "EN",
        "How much is the Romantic Package in a Deluxe room?",
        (
            ("447",),
            ("3",),
            ("2 people", "two people", "2 guests", "two guests", "for 2"),
            ("tax", "vat"),
            ("service",),
        ),
    ),
    EvalCase(
        "EN2",
        "EN",
        "What time is breakfast?",
        (("6:00",), ("10:00",), ("tong tara",)),
    ),
    EvalCase(
        "EN3",
        "EN",
        "Is the temple pass included in the Winter Getaway Package?",
        (
            (
                "not included",
                "no",
                "excluded",
                "does not include",
            ),
        ),
        match_all=False,
    ),
    EvalCase(
        "EN4",
        "EN",
        "We are 2 adults and 2 children. Which package is best?",
        (("family holidays",), ("362",), ("492",)),
    ),
    EvalCase(
        "EN5",
        "EN",
        "My cooking class is tomorrow. Can I cancel it?",
        (("100%",), ("48",), ("writing", "written")),
    ),
    EvalCase(
        "EN6",
        "EN",
        "What time is check-in?",
        (("14:00", "2:00 pm", "2 pm", "2:00pm", "2pm"), ("12:00", "noon")),
    ),
    EvalCase(
        "EN7",
        "EN",
        "How much is a Deluxe room for one night?",
        (("180",), ("breakfast",), ("reservation", "reservations", "taraangkorhotel.com")),
    ),
    EvalCase(
        "EN8",
        "EN",
        "How much is a Studio Room?",
        (
            ("35",),
            ("45",),
            ("april", "apr"),
            ("september", "sep"),
            ("october", "oct"),
            ("march", "mar"),
        ),
    ),
    EvalCase(
        "EN9",
        "EN",
        "What time does Frangipani close?",
        (("23:00", "11:00 pm", "11 pm", "11:00pm", "11pm"), ("frangipani",)),
    ),
    EvalCase(
        "EN10",
        "EN",
        "Do you have a meeting room for 100 people?",
        (
            ("kbach khmer",),
            ("120",),
            ("theatre", "theater"),
            (
                "quote",
                "contact",
                "reservation",
                "reservations",
                "price",
                "email",
                "phone",
            ),
        ),
    ),
    EvalCase(
        "EN11",
        "EN",
        "Do you have a room tonight?",
        (("cannot", "can't", "can’t", "unable"), ("availab",), CONTACT_TOKENS),
    ),
    EvalCase(
        "KM1",
        "KM",
        "តើកញ្ចប់ Romantic Package សម្រាប់បន្ទប់ Deluxe មានតម្លៃប៉ុន្មាន?",
        (
            ("447",),
            ("3", "៣"),
            ("2 people", "2 guests", "2 នាក់", "២ នាក់"),
            ("tax", "ពន្ធ", "vat"),
            ("service", "សេវា"),
        ),
    ),
    EvalCase(
        "KM2",
        "KM",
        "តើអាហារពេលព្រឹកបម្រើនៅម៉ោងប៉ុន្មាន?",
        (
            ("6:00", "06:00", "៦:០០"),
            ("10:00", "១០:០០"),
            ("tong tara", "ទុងតារា", "ទុង តារា"),
        ),
    ),
    EvalCase(
        "KM3",
        "KM",
        "តើបន្ទប់ Studio មានតម្លៃប៉ុន្មានមួយយប់?",
        (
            ("35", "៣៥"),
            ("45", "៤៥"),
            ("មេសា", "april"),
            ("តុលា", "october"),
        ),
    ),
)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the RAG pipeline with the Tara Angkor Hotel test questions."
    )
    parser.add_argument(
        "--telegram-user-id",
        type=int,
        default=-100_000_001,
        help="Synthetic Telegram user id used for the evaluation conversations.",
    )
    parser.add_argument(
        "--telegram-chat-id",
        type=int,
        default=-100_000_001,
        help="Synthetic Telegram chat id used for the evaluation conversations.",
    )
    parser.add_argument(
        "--show-answers",
        action="store_true",
        help="Print each full answer below the results table.",
    )
    parser.add_argument(
        "--only",
        default="",
        help="Comma-separated case ids to run, e.g. EN1,KM2 (default: all).",
    )
    return parser.parse_args(argv)


def _select_cases(only: str) -> tuple[EvalCase, ...]:
    selected = {token.strip().upper() for token in only.split(",") if token.strip()}
    if not selected:
        return CASES
    return tuple(case for case in CASES if case.case_id.upper() in selected)


async def _close_quietly(resource: Any) -> None:
    for method_name in ("aclose", "close"):
        method = getattr(resource, method_name, None)
        if method is not None:
            result = method()
            if hasattr(result, "__await__"):
                await result
            return


async def _run(args: argparse.Namespace, settings: Any) -> int:
    cases = _select_cases(args.only)
    if not cases:
        print("No matching evaluation cases.", file=sys.stderr)
        return 2

    pool = create_pool(settings)
    await open_pool(pool)
    embedder: Any = None
    llm: Any = None
    try:
        await run_migrations(pool, settings.embedding_dimension)
        repo = Repository(pool)
        embedder = create_embedder(settings)
        await embedder.warmup()
        await verify_embedding_compatibility(repo, embedder)

        chunk_count = await repo.count_chunks()
        if chunk_count == 0:
            print(
                "The knowledge base is empty. Run `python -m scripts.ingest` first.",
                file=sys.stderr,
            )
            return 2

        llm = RayuCodeLLM(settings)
        rag = RagService(repo=repo, embedder=embedder, llm=llm, settings=settings)

        results: list[tuple[EvalCase, str, bool]] = []
        for case in cases:
            await rag.reset_chat(args.telegram_user_id, args.telegram_chat_id)
            reply = await rag.answer(
                args.telegram_user_id, args.telegram_chat_id, case.question
            )
            results.append((case, reply.answer, case.matches(reply.answer)))

        _print_table(results)
        if args.show_answers:
            for case, answer, passed in results:
                status = "PASS" if passed else "FAIL"
                print(f"\n[{case.case_id} {status}] {case.question}\n{answer}")

        passed_count = sum(1 for _, _, passed in results if passed)
        total = len(results)
        print(f"\n{passed_count}/{total} cases passed.")
        return 0 if passed_count == total else 1
    finally:
        if llm is not None:
            await _close_quietly(llm)
        if embedder is not None:
            await _close_quietly(embedder)
        await close_pool(pool)


def _print_table(results: list[tuple[EvalCase, str, bool]]) -> None:
    headers = ("Case", "Lang", "Result", "Question")
    rows = [
        (
            case.case_id,
            case.language,
            "PASS" if passed else "FAIL",
            case.question,
        )
        for case, _, passed in results
    ]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in rows))
        for index in range(len(headers))
    ]
    header_line = "  ".join(
        headers[index].ljust(widths[index]) for index in range(len(headers))
    )
    print(header_line)
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(row[index].ljust(widths[index]) for index in range(len(row))))


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = get_settings()
    configure_logging(settings.log_level)
    return asyncio.run(_run(args, settings))


if __name__ == "__main__":
    sys.exit(main())
