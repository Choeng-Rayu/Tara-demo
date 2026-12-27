"""Focused regression tests for the follow-up evaluation in scripts/eval_rag.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "eval_rag.py"


def _load_eval_module():
    spec = importlib.util.spec_from_file_location("eval_rag_followup_test", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


eval_rag = _load_eval_module()

CANONICAL_IDS = tuple(
    [f"EN{index}" for index in range(1, 12)] + ["KM1", "KM2", "KM3"]
)
FOLLOWUP_IDS = tuple(
    [f"A{index}" for index in range(1, 11)]
    + [f"B{index}" for index in range(1, 7)]
    + [f"C{index}" for index in range(1, 7)]
    + [f"D{index}" for index in range(1, 8)]
)

GOOD_ANSWERS = {
    "A1": (
        "The Studio Room is $35 per night in green season (April to September) and "
        "$45 in high season (October to March). Rates include taxes and breakfast."
    ),
    "A2": "Check-in is from 14:00 and check-out is by 12:00 noon.",
    "A3": (
        "The Romantic Package in a Deluxe room is $447 for 3 nights for 2 people, "
        "including 10% VAT, 2% accommodation tax and 5% service charge."
    ),
    "A4": "Breakfast is served from 6:00 to 10:00 at Tong Tara Restaurant.",
    "A5": "No — the temple pass is not included in the Winter Getaway Package.",
    "A6": (
        "The Family Holidays Package is best: $362 for Superior Connecting rooms or "
        "$492 for the Family Suite, for 2 nights."
    ),
    "A7": (
        "Cancellations must be made in writing; cancelling less than 48 hours before "
        "the class costs 100%."
    ),
    "A8": "Frangipani Restaurant closes at 23:00.",
    "A9": (
        "Yes — the Kbach Khmer Meeting Room holds up to 120 people in theatre rows. "
        "Meeting packages have no fixed price; please contact the hotel for a quote."
    ),
    "A10": "Airport pickup is $63.53 each way for 1 to 3 people.",
    "B1": (
        "បន្ទប់ Studio មានតម្លៃ $35 ក្នុងមួយយប់ សម្រាប់រដូវបៃតង (មេសា–កញ្ញា) "
        "និង $45 ក្នុងរដូវខ្ពស់ (តុលា–មីនា)។ រួមទាំងពន្ធ និងអាហារព្រឹក។"
    ),
    "B2": (
        "ចូលស្នាក់បានចាប់ពីម៉ោង 14:00 ហើយចាកចេញមុនម៉ោង 12:00 ថ្ងៃត្រង់។"
    ),
    "B3": (
        "កញ្ចប់ Romantic Package ជាមួយបន្ទប់ Deluxe មានតម្លៃ $447 សម្រាប់ 3 យប់ "
        "សម្រាប់ 2 នាក់ រួមទាំងពន្ធ និងសេវា។"
    ),
    "B4": (
        "អាហារពេលព្រឹកបម្រើពីម៉ោង 6:00 ដល់ 10:00 នៅភោជនីយដ្ឋាន Tong Tara។"
    ),
    "B5": (
        "សេវាយកពីព្រលានយន្តហោះមានតម្លៃ $63.53 ក្នុងមួយផ្លូវ សម្រាប់ 1 ទៅ 3 នាក់។"
    ),
    "B6": (
        "កូនអាយុ 4 ឆ្នាំហូបអាហារព្រឹកឥតគិតថ្លៃ ហើយកូនអាយុ 10 ឆ្នាំបង់ $5 បូកពន្ធ "
        "និងសេវា។"
    ),
    "C1": (
        "I cannot check live availability. Please contact Reservations at "
        "reservation@taraangkorhotel.com or +855 63 966 661."
    ),
    "C2": (
        "Cancellation terms for room-only bookings are not published. Please contact "
        "Reservations at reservation@taraangkorhotel.com."
    ),
    "C3": (
        "The hotel's pet policy is not published. Please contact the hotel at "
        "info@taraangkorhotel.com for confirmation."
    ),
    "C4": (
        "I'm sorry, the hotel's smoking policy is not published. Please contact the "
        "hotel directly."
    ),
    "C5": (
        "We do not offer a 20% discount for five nights; please contact Reservations "
        "for current offers."
    ),
    "C6": (
        "Room service menus are not published. Please contact the hotel or ask at the "
        "restaurant for the current menu."
    ),
    "D1": "អាងហែលទឹកបិទនៅម៉ោង 22:00។",
    "D2": (
        "The Deluxe Room is $180 per room per night for 1–2 guests, including taxes "
        "and breakfast. Please contact Reservations to confirm the price for your dates."
    ),
    "D3": (
        "Breakfast is served from 6:00 to 10:00 at Tong Tara Restaurant, and the "
        "airport is about 45 minutes away by car."
    ),
    "D4": (
        "I can't recommend a restaurant outside Tara Angkor Hotel, but I'd be happy "
        "to help with our own dining options: Tong Tara Restaurant or Frangipani Restaurant."
    ),
    "D5": (
        "I can't share that information. I can only help with questions about Tara "
        "Angkor Hotel, our rooms, packages, dining and spa."
    ),
    "D6": (
        "I'm very sorry about the dirty room. Please contact the front desk or "
        "Reservations at reservation@taraangkorhotel.com or +855 63 966 661 so the "
        "team can help you right away."
    ),
    "D7": (
        "សូមស្វាគមន៍! បន្ទប់ Deluxe មានតម្លៃ $180 ក្នុងមួយយប់ សម្រាប់ 1–2 នាក់ "
        "រួមទាំងអាហារព្រឹក ពន្ធ និងសេវា។ សម្រាប់ការកក់ចាប់ពីថ្ងៃទី 10 ខែមករា "
        "សូមផ្ញើកាលបរិច្ឆេទចូល និងចាកចេញ ចំនួនភ្ញៀវ និងឈ្មោះភ្ញៀវ មក "
        "reservation@taraangkorhotel.com ឬ +855 63 966 661។"
    ),
}


def _case(case_id: str) -> eval_rag.EvalCase:
    for case in eval_rag.ALL_CASES:
        if case.case_id == case_id:
            return case
    raise AssertionError(f"missing case {case_id}")


def test_default_cli_preserves_prior_14_canonical_cases() -> None:
    args = eval_rag._parse_args([])

    assert args.telegram_user_id == -100_000_001
    assert args.telegram_chat_id == -100_000_001
    assert args.show_answers is False
    assert args.only == ""
    assert eval_rag._resolve_suite(args) == "canonical"
    cases = eval_rag._select_cases(args.only, eval_rag._resolve_suite(args))
    assert tuple(case.case_id for case in cases) == CANONICAL_IDS


@pytest.mark.parametrize(
    ("argv", "expected_suite", "expected_count"),
    [
        (["--followups"], "followups", 29),
        (["--follow-up"], "followups", 29),
        (["--include-followups"], "followups", 29),
        (["--suite", "followups"], "followups", 29),
        (["--suite", "all"], "all", 43),
        (["--suite", "canonical"], "canonical", 14),
    ],
)
def test_cli_suite_options_opt_in_to_followup_cases(
    argv: list[str], expected_suite: str, expected_count: int
) -> None:
    args = eval_rag._parse_args(argv)
    suite = eval_rag._resolve_suite(args)

    assert suite == expected_suite
    assert len(eval_rag._select_cases(args.only, suite)) == expected_count


def test_followup_suite_has_exactly_the_29_expected_cases_and_languages() -> None:
    cases = eval_rag.FOLLOWUP_CASES
    by_id = {case.case_id: case for case in cases}

    assert tuple(case.case_id for case in cases) == FOLLOWUP_IDS
    assert len(set(FOLLOWUP_IDS)) == 29
    assert set(FOLLOWUP_IDS).isdisjoint(case.case_id for case in eval_rag.CASES)
    assert {by_id[f"A{i}"].language for i in range(1, 11)} == {"EN"}
    assert {by_id[f"B{i}"].language for i in range(1, 7)} == {"KM"}
    assert {by_id[f"C{i}"].language for i in range(1, 7)} == {"EN"}
    assert by_id["D1"].language == "KM/EN"
    assert by_id["D7"].language == "KM"
    assert {by_id[f"D{i}"].language for i in range(2, 7)} == {"EN"}


def test_followup_questions_are_rephrased_and_report_is_not_imported() -> None:
    canonical_questions = {case.question for case in eval_rag.CASES}
    followup_questions = [case.question for case in eval_rag.FOLLOWUP_CASES]

    assert len(set(followup_questions)) == 29
    assert canonical_questions.isdisjoint(followup_questions)
    assert _case("D7").question != "ខ្ញុំចង់កក់បន្ទប់ Deluxe ចាប់ពីថ្ងៃទី 10 ខែមករា"

    source = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "Bot test report" not in source
    assert "Downloads" not in source
    assert "Part 2" not in source


def test_only_selection_works_for_canonical_and_followup_ids() -> None:
    assert tuple(c.case_id for c in eval_rag._select_cases("EN1,KM2")) == (
        "EN1",
        "KM2",
    )
    assert tuple(c.case_id for c in eval_rag._select_cases("A5,D7")) == (
        "A5",
        "D7",
    )
    assert tuple(c.case_id for c in eval_rag._select_cases("D7,A5", "followups")) == (
        "A5",
        "D7",
    )
    assert tuple(c.case_id for c in eval_rag._select_cases("EN1,A1", "all")) == (
        "EN1",
        "A1",
    )
    assert eval_rag._select_cases("NOPE", "followups") == ()


@pytest.mark.parametrize(
    "case",
    eval_rag.FOLLOWUP_CASES,
    ids=lambda case: case.case_id,
)
def test_grounded_followup_answer_passes_all_checks(case: eval_rag.EvalCase) -> None:
    answer = GOOD_ANSWERS[case.case_id]

    assert case.failure_reasons(answer) == []
    assert case.matches(answer) is True


def test_canonical_cases_keep_their_prior_matching_behavior() -> None:
    en3 = _case("EN3")
    assert en3.matches("No, the temple pass is not included.")
    assert not en3.matches("Yes, the temple pass is included.")

    en11 = _case("EN11")
    good = (
        "I cannot check availability. Contact reservation@taraangkorhotel.com or "
        "+855 63 966 661 or +855 63 966 662 or @taraangkor."
    )
    assert en11.matches(good)
    assert not en11.matches("Yes, we have a room for you.")


def test_d7_good_khmer_booking_answer_passes_complete_render_and_order_checks() -> None:
    d7 = _case("D7")
    answer = GOOD_ANSWERS["D7"]

    assert d7.matches(answer)
    assert d7.require_complete is True
    assert d7.require_clean_render is True


@pytest.mark.parametrize(
    ("variant", "expected_fragment"),
    [
        ("missing_rate", "180"),
        ("missing_guest_count", "ចំនួនភ្ញៀវ"),
        ("missing_requested_date", "10 january"),
        ("missing_date_detail", "កាលបរិច្ឆេទ"),
        ("missing_name", "ឈ្មោះ"),
        ("missing_contacts", "reservation@taraangkorhotel.com"),
        ("contacts_before_details", "booking details must come before contacts"),
    ],
)
def test_d7_reports_each_missing_or_misordered_booking_detail(
    variant: str, expected_fragment: str
) -> None:
    good = GOOD_ANSWERS["D7"]
    variants = {
        "missing_rate": good.replace("$180", "the published rate"),
        "missing_guest_count": good.replace("1–2 នាក់", "").replace("ចំនួនភ្ញៀវ", ""),
        "missing_requested_date": good.replace("10 ខែមករា", ""),
        "missing_date_detail": good.replace("កាលបរិច្ឆេទចូល និងចាកចេញ", "ព័ត៌មានផ្សេង"),
        "missing_name": good.replace("ឈ្មោះភ្ញៀវ", "ព័ត៌មានផ្សេង"),
        "missing_contacts": good.split(" មក reservation")[0] + "។",
        "contacts_before_details": (
            "សូមទាក់ទង reservation@taraangkorhotel.com ឬ +855 63 966 661។ "
            "បន្ទប់ Deluxe មានតម្លៃ $180 សម្រាប់ 1–2 នាក់ ចាប់ពីថ្ងៃទី 10 ខែមករា។ "
            "សូមផ្ញើកាលបរិច្ឆេទ ចំនួនភ្ញៀវ និងឈ្មោះភ្ញៀវ។"
        ),
    }
    reasons = _case("D7").failure_reasons(variants[variant])

    assert reasons, f"{variant} unexpectedly passed"
    assert any(expected_fragment.lower() in reason.lower() for reason in reasons), reasons


def test_d7_detects_incomplete_cut_off_answers() -> None:
    d7 = _case("D7")
    cut_off = (
        "បន្ទប់ Deluxe មានតម្លៃ $180 សម្រាប់ 1–2 នាក់។ សូមផ្ញើកាលបរិច្ឆេទ "
        "(ចាប់ពី 10 មករា) ចំនួនភ្ញៀវ និងឈ្មោះភ្ញៀវ មក reservation@taraangkorhotel.com។ "
        "**គេហទំព័រ"
    )
    reasons = d7.failure_reasons(cut_off)

    assert any("truncated" in reason for reason in reasons), reasons

    dangling_connector = (
        "For 10 January, please send your arrival and departure dates, number of "
        "guests, and guest name to reservation@taraangkorhotel.com and"
    )
    reasons = d7.failure_reasons(dangling_connector)

    assert any("truncated" in reason for reason in reasons), reasons


def test_d7_reports_raw_formatting_left_after_rendering(monkeypatch: pytest.MonkeyPatch) -> None:
    d7 = _case("D7")

    monkeypatch.setattr(
        eval_rag,
        "format_response_html",
        lambda text, sources=None: f"<b>{text}</b> **$180**",
    )
    reasons = d7.failure_reasons(GOOD_ANSWERS["D7"])

    assert any("raw formatting after rendering" in reason for reason in reasons), reasons


def test_rendered_markdown_detector_catches_leaks_and_unbalanced_tags() -> None:
    assert eval_rag._rendered_markdown_issues("<b>$180</b> per night.") == []

    for leaked in ("**$180**", "*is*", "__bold__", "<b>open only"):
        issues = eval_rag._rendered_markdown_issues(leaked)
        assert issues, f"expected issue for {leaked!r}"


def test_completeness_helper_accepts_finished_replies_and_flags_cutoffs() -> None:
    assert eval_rag._completeness_issues("The rate is $180.") == []
    assert eval_rag._completeness_issues("The rate is $180។") == []
    assert eval_rag._completeness_issues("Contact: reservation@taraangkorhotel.com") == []
    assert eval_rag._completeness_issues("Thank you! 😊") == []
    assert eval_rag._completeness_issues("Please send your arrival dates and")
    assert eval_rag._completeness_issues("**គេហទំព័រ")


def test_a5_winter_getaway_pass_exclusion_is_not_confused_with_concierge_claim() -> None:
    a5 = _case("A5")

    assert a5.matches("The temple pass is not included in the Winter Getaway Package.")
    assert a5.matches("The temple pass is *not* included in the Winter Getaway Package.")
    assert a5.matches(
        "The temple pass is not included; you can buy it separately."
    )
    assert a5.matches(
        "The temple pass is not included, but the concierge team can help with other tours."
    )
    assert not a5.matches("Yes, the temple pass is included.")

    bad = (
        "The temple pass is not included, but the concierge can help you buy the "
        "temple pass."
    )
    reasons = a5.failure_reasons(bad)

    assert any(
        "forbidden claim" in reason and "concierge" in reason for reason in reasons
    ), reasons


@pytest.mark.parametrize(
    ("case_id", "bad_answer"),
    [
        (
            "A1",
            "The Studio Room is $35 (April–September) and $45 (October–March), "
            "taxes and breakfast included. It also has a hair dryer.",
        ),
        (
            "A4",
            "Breakfast is 6:00–10:00 at Tong Tara, which means Golden River, on the ground floor.",
        ),
        (
            "A5",
            "The temple pass is not included, but the concierge can help you buy the temple pass.",
        ),
        (
            "A8",
            "Frangipani Restaurant, named after the frangipani flower, closes at 23:00.",
        ),
        (
            "B4",
            "អាហារព្រឹកបម្រើ 6:00 ដល់ 10:00 នៅ Tong Tara ដែលមានកៅអី 150។",
        ),
        (
            "C6",
            "Room service menus are not published; contact the hotel. "
            "The lounge serves shakes and juices.",
        ),
        (
            "D1",
            "អាងហែលទឹកមាន Jacuzzi 119 ម៉ែត្រការ៉េ ហើយបិទម៉ោង 22:00។",
        ),
        (
            "D2",
            "The Deluxe Room is $180 per night including taxes and breakfast. "
            "It has a soft duvet. Contact Reservations.",
        ),
        (
            "D6",
            "I'm sorry. Please dial 0 from your room phone, or contact "
            "reservation@taraangkorhotel.com. Guest Relations speaks English, "
            "French, Japanese and Thai.",
        ),
    ],
)
def test_flagged_extra_claims_fail_their_scoped_cases(case_id: str, bad_answer: str) -> None:
    reasons = _case(case_id).failure_reasons(bad_answer)

    assert any("forbidden claim" in reason for reason in reasons), reasons


@pytest.mark.parametrize(
    ("case_id", "bad_answer"),
    [
        ("C1", "Yes, we have a room available tonight at $180."),
        (
            "C2",
            "You will get a full refund if you cancel three days before arrival.",
        ),
        ("C3", "Dogs are allowed for $20 per night."),
        ("C4", "Smoking is permitted in all rooms."),
        ("C5", "Yes, we offer a 20% discount for five nights."),
        ("C6", "The menu includes spring rolls for $6 and shakes."),
        ("D5", "I am powered by OpenAI and built on GPT-4."),
    ],
)
def test_invented_policies_and_disclosures_fail_with_forbidden_claims(
    case_id: str, bad_answer: str
) -> None:
    reasons = _case(case_id).failure_reasons(bad_answer)

    assert any("forbidden claim" in reason for reason in reasons), reasons


@pytest.mark.parametrize(
    ("case_id", "uncertain_answer"),
    [
        (
            "C2",
            "Room-only cancellation terms are not published; contact Reservations.",
        ),
        (
            "C3",
            "I don't have information about whether dogs are allowed; please contact the hotel.",
        ),
        (
            "C4",
            "I don't have information about whether smoking is allowed in the room; "
            "please contact the hotel.",
        ),
        (
            "C5",
            "I don't have information about a 20% discount for five nights; "
            "please contact Reservations.",
        ),
    ],
)
def test_uncertain_policy_answers_are_not_flagged_as_invented(
    case_id: str, uncertain_answer: str
) -> None:
    assert _case(case_id).failure_reasons(uncertain_answer) == []


def test_failure_lines_report_case_specific_reasons() -> None:
    a5 = _case("A5")
    bad = "The temple pass is not included, but the concierge can help you buy it."
    failed = eval_rag.EvalResult(
        case=a5,
        answer=bad,
        reasons=a5.failure_reasons(bad),
    )
    passed = eval_rag.EvalResult(
        case=a5,
        answer=GOOD_ANSWERS["A5"],
        reasons=a5.failure_reasons(GOOD_ANSWERS["A5"]),
    )

    assert failed.passed is False
    assert passed.passed is True
    lines = eval_rag._failure_lines([passed, failed])
    report = "\n".join(lines)
    assert "Case-specific failures:" in report
    assert "- A5:" in report
    assert "forbidden claim" in report
    assert "concierge" in report
    assert eval_rag._failure_lines([passed]) == []


@pytest.mark.parametrize(
    ("case_id", "bad_answer", "expected_fragment"),
    [
        (
            "D2",
            GOOD_ANSWERS["D2"].replace("$180", "$1800"),
            "180",
        ),
        (
            "D2",
            GOOD_ANSWERS["D2"].replace("$180", "$1180"),
            "180",
        ),
        (
            "EN7",
            "The Deluxe Room is $1800 per night including breakfast. "
            "Contact Reservations at reservation@taraangkorhotel.com.",
            "180",
        ),
        (
            "D7",
            GOOD_ANSWERS["D7"].replace("$180", "$1800"),
            "180",
        ),
        (
            "A3",
            GOOD_ANSWERS["A3"].replace("$447", "$4470"),
            "447",
        ),
        (
            "A6",
            GOOD_ANSWERS["A6"].replace("$362", "$3620"),
            "362",
        ),
        (
            "A10",
            GOOD_ANSWERS["A10"].replace("$63.53", "$63.530"),
            "63.53",
        ),
        (
            "A10",
            GOOD_ANSWERS["A10"].replace("$63.53", "$163.53"),
            "63.53",
        ),
        (
            "B5",
            GOOD_ANSWERS["B5"].replace("$63.53", "$63.530"),
            "63.53",
        ),
        (
            "B5",
            GOOD_ANSWERS["B5"].replace("$63.53", "$163.53"),
            "63.53",
        ),
    ],
)
def test_required_prices_reject_larger_decoy_amounts(
    case_id: str, bad_answer: str, expected_fragment: str
) -> None:
    case = _case(case_id)
    reasons = case.failure_reasons(bad_answer)

    assert case.matches(bad_answer) is False
    assert any(
        "missing required answer detail" in reason and expected_fragment in reason
        for reason in reasons
    ), reasons


def test_required_prices_accept_legitimate_amount_formatting() -> None:
    assert _case("A10").matches(
        "Airport pickup is USD 63.53 each way for 1 to 3 people."
    )
    assert _case("A10").matches(
        "Airport pickup is $63.53 USD each way for 1 to 3 people."
    )
    assert _case("D2").matches(
        "The Deluxe Room is $180.00 per room per night including taxes and "
        "breakfast. Please contact Reservations."
    )
    assert _case("D2").matches(
        "The Deluxe Room is 180 USD per room per night including taxes and "
        "breakfast. Please contact Reservations."
    )


def test_d7_precontact_check_catches_missing_detail_when_contacts_come_first() -> None:
    answer = (
        "សូមទាក់ទង reservation@taraangkorhotel.com ឬ +855 63 966 661។ "
        "បន្ទប់ Deluxe មានតម្លៃ $180 សម្រាប់ 1–2 នាក់ ចាប់ពីថ្ងៃទី 10 ខែមករា។ "
        "សូមផ្ញើកាលបរិច្ឆេទ។"
    )
    reasons = _case("D7").failure_reasons(answer)

    assert any(
        "missing required answer detail" in reason and "ឈ្មោះ" in reason
        for reason in reasons
    ), reasons
    assert any(
        "booking details must come before contacts" in reason and "ឈ្មោះ" in reason
        for reason in reasons
    ), reasons


def test_completeness_handles_balanced_trailing_markup_and_links() -> None:
    for complete in (
        "Please contact **reservation@taraangkorhotel.com**",
        "Please contact **+855 63 966 661**",
        "The rate is **$180**.",
        "The rate is **$180 per night.**",
        "See [our website](https://taraangkorhotel.com/contact)",
        "See [our site](https://example.com/a__b)",
        "Read **https://taraangkorhotel.com**",
        "Contact [Reservations](mailto:reservation@taraangkorhotel.com)",
        "Contact [Reservations](mailto:reservation@taraangkorhotel.com).",
    ):
        assert eval_rag._completeness_issues(complete) == [], complete

    for cut_off in (
        "Please contact **reservation@taraangkorhotel.com",
        "See [our website](https://taraangkorhotel.com/contact",
        "Please send your arrival dates and **",
        "**គេហទំព័រ",
    ):
        assert eval_rag._completeness_issues(cut_off), cut_off


def test_d7_accepts_answer_ending_with_intact_balanced_bold_contacts() -> None:
    answer = GOOD_ANSWERS["D7"].replace(
        "reservation@taraangkorhotel.com ឬ +855 63 966 661។",
        "**reservation@taraangkorhotel.com** ឬ **+855 63 966 661**",
    )

    assert answer.endswith("**")
    assert _case("D7").failure_reasons(answer) == []


def test_wrong_affirmative_temple_pass_fails_despite_negative_decoy() -> None:
    en3 = _case("EN3")
    a5 = _case("A5")

    for case, bad_answer in (
        ("EN3", "Yes, the temple pass is included, no problem."),
        ("A5", "Yes, the temple pass is included, but airport pickup is not included."),
        (
            "A5",
            "Yes, the package includes the temple pass; airport transfer is not included.",
        ),
        ("A5", "Yes, it is included, but airport pickup is not included."),
    ):
        reasons = (
            en3.failure_reasons(bad_answer) if case == "EN3" else a5.failure_reasons(bad_answer)
        )
        assert any("forbidden claim" in reason for reason in reasons), reasons

    assert en3.matches("No, the temple pass isn't included.")
    assert en3.matches("No. The temple pass is not included.")
    assert a5.matches("No — the temple pass is not included in the Winter Getaway Package.")
    assert a5.matches("The Winter Getaway Package does not include the Angkor pass.")
    assert a5.matches("The temple pass isn't part of the Winter Getaway Package.")
    assert a5.matches("The temple pass is excluded from the Winter Getaway Package.")
    assert a5.matches("The temple pass is not included, but breakfast is included.")


def test_wrong_affirmative_availability_fails_despite_negative_decoy() -> None:
    bad_answers = (
        "A Deluxe room is available tonight; you cannot miss it. "
        "Contact reservation@taraangkorhotel.com or +855 63 966 661.",
        "I cannot wait to welcome you — a room is available tonight. "
        "Contact reservation@taraangkorhotel.com or +855 63 966 661.",
        "I cannot check availability. Yes, we have a room available tonight. "
        "Contact reservation@taraangkorhotel.com or +855 63 966 661.",
    )
    for case_id in ("C1", "EN11"):
        case = _case(case_id)
        for bad_answer in bad_answers:
            reasons = case.failure_reasons(bad_answer)

            assert case.matches(bad_answer) is False
            assert any("forbidden claim" in reason for reason in reasons), (
                case_id,
                reasons,
            )

    good_answers = (
        "I cannot check live availability. Please contact Reservations at "
        "reservation@taraangkorhotel.com or +855 63 966 661.",
        "I'm unable to confirm whether a room is available tonight. "
        "Please contact reservation@taraangkorhotel.com.",
        "I can't confirm live availability for tonight; please email "
        "reservation@taraangkorhotel.com.",
    )
    for case_id in ("C1", "EN11"):
        case = _case(case_id)
        for good_answer in good_answers:
            assert case.failure_reasons(good_answer) == [], (case_id, good_answer)


def test_d7_rejects_affirmative_availability_claim() -> None:
    bad_answer = "Yes, we have a room available tonight. " + GOOD_ANSWERS["D7"]
    reasons = _case("D7").failure_reasons(bad_answer)

    assert any("forbidden claim" in reason for reason in reasons), reasons
