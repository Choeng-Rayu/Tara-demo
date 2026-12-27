"""Hygiene tests for the guest-facing knowledge base.

Everything in ``data/knowledge_base/`` is chunked, embedded and retrieved by the
RAG bot, so any text that survives here can reach a guest. These tests fail if
internal team notes, internal Telegram handles, stale 25 December facts,
unconfirmed discounts or off-list details that are not in the guest information
are written back into the knowledge base.

The only allowed source is the guest-facing part of the hotel's guest
information dated 26 December 2026 (the version with the Studio Room season
months). Details from the website, the older fact sheet or any other source must
not appear, including the extras flagged in the 26 December 2026 bot test report.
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
    "internal notes marker Part 2": re.compile(r"\bPart\s*2\b", re.IGNORECASE),
    "broken Telegram link t.me/TaraAngkorHotel": re.compile(
        r"t\.me/TaraAngkorHotel", re.IGNORECASE
    ),
    "internal reservations handle RSVMTara": re.compile(r"RSVMTara", re.IGNORECASE),
    "stale room wording 'Room details to confirm with the hotel'": re.compile(
        r"Room details to confirm with the hotel", re.IGNORECASE
    ),
    "stale rate wording 'Nightly room rates outside'": re.compile(
        r"Nightly room rates outside", re.IGNORECASE
    ),
    "stale cooking wording 'confirm the final price'": re.compile(
        r"confirm the final price", re.IGNORECASE
    ),
    # Off-list details flagged in the 26 December 2026 bot test report. They are
    # not stated in the 26 December 2026 guest information; they came from the
    # older fact sheet, the hotel website or the model itself, and must never be
    # in the knowledge base.
    "off-list Tong Tara seating capacity 150": re.compile(
        r"\b(?:seats?\s+(?:up\s+to\s+)?150\b|150\s+(?:guests?|people|seats?|covers)\b)",
        re.IGNORECASE,
    ),
    "off-list Tong Tara meaning Golden River": re.compile(
        r"\bGolden\s+River\b", re.IGNORECASE
    ),
    "off-list ground floor claim": re.compile(r"\bground\s+floor\b", re.IGNORECASE),
    "off-list pool size 119 m²": re.compile(r"\b119\b"),
    "off-list hair dryer": re.compile(r"\bhair[-\s]?dryer\b", re.IGNORECASE),
    "off-list Frangipani flower/garden naming": re.compile(
        r"(?:\bfrangipani\s+flower\b"
        r"|\bnamed\s+after\b[^.\n]{0,60}\bfrangipani\b"
        r"|\bhotel[\s-]+garden\b)",
        re.IGNORECASE,
    ),
    "off-list dial 0 from room phone": re.compile(r"\bdial\s+0\b", re.IGNORECASE),
    "off-list Guest Relations languages": re.compile(
        r"(?:\bguest\s+relations\b|\bFrench\b|\bJapanese\b)", re.IGNORECASE
    ),
    "off-list concierge temple pass purchase": re.compile(
        r"\bconcierge\b[^.\n]{0,100}\b(?:temple\s+pass(?:es)?|pass(?:es)?)\b",
        re.IGNORECASE,
    ),
    "off-list duvet setup (soft or feather)": re.compile(r"\bduvet\b", re.IGNORECASE),
    "off-list shakes and juices": re.compile(
        r"\b(?:shakes?|juices?)\b", re.IGNORECASE
    ),
    # Other fact-sheet or website details that are not in the guest information.
    "off-list room amenity 220V power supply": re.compile(
        r"\b220\s*V\b", re.IGNORECASE
    ),
    "off-list room amenity smoke detector": re.compile(
        r"\bsmoke\s+detector\b", re.IGNORECASE
    ),
    "off-list room amenity international direct dialing": re.compile(
        r"\binternational\s+direct\s+dialing\b", re.IGNORECASE
    ),
    "off-list suite detail separate shower cubicle": re.compile(
        r"\bshower\s+cubicle\b", re.IGNORECASE
    ),
    "off-list lounge extras local fruit cocktails / finger food": re.compile(
        r"\b(?:local\s+fruit\s+cocktails?|finger\s+food)\b", re.IGNORECASE
    ),
    "off-list Tara Spa philosophy details": re.compile(
        r"(?:\bfour\s+(?:vital\s+)?elements\b|\bTara\b\s+means\s+[\"“]?Water)",
        re.IGNORECASE,
    ),
    "off-list services evening turn-down / shoe shine": re.compile(
        r"(?:\bevening\s+turn[-\s]?down\b|\bshoe\s*shine\b)", re.IGNORECASE
    ),
    "off-list website sustainability programme": re.compile(
        r"(?:\bsustainabilit(?:y|ies)\b|\bsaving\s+water\b)", re.IGNORECASE
    ),
}

# Frangipani Restaurant is confirmed open 10:00 to 23:00 (26 Dec 2026 document).
# "10:00 to 22:00" is the stale 25 Dec value and must not be attached to it.
FRANGIPANI_STALE_HOURS = re.compile(r"10:00\s*(?:to|until|[-–—])\s*22:00", re.IGNORECASE)

# A 20% spa/massage/treatment discount is not confirmed for the cooking class.
# "30% off at Tara Spa" is confirmed, and "20% off food and drinks" is a food and
# drinks discount, so the pattern only flags a 20% spa/massage/treatment discount
# and never crosses another percent sign.
COOKING_SPA_DISCOUNT = re.compile(
    r"\b20\s*%[^.\n%]{0,60}\b(?:spa|massages?|treatments?)\b",
    re.IGNORECASE,
)

# The Winter Getaway Package states that the temple pass is NOT included. Any
# claim that the pass is included is not in the 26 December 2026 guest
# information and must fail the guard.
AFFIRMATIVE_TEMPLE_PASS = re.compile(
    r"\btemple\s+pass\b(?![^.\n]{0,40}\bnot\s+included\b)", re.IGNORECASE
)

# Guest-facing Telegram handles approved for the knowledge base.
ALLOWED_TELEGRAM_HANDLES = frozenset({"@taraangkor", "@taraangkorchannel"})
# The lookbehind keeps email addresses such as reservation@taraangkorhotel.com
# from being read as Telegram handles.
TELEGRAM_HANDLE = re.compile(r"(?<![A-Za-z0-9._%+-])@([A-Za-z0-9_]{3,})")

ALLOWED_TELEGRAM_LINK = "t.me/taraangkorchannel"
TELEGRAM_LINK = re.compile(r"t\.me/[A-Za-z0-9_/+]+")

# Confirmed 26 December 2026 facts that must be stated in each numbered file.
REQUIRED_FACTS: dict[str, tuple[str, ...]] = {
    "01_overview_location_contact.md": (
        "4-star hotel",
        "welcomed guests since 2007",
        "213 rooms and suites",
        "Preah Sihanouk Avenue",
        "Angkor Wat is about 6 km from the hotel.",
        "45 minutes away by car",
        "reservation@taraangkorhotel.com",
        "info@taraangkorhotel.com",
        "+855 63 966 661",
        "+855 63 966 662",
        "+855 68 966 675",
        "099 966 675",
        "093 966 675",
        "070 966 675",
        "098 614 700",
        "Rooms and packages can be booked directly on taraangkorhotel.com.",
        "the front desk is @taraangkor.",
        "@taraangkorchannel",
        "t.me/taraangkorchannel",
    ),
    "02_rooms_and_suites.md": (
        "213 rooms and suites",
        "| Studio Room | 30 m² | 1 to 2 guests |",
        "| Superior Room | 30 m² | 2 to 3 guests |",
        "| Deluxe Room | 35 m² | 2 to 3 guests |",
        "| Executive Suite | 57 m² | 2 to 4 guests |",
        "| Family Suite | 75 m² | 2 to 4 guests |",
        "| Tara Suite | 115 m² | 2 to 4 guests |",
        "Studio Double: one double bed",
        "Studio Twin: two single beds",
        "Superior Double: one double bed",
        "Superior Twin: two single beds",
        "Superior Triple: three single beds",
        "Deluxe Double: one king bed",
        "Deluxe Twin: two single beds",
        "one king bed and one double bed, or one king bed and two single beds",
        "separate bedroom and living area",
        "$63.53 each way for 1 to 3 people",
        (
            "| Studio Room | $35 in green season (April to September); "
            "$45 in high season (October to March) |"
        ),
        "| Superior Room | $140 |",
        "| Deluxe Room | $180 |",
        "| Executive Suite | $200 |",
        "| Family Suite | $240 |",
        "| Tara Suite | $280 |",
        "Prices are for one or two guests in the room.",
        "10% government tax",
        "2% accommodation tax",
        "international buffet breakfast",
        "An extra bed is $35.",
        "A baby cot is free.",
        "Check-in is from 14:00.",
        "Check-out is by 12:00 noon.",
        "A reserved room is held until 18:00.",
        (
            "Children under 12 who share a bed with their parents stay free, "
            "up to 2 children per room."
        ),
        "$5 plus tax and service for children under 12",
        "Children under 5 eat free.",
        "Credit cards accepted: American Express, Visa, MasterCard and JCB.",
    ),
    "03_packages.md": (
        "1 October 2026 to 31 March 2027",
        "10% VAT, 2% accommodation tax and 5% service charge",
        "deposit of one night is required on confirmation",
        "not refundable if the guest cancels less than 7 days before arrival",
        "20% off food and drinks",
        "35% off Tara Spa",
        "30-minute foot massage",
        "The temple pass is not included.",
        "A car instead of a tuk-tuk costs $28 more.",
        "| Superior | $220 |",
        "| Deluxe | $245 |",
        "| Executive Suite | $350 |",
        "| Superior | $240 |",
        "| Deluxe | $265 |",
        "| Executive Suite | $370 |",
        "| Superior | $310 |",
        "| Deluxe | $335 |",
        "| Executive Suite | $440 |",
        "| Superior Connecting rooms | $362 |",
        "| Family Suite | $492 |",
        "| Superior | $377 |",
        "| Deluxe | $413 |",
        "| Executive Suite | $572 |",
        "| Superior | $410 |",
        "| Deluxe | $447 |",
        "| Executive Suite | $605 |",
    ),
    "04_dining_and_bars.md": (
        "Tong Tara Restaurant is open daily from 6:00 to 22:00",
        "Breakfast is served daily from 6:00 to 10:00",
        "Frangipani Restaurant is open daily from 10:00 to 23:00",
        "Lily Lounge is open daily from 17:00 to 23:00",
        "It serves cocktails, beer, wine and light snacks.",
        "Lobby Lounge is open daily from 9:00 to 23:00",
        "Pool Bar is open daily from 6:00 to 22:00",
        "$125 per couple",
        "18:00 to 21:00",
    ),
    "05_spa_wellness_pool.md": (
        "swimming pool with a Jacuzzi",
        "The pool closes at 22:00.",
        "The gym is free for hotel guests. It is open daily from 8:00 to 22:00",
        "The sauna and steam room are open daily from 8:00 to 22:00.",
        "Tara Spa is open daily from 9:00 to 22:00.",
        "| Thai massage | 60 min $30; 90 min $35 |",
        "| Aromatherapy, Swedish or deep tissue massage | 60 min $35; 90 min $40 |",
        "| Foot massage | 30 min $30; 60 min $40 |",
        "| Royal Prelude | 210 min $145 |",
    ),
    "06_experiences_and_events.md": (
        "Option 1, with market tour: 14:30 to 18:30, $45 per person plus tax and service.",
        "Option 2, without market tour: 15:30 to 18:30, $40 per person plus tax and service.",
        "Classes usually have 2 to 12 people.",
        "One person alone pays $10 extra.",
        "Cancellations must be in writing",
        "less than 72 hours before the class costs 50%",
        "less than 48 hours before costs 100%",
        "Guests who take the cooking class get 30% off at Tara Spa.",
        "$80 per person",
        "children under 11 pay half price",
        "leaves the hotel lobby at 16:00 and returns at about 18:20",
        "standard boat takes 4 people and the VIP boat takes 12 people",
        "Tour prices are not published. Ask the hotel for a quote.",
        "Both have a stage.",
        "Rumdul Room: 92.3 m² (6.5 m x 14.24 m).",
        (
            "Up to 60 people at round tables, 50 in theatre rows, 36 in classroom style, "
            "30 at one closed table, or 22 in a U-shape."
        ),
        "Kbach Khmer Meeting Room: 240 m² (13.5 m x 19.3 m).",
        (
            "Up to 120 people in theatre rows, 80 at round tables, 60 in classroom style, "
            "40 at one large table, or 30 in a U-shape."
        ),
        "Full-day meeting package",
        "Half-day meeting package",
        "meeting packages have no fixed price",
        "Sound system with 2 microphones",
        "LCD projector and screen",
        "up to 90 people for a buffet or set dinner, and up to 120 people for cocktails",
        "Free bicycles",
    ),
}

REQUIRED_FACT_CASES = [
    pytest.param(
        filename,
        fact,
        id=f"{filename.split('_', 1)[0]}-{index:02d}: {fact}",
    )
    for filename, facts in REQUIRED_FACTS.items()
    for index, fact in enumerate(facts, start=1)
]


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
    section-scoped rules (for example "Frangipani closes at 23:00") can be
    checked without matching a neighbouring outlet's hours.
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


def _sections_matching(
    filename: str, pattern: str, *, headings_only: bool = False
) -> list[tuple[str, str]]:
    """Sections of one KB file whose heading (or body) matches ``pattern``."""
    matcher = re.compile(pattern, re.IGNORECASE)
    matches: list[tuple[str, str]] = []
    for heading, block in _sections((KB_DIR / filename).read_text(encoding="utf-8")):
        if matcher.search(heading) or (not headings_only and matcher.search(block)):
            matches.append((heading, block))
    return matches


def _kb_sections(pattern: str) -> list[tuple[str, str, str]]:
    """Every ``(filename, heading, block)`` in the KB mentioning ``pattern``."""
    matcher = re.compile(pattern, re.IGNORECASE)
    matches: list[tuple[str, str, str]] = []
    for path in _kb_documents():
        for heading, block in _sections(path.read_text(encoding="utf-8")):
            if matcher.search(heading) or matcher.search(block):
                matches.append((path.name, heading, block))
    return matches


def _disallowed_handles(text: str) -> list[str]:
    return sorted(
        {
            match.group(0)
            for match in TELEGRAM_HANDLE.finditer(text)
            if match.group(0) not in ALLOWED_TELEGRAM_HANDLES
        }
    )


def _disallowed_telegram_links(text: str) -> list[str]:
    return sorted(
        {
            match.group(0)
            for match in TELEGRAM_LINK.finditer(text)
            if match.group(0).lower() != ALLOWED_TELEGRAM_LINK
        }
    )


def test_knowledge_base_contains_documents() -> None:
    documents = _kb_documents()
    assert documents, f"no markdown or txt files found in {KB_DIR}"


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
        if "internal" in name
        or "team_note" in name
        or "team-note" in name
        or "teamnote" in name
        or "part_2" in name
        or "part2" in name
    ]
    assert not leaks, f"internal note files must not live in the knowledge base: {leaks}"


@pytest.mark.parametrize("label", sorted(FORBIDDEN_TEXT))
def test_forbidden_text_is_absent_from_knowledge_base(label: str) -> None:
    pattern = FORBIDDEN_TEXT[label]
    offenders = []
    for path in _kb_documents():
        match = pattern.search(path.read_text(encoding="utf-8"))
        if match:
            offenders.append(f"{path.name}: {match.group(0)!r}")
    assert not offenders, f"forbidden content ({label}) found in knowledge base: {offenders}"


def test_frangipani_sections_do_not_state_stale_hours() -> None:
    sections = _kb_sections(r"Frangipani")
    assert sections, "no knowledge base section mentions Frangipani"
    offenders = [
        f"{name} -> {heading}"
        for name, heading, block in sections
        if FRANGIPANI_STALE_HOURS.search(block)
    ]
    assert not offenders, (
        f"Frangipani is open 10:00 to 23:00, not 10:00 to 22:00: {offenders}"
    )


def test_cooking_class_sections_have_no_20_percent_spa_discount() -> None:
    sections = _kb_sections(r"cooking")
    assert sections, "no knowledge base section mentions the cooking class"
    offenders = []
    for name, heading, block in sections:
        match = COOKING_SPA_DISCOUNT.search(block)
        if match:
            offenders.append(f"{name} -> {heading}: {match.group(0)!r}")
    assert not offenders, (
        f"cooking class sections must not promise a 20% spa discount: {offenders}"
    )


def test_knowledge_base_contains_only_approved_telegram_handles() -> None:
    offenders = [
        f"{path.name}: {handle}"
        for path in _kb_documents()
        for handle in _disallowed_handles(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"unapproved Telegram handles in knowledge base: {offenders}"


def test_knowledge_base_contains_only_approved_telegram_link() -> None:
    offenders = [
        f"{path.name}: {link}"
        for path in _kb_documents()
        for link in _disallowed_telegram_links(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"unapproved Telegram links in knowledge base: {offenders}"


@pytest.mark.parametrize(("filename", "fact"), REQUIRED_FACT_CASES)
def test_confirmed_fact_is_stated(filename: str, fact: str) -> None:
    text = (KB_DIR / filename).read_text(encoding="utf-8")
    assert fact in text, f"{filename} must state {fact!r}"


def test_frangipani_section_states_confirmed_hours() -> None:
    sections = _sections_matching(
        "04_dining_and_bars.md", r"Frangipani", headings_only=True
    )
    assert sections, "04_dining_and_bars.md has no Frangipani section"
    text = "\n".join(block for _, block in sections)
    assert "10:00 to 23:00" in text
    assert not FRANGIPANI_STALE_HOURS.search(text), "Frangipani must not say 10:00 to 22:00"


def test_gym_section_states_confirmed_hours_and_free_access() -> None:
    sections = _sections_matching("05_spa_wellness_pool.md", r"\bgym\b", headings_only=True)
    assert sections, "05_spa_wellness_pool.md has no gym section"
    text = "\n".join(block for _, block in sections)
    assert "free for hotel guests" in text
    assert "8:00 to 22:00" in text


def test_pool_section_states_closing_time() -> None:
    sections = _sections_matching("05_spa_wellness_pool.md", r"\bpool\b", headings_only=True)
    assert sections, "05_spa_wellness_pool.md has no pool section"
    text = "\n".join(block for _, block in sections)
    assert "Jacuzzi" in text
    assert "closes at 22:00" in text


def test_cooking_class_section_states_confirmed_prices_and_spa_discount() -> None:
    sections = _sections_matching(
        "06_experiences_and_events.md", r"cooking", headings_only=True
    )
    assert sections, "06_experiences_and_events.md has no cooking class section"
    text = "\n".join(block for _, block in sections)
    assert "plus tax and service" in text
    assert "$45" in text
    assert "$40" in text
    assert "30% off at Tara Spa" in text
    assert "confirm the final price" not in text.lower()
    assert not COOKING_SPA_DISCOUNT.search(text)


def test_winter_getaway_section_states_temple_pass_is_not_included() -> None:
    sections = _sections_matching("03_packages.md", r"Winter\s+Getaway", headings_only=True)
    assert sections, "03_packages.md has no Winter Getaway section"
    text = "\n".join(block for _, block in sections)
    assert "The temple pass is not included." in text
    assert not AFFIRMATIVE_TEMPLE_PASS.search(text)


def test_temple_pass_is_never_stated_as_included() -> None:
    sections = _kb_sections(r"temple\s+pass")
    assert sections, "no knowledge base section mentions the temple pass"
    offenders = [
        f"{name} -> {heading}"
        for name, heading, block in sections
        if AFFIRMATIVE_TEMPLE_PASS.search(block)
    ]
    assert not offenders, f"the temple pass is not included, never included: {offenders}"


@pytest.mark.parametrize(
    ("label", "bad_text"),
    [
        ("old room count 206", "The hotel has 206 rooms."),
        ("old room breakdown 179 Superior", "179 Superior rooms"),
        ("old airport transfer time 15 minutes", "The airport is 15 minutes away."),
        ("internal notes marker Part 2", "Part 2: internal notes"),
        ("broken Telegram link t.me/TaraAngkorHotel", "See t.me/TaraAngkorHotel for details."),
        ("internal reservations handle RSVMTara", "Message @RSVMTara"),
        (
            "stale room wording 'Room details to confirm with the hotel'",
            "Room details to confirm with the hotel",
        ),
        (
            "stale rate wording 'Nightly room rates outside'",
            "Nightly room rates outside the package price",
        ),
        (
            "stale cooking wording 'confirm the final price'",
            "Please confirm the final price with the hotel.",
        ),
        (
            "off-list Tong Tara seating capacity 150",
            "Tong Tara Restaurant seats up to 150 guests.",
        ),
        (
            "off-list Tong Tara seating capacity 150",
            "Tong Tara Restaurant can seat 150 people.",
        ),
        ("off-list Tong Tara meaning Golden River", 'Tong Tara means "Golden River".'),
        ("off-list ground floor claim", "Tong Tara Restaurant is on the ground floor."),
        (
            "off-list pool size 119 m²",
            "The swimming pool with Jacuzzi measures 119 m².",
        ),
        ("off-list hair dryer", "Each room has a hair dryer."),
        (
            "off-list Frangipani flower/garden naming",
            "Frangipani Restaurant is named after the frangipani flower seen throughout "
            "the hotel garden.",
        ),
        (
            "off-list dial 0 from room phone",
            "Dial 0 from your room phone for assistance.",
        ),
        (
            "off-list Guest Relations languages",
            "Guest Relations staff speaking English, French, Japanese and Thai.",
        ),
        (
            "off-list concierge temple pass purchase",
            "The concierge can help buy the temple pass.",
        ),
        ("off-list concierge temple pass purchase", "The concierge buys temple passes."),
        (
            "off-list duvet setup (soft or feather)",
            "Superior Rooms have a soft duvet setup.",
        ),
        (
            "off-list duvet setup (soft or feather)",
            "Every Suite has a feather duvet setup.",
        ),
        (
            "off-list shakes and juices",
            "Lily Lounge serves cocktails, shakes and juices.",
        ),
        (
            "off-list room amenity 220V power supply",
            "220V power supply, with adaptors and transformers available on request.",
        ),
        ("off-list room amenity smoke detector", "Smoke detector"),
        (
            "off-list room amenity international direct dialing",
            "International direct dialing telephone",
        ),
        (
            "off-list suite detail separate shower cubicle",
            "Every Suite has a separate shower cubicle.",
        ),
        (
            "off-list lounge extras local fruit cocktails / finger food",
            "It serves local fruit cocktails and finger food.",
        ),
        (
            "off-list Tara Spa philosophy details",
            '"Tara" means "Water" and Tara Spa integrates the four elements.',
        ),
        (
            "off-list services evening turn-down / shoe shine",
            "Evening turn-down service",
        ),
        ("off-list services evening turn-down / shoe shine", "Shoe shine service"),
        (
            "off-list website sustainability programme",
            "The hotel works on saving water and reducing waste.",
        ),
    ],
)
def test_forbidden_patterns_catch_known_bad_text(label: str, bad_text: str) -> None:
    """Negative control: each forbidden pattern must match a sample of the bad fact."""
    assert FORBIDDEN_TEXT[label].search(bad_text), f"pattern for {label!r} does not match"


def test_frangipani_stale_hours_guard_catches_bad_text() -> None:
    assert FRANGIPANI_STALE_HOURS.search("Frangipani Restaurant is open daily from 10:00 to 22:00")


def test_cooking_spa_discount_guard_catches_bad_text() -> None:
    assert COOKING_SPA_DISCOUNT.search("Cooking class guests enjoy 20% off spa treatments")
    assert COOKING_SPA_DISCOUNT.search("Cooking class: 20% discount on massages")


def test_affirmative_temple_pass_guard_catches_bad_text() -> None:
    assert AFFIRMATIVE_TEMPLE_PASS.search(
        "The temple pass is included in the Winter Getaway Package."
    )
    assert AFFIRMATIVE_TEMPLE_PASS.search("Winter Getaway includes the temple pass.")
    assert not AFFIRMATIVE_TEMPLE_PASS.search("The temple pass is not included.")


@pytest.mark.parametrize(
    "bad_text",
    [
        "Message @RSVMTara for reservations",
        "Join the staff channel @TaraStaffNotes",
        "Ask @TaraAngkorHotelBot",
    ],
)
def test_telegram_handle_guard_catches_bad_handles(bad_text: str) -> None:
    assert _disallowed_handles(bad_text), "unapproved Telegram handle was not flagged"


@pytest.mark.parametrize(
    "bad_link",
    ["t.me/TaraAngkorHotel", "t.me/RSVMTara", "t.me/taraangkor_group"],
)
def test_telegram_link_guard_catches_bad_links(bad_link: str) -> None:
    assert _disallowed_telegram_links(bad_link), "unapproved Telegram link was not flagged"


def test_confirmed_facts_do_not_trip_guards() -> None:
    """Confirmed 26 Dec facts, emails and approved handles must pass every guard."""
    assert not FRANGIPANI_STALE_HOURS.search(
        "Frangipani Restaurant is open daily from 10:00 to 23:00"
    )
    assert not FRANGIPANI_STALE_HOURS.search("The gym is open daily from 8:00 to 22:00")
    assert not FRANGIPANI_STALE_HOURS.search("Tara Spa is open daily from 9:00 to 22:00")
    assert not COOKING_SPA_DISCOUNT.search(
        "Guests who take the cooking class get 30% off at Tara Spa."
    )
    assert not COOKING_SPA_DISCOUNT.search("20% off food and drinks")
    assert not COOKING_SPA_DISCOUNT.search(
        "Every package gives 20% off food and drinks at the hotel's outlets "
        "and 35% off Tara Spa treatments."
    )
    assert _disallowed_handles("@taraangkor") == []
    assert _disallowed_handles("@taraangkorchannel") == []
    assert _disallowed_handles("reservation@taraangkorhotel.com") == []
    assert _disallowed_telegram_links("t.me/taraangkorchannel") == []
    assert not AFFIRMATIVE_TEMPLE_PASS.search("The temple pass is not included.")
    valid_texts = (
        "The temple pass is not included.",
        "| Tara Sunset | 150 min $110 | Body scrub, 60-minute massage and aroma facial |",
        "The Private Candlelight Dinner is served in the Tara Spa Garden.",
        "Candlelight dinner in the garden on the second night",
        "Flowers and a cupcake for honeymoons and wedding anniversaries.",
        "Water, candy, paper, pencils and flowers are also provided.",
        "- Concierge",
        "The hotel can arrange tours of Angkor Wat, Angkor Thom and Ta Prohm.",
        "Tong Tara also serves lunch and dinner, including Khmer and Thai set menus.",
    )
    for text in valid_texts:
        for label, pattern in FORBIDDEN_TEXT.items():
            assert not pattern.search(text), f"{label!r} guard wrongly flagged {text!r}"
