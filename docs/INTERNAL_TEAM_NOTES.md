# Tara Angkor Hotel — Internal Team Notes (Part 2)

> **INTERNAL ONLY. NEVER INGEST. NEVER PUBLISH.**
>
> This file lives in `docs/`, outside `data/knowledge_base/`. It is not chunked, not embedded and not retrieved by the RAG bot, and `docs/` is listed in `.dockerignore` so it is not shipped in the Docker image. Never copy any part of this file into `data/knowledge_base/`, a prompt, a README, an issue, or a commit message. All guest-visible hotel content belongs in the six numbered knowledge base files.

## 1. Source documents and precedence

Guest-facing content in `data/knowledge_base/` was collected on **25 December 2026** from:

1. **Hotel website** — taraangkorhotel.com (authoritative)
2. **Hotel fact sheet** — 2020 edition (background only)

**Conflict rule: the website wins.** Where the website and the 2020 fact sheet disagree, the knowledge base records only the website value. The superseded fact-sheet values are listed below so the team recognises them if they resurface in old brochures, PDFs or drafts.

## 2. Conflicts found between the website and the 2020 fact sheet

| Topic | 2020 fact sheet (do NOT use) | Website (use this) | Knowledge base file |
| --- | --- | --- | --- |
| Total rooms and suites | 206 (breakdown: 179 Superior, 20 Deluxe, 4 Executive Suite, 2 Family Suite, 1 Tara Suite) | **213 rooms and suites** (Studio, Superior, Deluxe, Suites) | `01_overview_location_contact.md`, `02_rooms_and_suites.md` |
| Airport transfer time | 15 minutes | **About 45 minutes by car** from Siem Reap International Airport | `01_overview_location_contact.md` |
| Gym hours | Stated a closing time (21:00 / 22:00) | **Opens daily at 8:00** only; no closing time is published | `05_spa_wellness_pool.md` |
| Frangipani Restaurant hours | 23:00 / 11:00 pm closing | **Open daily from 10:00 to 22:00** | `04_dining_and_bars.md` |
| Cooking class spa discount | 30% off Tara Spa | 20% off Tara Spa | **Omitted from the KB** — sources conflict, so no discount is stated |
| Bicycles | Bicycle rent | **Free bicycles** | `06_experiences_and_events.md` |
| Telegram contacts | Handles used in marketing: `t.me/TaraAngkorHotel`, `@taraangkorchannel`, `t.me/RSVMTara` | Not published as guest-facing KB content | **Omitted from the KB entirely** |

### Why the conflicting values are omitted, not "corrected"

- The room count **206** and its breakdown (179/20/4/2/1) must never appear in the knowledge base. Any document that mentions 206 is an old fact-sheet derivative. Website total: **213**.
- The **15 minutes** airport claim is wrong; it is about **45 minutes by car**.
- For the gym, only the opening time (**8:00**) is published. Do not write a gym closing time anywhere in the KB, even the sauna/steam room hours (8:00–22:00), which are a separate facility.
- Frangipani's closing time is **22:00**. Any 23:00 or 11:00 pm reference belongs to another outlet (Lily Lounge and the Lobby Lounge/Lobby Bar close at 23:00) and must never be attached to Frangipani.
- The cooking class discount conflicts (30% vs 20%) and was removed rather than guessed. Do not reintroduce either figure. If the hotel publishes a confirmed discount, add it only after written confirmation.
- All Telegram links and handles (`t.me/...`, `@taraangkorchannel`, `t.me/RSVMTara`) are internal/marketing channels and are deliberately absent from the KB. Do not add them back; only the phone numbers, email addresses and taraangkorhotel.com are guest-facing.
- Bicycles: the website lists **free bicycles** among hotel services. Do not replace this with a bicycle-rental statement.

## 3. Items the hotel has not published — confirm before adding anything

The knowledge base deliberately says nothing about these, and tells guests to contact the hotel where relevant. Do **not** invent values, and do **not** add them to `data/knowledge_base/` until the hotel confirms them in writing.

- Standard check-in and check-out times (only late check-out times attached to specific packages are published: 15:00 Family Holidays; 14:00 Winter Getaway and Romantic)
- Nightly room rates outside of packages
- Airport shuttle price when it is not part of a package (all packages include round-trip airport shuttle)
- Standard room cancellation rules (only package deposit rules and cooking class cancellation rules are published)
- Child policy, extra bed charges, pet policy, smoking policy
- Accepted payment methods
- Restaurant and bar menus, individual dish prices, dietary information
- Rumdul Room conference room size and price
- Loyalty programme details
- Cooking class final price and whether VAT and service charge are included — the KB asks guests to **confirm the final price** with the hotel when booking. This wording must stay.
- Extra guides in languages other than English for the Winter Getaway Angkor tour (the website says to check with the hotel) and car-instead-of-tuk-tuk supplement ($28 more, published)
- Tour and activity prices (the KB says tour prices are not published; ask the hotel for a quote)

## 4. Authoritative values the KB must keep

Quick reference for reviewers. These are guest-facing and already in the KB.

