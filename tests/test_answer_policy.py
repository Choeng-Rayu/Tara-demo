"""Tests for the general-answer prompt policy corrections."""

from __future__ import annotations

from app.rag.llm import (
    _SYSTEM_PROMPT_TEMPLATE,
    ANSWER_MAX_TOKENS_EN,
    ANSWER_MAX_TOKENS_KM,
    MAX_ANSWER_ATTEMPTS,
    MAX_ANSWER_TOKENS,
)


def _prompt() -> str:
    return " ".join(_SYSTEM_PROMPT_TEMPLATE.lower().split())


def test_mixed_khmer_english_questions_reply_in_khmer_when_khmer_is_substantive() -> None:
    prompt = _prompt()

    assert "mixes khmer and english" in prompt
    assert "substantive question is asked in khmer" in prompt
    assert "reply in khmer" in prompt
    assert "never mix english and khmer" in prompt


def test_prompt_requires_answering_every_distinct_in_scope_question() -> None:
    prompt = _prompt()

    assert "answer every distinct in-scope question" in prompt
    assert "breakfast time and airport distance" in prompt
    assert "answer both" in prompt


def test_standalone_room_rate_and_standard_checkout_are_distinct_from_packages() -> None:
    prompt = _prompt()

    assert "never apply package terms" in prompt
    assert "standalone room rate or standard room booking" in prompt
    assert "keep this standalone room rate distinct from package terms" in prompt
    assert "check-in is from 14:00" in prompt
    assert "check-out is by 12:00 noon" in prompt
    assert "standard room booking without a package" in prompt
    assert "apply package late check-out times only to the specific package" in prompt


def test_theatre_row_capacity_is_preserved() -> None:
    prompt = _prompt()

    assert "theatre-row capacity" in prompt
    assert "kbach khmer meeting room up to 120 people in theatre rows" in prompt
    assert "never substitute a" in prompt
    assert "do not invent or estimate unlisted capacities" in prompt


def test_cancellation_policy_quotes_both_thresholds_and_supersession() -> None:
    prompt = _prompt()

    assert "less than 72 hours before the class costs 50%" in prompt
    assert "less than 48 hours before costs 100%" in prompt
    assert "supersedes" in prompt
    assert "in writing" in prompt
    assert 'vague time such as "tomorrow"' in prompt
    assert "do not infer or state which charge applies" in prompt


def test_prompt_forbids_inferring_availability_discounts_refunds_and_concierge() -> None:
    prompt = _prompt()

    assert "never infer or promise" in prompt
    assert "live room availability" in prompt
    assert "discounts, refund policy, or concierge capabilities" in prompt
    assert "buying or arranging temple passes" in prompt


def test_grounding_keeps_published_rates_and_reservations_booking_contact_compatible() -> None:
    prompt = _prompt()

    assert "send the guest to reservations when <context> contains it" not in prompt
    assert "do not replace a published answer with a referral to reservations" in prompt
    assert "still give the rate and inclusions first" in prompt
    assert "provide the reservations contact to book" in prompt


def test_prompt_drops_unsupported_sustainability_topic() -> None:
    assert "sustainability" not in _prompt()


def test_answer_generation_bounds_remain_unchanged() -> None:
    assert MAX_ANSWER_ATTEMPTS == 2
    assert ANSWER_MAX_TOKENS_EN == 2000
    assert ANSWER_MAX_TOKENS_KM == 3200
    assert MAX_ANSWER_TOKENS == 4096


def test_prompt_formatting_keeps_contact_placeholder_only() -> None:
    rendered = _SYSTEM_PROMPT_TEMPLATE.format(contact="reservation@example.com")

    assert "reservation@example.com" in rendered
    assert "{" not in rendered
    assert "}" not in rendered
