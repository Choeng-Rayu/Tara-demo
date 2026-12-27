"""Deterministic booking replies grounded in the approved room-rate table."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

_RATE_HEADING = "## Room prices without a package"

_ROOM_ALIASES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Studio Room", ("studio room", "studio")),
    ("Superior Room", ("superior room", "superior")),
    ("Deluxe Room", ("deluxe room", "deluxe")),
    ("Executive Suite", ("executive suite",)),
    ("Family Suite", ("family suite",)),
    ("Tara Suite", ("tara suite",)),
)

_ROOM_PATTERN = (
    r"(?:executive\s+suite|family\s+suite|tara\s+suite|"
    r"studio(?:\s+room)?|superior(?:\s+room)?|deluxe(?:\s+room)?)"
)

_EN_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_EN_MONTH_LOOKUP = {
    **{month.lower(): month for month in _EN_MONTHS},
    **{month[:3].lower(): month for month in _EN_MONTHS},
    "sept": "September",
}
_EN_MONTH_PATTERN = "|".join(sorted(_EN_MONTH_LOOKUP, key=len, reverse=True))
_EN_DATE_PATTERN = (
    rf"(?:\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_EN_MONTH_PATTERN})(?:\s+\d{{4}})?|"
    rf"(?:{_EN_MONTH_PATTERN})\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?)"
)
_KH_DATE_PATTERN = (
    r"ថ្ងៃទី\s*[0-9០-៩]+\s*ខែ\s*[^\s។៕៖,.;]+(?:\s*[0-9០-៩]{4})?"
)

_EN_BOOKING_RE = re.compile(
    rf"^(?:please\s+|hi,?\s+)?"
    rf"(?:(?:i|we)(?:'d|\s+would)?\s+(?:like|want|need)\s+to\s+"
    rf"|(?:can|could|may)\s+i\s+"
    rf"|help\s+me\s+)?"
    rf"(?:book|reserve)\s+(?:a\s+|one\s+|the\s+)?"
    rf"(?P<room>{_ROOM_PATTERN})"
    rf"(?:\s+from\s+(?P<date>{_EN_DATE_PATTERN}))?"
    rf"(?:\s+please)?$",
    re.IGNORECASE,
)
_KH_BOOKING_RE = re.compile(
    r"^(?:សូម\s*)?(?:ខ្ញុំ\s*|យើង\s*)?"
    r"(?:ចង់\s*|សុំ\s*|ត្រូវការ\s*)?"
    r"(?:ធ្វើការ\s*)?កក់\s*បន្ទប់\s*"
    rf"(?P<room>{_ROOM_PATTERN})"
    r"(?:\s*(?P<date>(?:ដោយ\s*)?(?:ចាប់ពី|ចាប់ផ្តើម)?\s*"
    rf"{_KH_DATE_PATTERN}))?$",
    re.IGNORECASE,
)

_EN_DATE_DAY_FIRST_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_EN_MONTH_PATTERN})\b(?:\s+(\d{{4}}))?",
    re.IGNORECASE,
)
_EN_DATE_MONTH_FIRST_RE = re.compile(
    rf"\b({_EN_MONTH_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b",
    re.IGNORECASE,
)
_KH_DATE_RE = re.compile(_KH_DATE_PATTERN)

_RESERVATIONS_EMAIL_RE = re.compile(
    r"Reservations email:\s*([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})",
    re.IGNORECASE,
)
_OCCUPANCY_RE = re.compile(r"Prices are for\s+([^.\n]+?)\s+guests?\b", re.IGNORECASE)
_SERVICE_RE = re.compile(
    r"include\s+(\d+(?:\.\d+)?)%\s+government tax,\s*"
    r"(\d+(?:\.\d+)?)%\s+accommodation tax\s+and\s+(?:an?\s+)?([^.\n]+?)\s*\.",
    re.IGNORECASE,
)

_NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4"}

_EN_SEASONS = {
    "green season": "green season",
    "high season": "high season",
}
_KH_SEASONS = {
    "green season": "រដូវបៃតង",
    "high season": "រដូវខ្ពស់",
}
_KH_MONTHS = {
    "January": "មករា",
    "February": "កុម្ភៈ",
    "March": "មីនា",
    "April": "មេសា",
    "May": "ឧសភា",
    "June": "មិថុនា",
    "July": "កក្កដា",
    "August": "សីហា",
    "September": "កញ្ញា",
    "October": "តុលា",
    "November": "វិច្ឆិកា",
    "December": "ធ្នូ",
}


@dataclass(frozen=True)
class _RoomRate:
    label: str
    fixed_amount: str | None = None
    seasonal: tuple[tuple[str, str, str], ...] = ()


def build_booking_reply(question: str, documents: list[Any]) -> str | None:
    """Return a deterministic single-room booking reply, or ``None`` to fall through."""
    text = (question or "").strip()
    if not text:
        return None

    matched = _match_booking_request(text)
    if matched is None:
        return None
    room_text = matched

    contact = _reservations_email(documents)
    section = _rate_section(documents)
    if not contact or not section:
        return None

    rates = _room_rates(section)
    room = _room_label(room_text, rates)
    if room is None:
        return None

    occupancy = _parse_occupancy(section)
    service = _SERVICE_RE.search(section)
    if occupancy is None or service is None:
        return None
    if "can change without notice" not in section.lower():
        return None

    gov_tax, accommodation_tax, breakfast = service.groups()
    if "breakfast" not in breakfast.lower():
        return None

    rate = rates[room]
    khmer = _contains_khmer(text)
    if khmer:
        rate_line = _khmer_rate_line(rate, occupancy, gov_tax, accommodation_tax)
        date_phrase = _khmer_date_phrase(text)
    else:
        rate_line = _english_rate_line(rate, occupancy, gov_tax, accommodation_tax)
        date_phrase = _english_date_phrase(text)
    if rate_line is None:
        return None

    if khmer:
        body = (
            f"{rate_line} តម្លៃដែលបានផ្សាយអាចផ្លាស់ប្តូរដោយមិនជូនដំណឹង "
            "ហើយផ្នែកកក់បន្ទប់នឹងបញ្ជាក់តម្លៃសម្រាប់កាលបរិច្ឆេទរបស់អ្នក។"
        )
        date_suffix = f" ({date_phrase})" if date_phrase else ""
        fields = (
            "**ព័ត៌មានសម្រាប់ការកក់៖** សូមផ្ញើថ្ងៃមកដល់ និងថ្ងៃចេញ"
            f"{date_suffix} ចំនួនភ្ញៀវ និងឈ្មោះរបស់អ្នក។"
        )
        contact_line = f"**ទំនាក់ទំនងកក់បន្ទប់៖** {contact}"
    else:
        body = (
            f"{rate_line} Published prices can change without notice and "
            "Reservations confirm the price for your dates."
        )
        date_suffix = f" ({date_phrase})" if date_phrase else ""
        fields = (
            "**Booking details needed:** Please send your arrival and departure dates"
            f"{date_suffix}, guest count and your name."
        )
        contact_line = f"**Reservations contact:** {contact}"

    return f"{body}\n\n{fields}\n\n{contact_line}"


def _match_booking_request(text: str) -> str | None:
    """Return the requested room text only for a whole-message booking request."""
    normalized = " ".join(text.split()).strip(" .!?។៕")
    if not normalized:
        return None
    for pattern in (_EN_BOOKING_RE, _KH_BOOKING_RE):
        match = pattern.fullmatch(normalized)
        if match is not None:
            return match.group("room")
    return None


def _reservations_email(documents: list[Any]) -> str | None:
    for document in documents:
        content = str(getattr(document, "content", "") or "")
        match = _RESERVATIONS_EMAIL_RE.search(content)
        if match:
            return match.group(1)
    return None


def _rate_section(documents: list[Any]) -> str | None:
    for document in documents:
        content = str(getattr(document, "content", "") or "")
        lines = content.splitlines()
        for index, line in enumerate(lines):
            if line.strip().startswith(_RATE_HEADING):
                section_lines: list[str] = []
                for following in lines[index + 1 :]:
                    if following.startswith("## "):
                        break
                    section_lines.append(following)
                return "\n".join(section_lines)
    return None


def _room_rates(section: str) -> dict[str, _RoomRate]:
    rates: dict[str, _RoomRate] = {}
    for line in section.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 2:
            continue
        room, price = cells[0], cells[1]
        if not room or room == "Room type" or set(room) <= {"-", ":"}:
            continue
        parsed = _parse_price_cell(price)
        if parsed is not None:
            fixed_amount, seasonal = parsed
            rates[room] = _RoomRate(
                label=room, fixed_amount=fixed_amount, seasonal=seasonal
            )
    return rates


def _parse_price_cell(
    cell: str,
) -> tuple[str | None, tuple[tuple[str, str, str], ...]] | None:
    seasonal_matches = re.findall(
        r"\$([0-9][0-9,]*(?:\.[0-9]+)?)\s+in\s+([A-Za-z][A-Za-z ]*?)\s*\(([^)]+)\)",
        cell,
    )
    if len(seasonal_matches) >= 2:
        return (
            None,
            tuple(
                (amount, season.strip(), months.strip())
                for amount, season, months in seasonal_matches
            ),
        )
    amounts = re.findall(r"\$([0-9][0-9,]*(?:\.[0-9]+)?)", cell)
    if len(amounts) == 1 and not seasonal_matches:
        return amounts[0], ()
    return None


def _room_label(room_text: str, rates: dict[str, _RoomRate]) -> str | None:
    lowered = " ".join(room_text.lower().split())
    for label, aliases in _ROOM_ALIASES:
        if label not in rates:
            continue
        if any(lowered in {alias, f"{alias} room"} for alias in aliases):
            return label
    return None


def _parse_occupancy(section: str) -> str | None:
    match = _OCCUPANCY_RE.search(section)
    if match is None:
        return None
    numbers = re.search(
        r"\b(one|two|three|four|\d+)\s*(?:or|to|-|–|—)\s*(one|two|three|four|\d+)\b",
        match.group(1).lower(),
    )
    if numbers is None:
        return None
    first = _NUMBER_WORDS.get(numbers.group(1), numbers.group(1))
    second = _NUMBER_WORDS.get(numbers.group(2), numbers.group(2))
    return f"{first}–{second}"


def _english_rate_line(
    rate: _RoomRate,
    occupancy: str,
    gov_tax: str,
    accommodation_tax: str,
) -> str | None:
    if rate.fixed_amount is not None:
        prices = f"${rate.fixed_amount} per room per night"
    elif rate.seasonal:
        parts = []
        for amount, season, months in rate.seasonal:
            season_label = _EN_SEASONS.get(season.lower())
            if season_label is None:
                return None
            parts.append(f"${amount} per room per night in {season_label} ({months})")
        prices = "; ".join(parts)
    else:
        return None
    return (
        f"**{rate.label} rate:** {prices} for {occupancy} guests, including "
        f"{gov_tax}% government tax, {accommodation_tax}% accommodation tax and "
        "international buffet breakfast."
    )


def _khmer_rate_line(
    rate: _RoomRate,
    occupancy: str,
    gov_tax: str,
    accommodation_tax: str,
) -> str | None:
    short_label = rate.label[: -len(" Room")] if rate.label.endswith(" Room") else rate.label
    tail = (
        f"សម្រាប់ភ្ញៀវ {occupancy} នាក់ រួមទាំងពន្ធរដ្ឋាភិបាល {gov_tax}% "
        f"ពន្ធស្នាក់នៅ {accommodation_tax}% និងអាហារព្រឹកប៊ូហ្វេអន្តរជាតិ។"
    )
    if rate.fixed_amount is not None:
        price_text = f"${rate.fixed_amount} ក្នុងមួយយប់"
    elif rate.seasonal:
        parts = []
        for amount, season, months in rate.seasonal:
            season_label = _KH_SEASONS.get(season.lower())
            months_label = _khmer_months(months)
            if season_label is None or months_label is None:
                return None
            parts.append(
                f"${amount} ក្នុងមួយយប់ក្នុង{season_label} ({months_label})"
            )
        price_text = "; ".join(parts)
    else:
        return None
    return f"**អត្រាបន្ទប់ {short_label}៖** {price_text} {tail}"


def _khmer_months(months: str) -> str | None:
    tokens = [token.strip().lower() for token in re.split(r"\s+to\s+|\s*[-–—]\s*", months)]
    if len(tokens) != 2:
        return None
    translated: list[str] = []
    for token in tokens:
        canonical = _EN_MONTH_LOOKUP.get(token)
        if canonical is None:
            return None
        translated.append(_KH_MONTHS[canonical])
    return f"{translated[0]} ដល់ {translated[1]}"


def _english_date_phrase(text: str) -> str | None:
    day_first = _EN_DATE_DAY_FIRST_RE.search(text)
    if day_first is not None:
        day, month, year = day_first.groups()
        canonical = _EN_MONTH_LOOKUP[month.lower()]
        suffix = f" {year}" if year else ""
        return f"from {int(day)} {canonical}{suffix}"
    month_first = _EN_DATE_MONTH_FIRST_RE.search(text)
    if month_first is not None:
        month, day, year = month_first.groups()
        canonical = _EN_MONTH_LOOKUP[month.lower()]
        suffix = f" {year}" if year else ""
        return f"from {canonical} {int(day)}{suffix}"
    return None


def _khmer_date_phrase(text: str) -> str | None:
    match = _KH_DATE_RE.search(text)
    if match is None:
        return None
    return f"ចាប់ពី{match.group(0).strip()}"


def _contains_khmer(text: str) -> bool:
    return any("\u1780" <= char <= "\u17ff" for char in text)