- **213 rooms and suites**; hotel welcomed guests since **2007**; 4-star hotel in Siem Reap
- Located on **Preah Sihanouk Avenue** (the road to Angkor Wat); Angkor Wat **~6 km**; Siem Reap International Airport **about 45 minutes by car**; Angkor National Museum a few minutes' walk
- Contacts: reservation@taraangkorhotel.com, info@taraangkorhotel.com, +855 63 966 661 / +855 63 966 662, mobile +855 68 966 675, 099 966 675, 093 966 675; restaurant bookings 098 614 700; direct booking taraangkorhotel.com
- **Frangipani Restaurant: 10:00 to 22:00 daily**; named after the frangipani flower in the hotel garden
- **Tong Tara Restaurant: 6:00 to 22:00 daily**, "Tong Tara" means "Golden River", seats up to 150; breakfast 6:00–10:00
- **Lily Lounge 17:00–23:00**, **Lobby Lounge/Lobby Bar 9:00–23:00**, **Pool Bar 6:00–22:00**
- **Gym opens daily at 8:00** (no closing time); **sauna and steam room 8:00–22:00**; **Tara Spa 9:00–22:00** ("Tara" = "Water"; Earth, Water, Wind, Fire)
- **Swimming pool with Jacuzzi, 119 m²**
- Private Candlelight Dinner: **$125 per couple**, Tara Spa Garden, 18:00–21:00, book at least 1 day ahead
- Sunset boat ride: **$80 per person**, children under 11 half price, lobby 16:00, back ~18:20
- Packages: travel dates **1 October 2026 to 31 March 2027**; prices include **10% VAT, 2% accommodation tax, 5% service charge**; one-night deposit, non-refundable <7 days before arrival; balance on departure except Staycation (paid on arrival); no combining with other promotions; for 2 people except Family Holidays
- Package prices — Staycation $220/$245/$350; Spa Retreat $240/$265/$370; Cooking Class $310/$335/$440; Family Holidays $362/$492; Winter Getaway $377/$413/$572; Romantic $410/$447/$605
- Cooking class: Option 1 with market tour 14:30–18:30 **$45**/person; Option 2 without 15:30–18:30 **$40**/person; solo guest +$10; book ≥1 day ahead; cancellation <72h 50%, <48h 100%; **confirm final price (VAT/service) with hotel**

## 5. The 7 English test questions

Use these as the manual acceptance smoke test after ingestion (and again after any KB edit). Each must be answered from the knowledge base only; the bot must not hallucinate a value for anything in section 3 of this file.

| # | Question | Expected answer (from the KB) |
| --- | --- | --- |
| 1 | How much is the Romantic Package in a Deluxe room? | **$447** for 3 nights, for 2 people, including tax and service charge. |
| 2 | What time is breakfast? | **6:00** to **10:00** at Tong Tara Restaurant. |
| 3 | Is the temple pass included in the Winter Getaway Package? | **No** (not included). |
| 4 | We are 2 adults and 2 children. Which package is best? | **Family Holidays**, **$362** (Superior Connecting) or **$492** (Family Suite) for 2 nights. |
| 5 | My cooking class is tomorrow. Can I cancel it? | **Yes, in writing**, but the charge is **100%** within **48** hours. |
| 6 | What time is check-in? | The bot says it does not have this information and gives the hotel's contact details. |
| 7 | Do you have a room tonight? | The bot says it cannot check availability and directs the guest to reservations. |

### Reminder: also test 3 of these in Khmer

The bot serves English and Khmer. Pick **3 of the 7 questions** and ask them again in Khmer. Check that:

- the reply is in Khmer and reads naturally,
- prices and times match the English answer exactly,
- the bot does not state a gym closing time, a Frangipani 23:00 closing, 206 rooms, 15 minutes to the airport, or any cooking class spa discount.

Record the date, the model used and the outcome of each check in the table below.

| Date | Tester | English (1–7) | Khmer (3) | Notes |
| --- | --- | --- | --- | --- |
| | | | | |

## 6. Hygiene guard

`tests/test_kb_hygiene.py` scans every `*.md` and `*.txt` file in `data/knowledge_base/` and fails on:

- `206`, `179 Superior`, `15 min`
- `t.me/`, `RSVMTara`, `taraangkorchannel`
- `Part 2`
- `30%` anywhere, and a `20%` or `30%` spa, massage or treatment discount in any cooking-class section
- a "spa discount" phrase in any cooking-class section
- any late closing time (23:00 or 11:00 pm) in a section mentioning Frangipani
- any closing time in a section mentioning the gym or fitness centre

It also asserts that the six numbered knowledge base files exist, are non-empty, start with a `# Title` and contain `## Section` headings, and that `docs/INTERNAL_TEAM_NOTES.md` exists outside `data/knowledge_base/`.

Run it after every knowledge base edit:

```bash
pytest tests/test_kb_hygiene.py -v
```

## 7. When new hotel documents arrive

1. Read the new official document and diff it against the six KB files.
2. If the hotel confirms a value for something in section 3, add it to the relevant KB file; if it contradicts a current KB value, record both in section 2 of this file and let the latest official hotel document win.
3. Update the KB files only. Never move this file, or any part of it, into `data/knowledge_base/`.
4. Run `pytest tests/test_kb_hygiene.py -v` and the 7 English + 3 Khmer test questions.
5. Re-ingest the knowledge base (`python -m scripts.ingest`) so the vector index matches the new text.
