"""Hygiene tests for the guest-facing knowledge base.

Everything in ``data/knowledge_base/`` is chunked, embedded and retrieved by the
RAG bot, so any text that survives here can reach a guest. These tests fail if
internal team notes, internal Telegram handles, or facts the hotel has corrected
are written back into the knowledge base.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
KB_DIR = PROJECT_ROOT / "data" / "knowledge_base"
INTERNAL_NOTES = PROJECT_ROOT / "docs" / "INTERNAL_TEAM_NOTES.md"

REQUIRED_KB_FILES = (
    "01_overview_location_contact.md",
    "02_rooms_and_suites.md",
    "03_packages.md",
    "04_dining_and_bars.md",
    "05_spa_wellness_pool.md",
    "06_experiences_and_events.md",
)

# Strings that must never appear anywhere in the knowledge base, with the reason.
FORBIDDEN_TEXT = {
    "old room count 206": re.compile(r"\b206\b"),
    "old room breakdown 179 Superior": re.compile(r"\b179\s+Superior", re.IGNORECASE),
    "old airport transfer time 15 minutes": re.compile(r"\b15\s*min", re.IGNORECASE),
    "Telegram deep link t.me/": re.compile(r"t\.me/", re.IGNORECASE),
    "internal reservations handle RSVMTara": re.compile(r"RSVMTara", re.IGNORECASE),
    "internal channel handle taraangkorchannel": re.compile(r"taraangkorchannel", re.IGNORECASE),
    "internal notes marker Part 2": re.compile(r"Part\s*2\b", re.IGNORECASE),
    "unconfirmed cooking class discount 30%": re.compile(r"\b30\s*%"),
    "Frangipani closing time 11:00 pm": re.compile(r"\b11[:.]00\s*p\.?\s*m\b", re.IGNORECASE),
}

# Opening hours that belong to other outlets and must not be attached to Frangipani.
LATE_CLOSING = re.compile(r"\b23:00\b|\b11[:.]00\s*p\.?\s*m\b", re.IGNORECASE)
# Any closing time at all is wrong for the gym; the website publishes opening only.
GYM_CLOSING = re.compile(
    r"\b(?:21:00|22:00|23:00|9:00\s*p\.?\s*m|10:00\s*p\.?\s*m|11:00\s*p\.?\s*m)\b",
    re.IGNORECASE,
)
# Cooking class has no spa discount in the published KB (sources conflict 30% vs 20%).
# The check is targeted at a spa/massage/treatment discount so the published package
# inclusion "20% off food and drinks at hotel outlets" is not flagged by mistake.
COOKING_DISCOUNT = re.compile(
    r"\b(?:20|30)\s*%[^.\n]{0,60}\b(?:spa|massages?|treatments?)\b|\bspa\s+discount\b",
    re.IGNORECASE,
)


def _kb_documents() -> list[Path]:
    """Every markdown/txt file under data/knowledge_base/, including subfolders."""
    if not KB_DIR.is_dir():
        return []
    return sorted(
        path
        for path in KB_DIR.rglob("*")
        if path.is_file() and path.suffix.lower() in {".md", ".txt"}
    )


def _sections(text: str) -> list[tuple[str, str]]:
    """Split markdown into ``(heading, block)`` pairs at every heading line.

    ``block`` contains the heading line and the text up to the next heading, so
    section-scoped rules (for example "no late closing time near Frangipani") can
    be checked without matching a neighbouring outlet's hours.
    """
    sections: list[tuple[str, str]] = []
    heading = ""
    lines: list[str] = []
    for line in text.splitlines():
        if re.match(r"^\s{0,3}#{1,6}\s", line):
            if lines:
                sections.append((heading, "\n".join(lines)))
            heading = line.strip()
            lines = [line]
        else:
            lines.append(line)
    if lines:
        sections.append((heading, "\n".join(lines)))
    return sections


def test_knowledge_base_contains_documents() -> None:
    documents = _kb_documents()
    assert documents, f"no markdown or txt files found in {KB_DIR}"


@pytest.mark.parametrize("label", sorted(FORBIDDEN_TEXT))
def test_forbidden_text_is_absent_from_knowledge_base(label: str) -> None:
    pattern = FORBIDDEN_TEXT[label]
    offenders = []
    for path in _kb_documents():
        match = pattern.search(path.read_text(encoding="utf-8"))
        if match:
            offenders.append(f"{path.name}: {match.group(0)!r}")
    assert not offenders, f"forbidden content ({label}) found in knowledge base: {offenders}"


@pytest.mark.parametrize("filename", REQUIRED_KB_FILES)
def test_required_knowledge_base_file_exists_and_is_non_empty(filename: str) -> None:
    path = KB_DIR / filename
    assert path.is_file(), f"missing required knowledge base file: {path}"
    text = path.read_text(encoding="utf-8").strip()
    assert text, f"{path.name} is empty"
    assert len(text) > 100, f"{path.name} is suspiciously short ({len(text)} characters)"
    assert text.startswith("# "), f"{path.name} must start with a top-level heading"


@pytest.mark.parametrize("filename", REQUIRED_KB_FILES)
def test_knowledge_base_file_has_section_headings(filename: str) -> None:
    """The chunker stores heading breadcrumbs, so each file needs section headings."""
    text = (KB_DIR / filename).read_text(encoding="utf-8")
    assert re.search(r"^##\s+\S", text, re.MULTILINE), f"{filename} has no '## Section' headings"


def test_internal_team_notes_exist_outside_knowledge_base() -> None:
    assert INTERNAL_NOTES.is_file(), f"missing internal team notes: {INTERNAL_NOTES}"
    assert KB_DIR not in INTERNAL_NOTES.parents, "internal notes must live outside the KB"
    assert INTERNAL_NOTES.read_text(encoding="utf-8").strip(), "internal team notes are empty"


def test_knowledge_base_contains_no_internal_notes_files() -> None:
    names = {path.name.lower() for path in _kb_documents()}
    leaks = [
        name
        for name in names
        if "internal" in name or "team_note" in name or "part_2" in name
    ]
    assert not leaks, f"internal note files must not live in the knowledge base: {leaks}"


def test_frangipani_opening_hours_do_not_conflict() -> None:
    for path in _kb_documents():
        for heading, block in _sections(path.read_text(encoding="utf-8")):
            if re.search(r"Frangipani", block, re.IGNORECASE):
                assert not LATE_CLOSING.search(block), (
                    f"{path.name} -> {heading}: Frangipani must close at 22:00, not a late hour"
                )


def test_frangipani_states_published_hours() -> None:
    text = (KB_DIR / "04_dining_and_bars.md").read_text(encoding="utf-8")
    assert "10:00 to 22:00" in text
    assert "Frangipani" in text


def test_gym_sections_do_not_state_a_closing_time() -> None:
    for path in _kb_documents():
        for heading, block in _sections(path.read_text(encoding="utf-8")):
            if re.search(r"gym|fitness", heading + "\n" + block, re.IGNORECASE):
                assert not GYM_CLOSING.search(block), (
                    f"{path.name} -> {heading}: gym opening is published, closing time is not"
                )


def test_gym_states_published_opening_time() -> None:
    text = (KB_DIR / "05_spa_wellness_pool.md").read_text(encoding="utf-8")
    assert "opens daily at 8:00" in text


def test_cooking_class_sections_have_no_unconfirmed_discount() -> None:
    for path in _kb_documents():
        for heading, block in _sections(path.read_text(encoding="utf-8")):
            if re.search(r"cooking", heading + "\n" + block, re.IGNORECASE):
                assert not COOKING_DISCOUNT.search(block), (
                    f"{path.name} -> {heading}: cooking class has no published spa discount"
                )


def test_cooking_class_asks_guests_to_confirm_price() -> None:
    text = (KB_DIR / "06_experiences_and_events.md").read_text(encoding="utf-8")
    assert "confirm the final price" in text.lower()


def test_overview_states_authoritative_room_count_and_airport_time() -> None:
    text = (KB_DIR / "01_overview_location_contact.md").read_text(encoding="utf-8")
    assert "213 rooms and suites" in text
    assert "45 minutes by car" in text


def test_rooms_file_states_authoritative_room_count() -> None:
    text = (KB_DIR / "02_rooms_and_suites.md").read_text(encoding="utf-8")
    assert "213 rooms and suites" in text


@pytest.mark.parametrize(
    ("label", "bad_text"),
    [
        ("old room count 206", "The hotel has 206 rooms."),
        ("old room breakdown 179 Superior", "179 Superior rooms"),
        ("old airport transfer time 15 minutes", "The airport is 15 minutes away."),
        ("Telegram deep link t.me/", "See t.me/TaraAngkorHotel"),
        ("internal reservations handle RSVMTara", "Message t.me/RSVMTara"),
        ("internal channel handle taraangkorchannel", "Join @taraangkorchannel"),
        ("internal notes marker Part 2", "Part 2: internal notes"),
        ("unconfirmed cooking class discount 30%", "Cooking class guests get 30% off spa"),
        ("Frangipani closing time 11:00 pm", "Frangipani is open until 11:00 pm"),
    ],
)
def test_guard_patterns_catch_known_bad_text(label: str, bad_text: str) -> None:
    """Negative control: each forbidden pattern must match a sample of the bad fact."""
    assert FORBIDDEN_TEXT[label].search(bad_text), f"pattern for {label!r} does not match"


def test_late_closing_and_gym_patterns_catch_bad_text() -> None:
    assert LATE_CLOSING.search("Frangipani Restaurant is open 10:00 to 23:00")
    assert GYM_CLOSING.search("The gym is open 8:00 to 22:00")
    assert COOKING_DISCOUNT.search("Cooking class guests enjoy 20% off spa treatments")
    assert COOKING_DISCOUNT.search("Cooking class: 30% discount on massages")


def test_cooking_discount_guard_allows_published_food_discount() -> None:
    """The published in-package food and drinks discount must not trip the guard."""
    assert not COOKING_DISCOUNT.search("20% off food and drinks at hotel outlets")

