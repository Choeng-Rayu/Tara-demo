# Tara Angkor Hotel — Internal Team Notes (Part 2)

> **INTERNAL ONLY. NEVER INGEST. NEVER PUBLISH.**
>
> This file lives in `docs/`, outside `data/knowledge_base/`. It is not chunked, not embedded and not retrieved by the RAG bot, and `docs/` is listed in `.dockerignore` so it is not shipped in the Docker image. Never copy any part of this file into `data/knowledge_base/`, a prompt, a README, an issue, or a commit message. All guest-visible hotel content belongs in the six numbered knowledge base files.

_Last updated: 27 December 2026 — KB limited to Part 1 of the 26 December 2026 guest information; details flagged in the 26 December bot test report removed._

## 1. Source documents and precedence

Guest-facing content in `data/knowledge_base/` follows the **26 December 2026 updated guest information** — `Tara_Angkor_guest_information_for_chatbot_demo_26_Dec_2026 (2).docx` (the version with the Studio Room season months). It **replaces the 25 December 2026 version** of that document. **Only facts stated in Part 1 of that document are in the knowledge base.**

The 26 December 2026 document was consolidated from the following; those upstream sources are not KB sources in their own right:

| Source | Date | Role |
| --- | --- | --- |
| Tara Angkor Hotel website — taraangkorhotel.com | current | **not a direct KB source**; website details enter the KB only where Part 1 of the 26 Dec 2026 document states them. Website-only descriptions (for example the Sustainability and Environment programme) were removed on 27 Dec 2026 (section 2.4) |
| 2020 hotel fact sheet (`Hotel Fact Sheet English.pdf`) | old | **not a direct KB source**; fact-sheet details enter the KB only where Part 1 states them (section 2.2). Other fact-sheet details were removed on 27 Dec 2026 (section 2.4) |
| Rate tariff 2025–2027 | received 25 Dec 2026 | room rates, taxes, extra bed, baby cot |
| Hotel brochure | received 25 Dec 2026 | room and package descriptions |
| Meeting room package | received 25 Dec 2026 | meeting rooms, capacities, packages, equipment |
| Hotel answers | 25 Dec 2026 | room count, closing times, Telegram contacts, suite sizes, pool bar hours, etc. |
| Hotel further answers | 26 Dec 2026 | cooking class price + tax/service, cooking-class Tara Spa discount, Studio Room seasons |

**Precedence rule: the latest official hotel guest information wins, and only its Part 1 enters the knowledge base.** Where sources disagree, the knowledge base records only the value from the latest official hotel document. Details that are not stated in Part 1 — even if they appear on the hotel website, in the 2020 fact sheet, in a rate tariff, brochure or meeting package, in an earlier document version, or in general knowledge — are **not** added to the knowledge base. **Part 2 of the source document stays internal**: the conflict list, the "not published" list and the test questions are for the team only and are never loaded into the knowledge base or the bot's prompt.

## 2. What changed and how conflicts were resolved

### 2.1 Now published or changed — exact current values

Use these exact values in the knowledge base. Every one of them was missing, wrong or conflicting before 26 December 2026.

| Topic | Current value (26 Dec 2026) | KB file |
| --- | --- | --- |
| Studio Room rate | **$35 per room per night in green season (April to September)** and **$45 in high season (October to March)** | `02_rooms_and_suites.md` |
| Airport pickup without a package | **$63.53 each way for 1 to 3 people** | `02_rooms_and_suites.md` |
| Child breakfast and sharing a bed | **$5 plus tax and service for children under 12** (charged whether or not they eat it); **free for children under 5**; **children under 12 sharing a bed with parents stay free, up to 2 children per room** | `02_rooms_and_suites.md` |
| Cooking class price | **$45 (Option 1, with market tour) and $40 (Option 2, without market tour) per person plus tax and service** — answered 26 Dec 2026 | `06_experiences_and_events.md` |
| Cooking-class Tara Spa discount | **30% off at Tara Spa** for guests who take the cooking class — confirmed | `06_experiences_and_events.md` |
| Meeting packages | **No fixed price — guests ask the hotel for a quote.** Full room sizes, capacities, package contents and equipment are now published | `06_experiences_and_events.md` |
| Room rates without a package | **Superior $140, Deluxe $180, Executive Suite $200, Family Suite $240, Tara Suite $280** per room per night; **Studio $35 / $45** (seasonal, see above). Prices are for **1–2 guests** and include **10% government tax, 2% accommodation tax** and **international buffet breakfast**. **Extra bed $35; baby cot free.** Published prices can change without notice; reservations confirm the price for the guest's dates; group prices through the sales department | `02_rooms_and_suites.md` |
| Check-in / check-out | **Check-in from 14:00; check-out by 12:00 noon; a reserved room is held until 18:00**; some packages include a later check-out | `02_rooms_and_suites.md` (`## Check-in, check-out, children and payment`) |
| Payment methods | **American Express, Visa, MasterCard, JCB** | `02_rooms_and_suites.md` (`## Check-in, check-out, children and payment`) |
| Frangipani closing time | **23:00 confirmed** — open daily **10:00–23:00** | `04_dining_and_bars.md` |
| Gym and pool closing times | **Gym and pool close at 22:00 (confirmed)**: gym **8:00–22:00**, **free for hotel guests**; **pool closes 22:00** (has a Jacuzzi); **sauna and steam room 8:00–22:00** | `05_spa_wellness_pool.md` |
| Telegram contacts | **Front desk `@taraangkor`**; **hotel channel `@taraangkorchannel` (`t.me/taraangkorchannel`)** — confirmed. The website link **`t.me/TaraAngkorHotel` does NOT work and must never be used**. **`RSVMTara` is internal and must never appear** | `01_overview_location_contact.md` |
| Mobile number added | **070 966 675** joins `+855 68 966 675`, `099 966 675` and `093 966 675` | `01_overview_location_contact.md` |

### 2.2 Provenance — comes only from the 2020 fact sheet

Per Part 2 of the 26 Dec 2026 document, these guest-facing values have **no other source than the 2020 fact sheet**. They are in the knowledge base **because Part 1 of the 26 Dec 2026 document states them**; other fact-sheet details that Part 1 does not state are excluded (section 2.4). If a later hotel document contradicts them, the newer document wins and the old value moves to section 2.3.

- **Suite sizes**: Family Suite **75 m²**, Tara Suite **115 m²**
- **Pool Bar hours**: **6:00–22:00**
- **Poolside capacity**: up to **90** people for a buffet or set dinner, up to **120** people for cocktails
- **Iron and ironing board** available on request
- **The "other services" list**: room service, laundry and dry cleaning, concierge, tour desk, currency exchange, gift shop, business centre, valet parking, babysitting, doctor on call, free bicycles

### 2.3 Stale values — never reintroduce

| Stale value (do NOT use) | Correct current value |
| --- | --- |
| 206 rooms | **213 rooms and suites** |
| 179 Superior | No room-count breakdown is published: Studio, Superior, Deluxe and Suites |
| Airport 15 minutes | **About 45 minutes by car** |
| Frangipani closes 22:00 | **Frangipani closes 23:00** (open 10:00–23:00) |
| "Gym has no closing time" / gym closing time not published | **Gym 8:00–22:00**, free for hotel guests |
| 20% off Tara Spa for cooking-class guests | **30% off Tara Spa** (confirmed) |
| "Confirm the final price" (cooking class VAT/service) | **$45 / $40 per person plus tax and service** |
| `t.me/TaraAngkorHotel` (broken link on the website) | `@taraangkor` and `@taraangkorchannel` (`t.me/taraangkorchannel`) |
| `RSVMTara` (internal reservations handle) | Never in the knowledge base |
| "Room rates, check-in times, child policy, payment methods and airport pickup price are not published" | All of these are now published — see section 2.1 |
| "Rumdul Room size and price not published" | **Rumdul Room 92.3 m²** (capacities published); meeting packages have **no fixed price** — ask the hotel for a quote |

Excluded details that Part 1 does not state (rather than values that were replaced) are in section 2.4.

### 2.4 Excluded extras flagged in the 26 December 2026 test report — historical provenance only

Paul's test report of 26 December 2026 flagged details that appeared in bot replies but are **not in the 26 December 2026 guest information (Part 1)**. They are not guest facts. They were removed from the knowledge base on 27 December 2026, or were never in it, and `tests/test_kb_hygiene.py` now forbids them.

Raw evidence checked: the three guest-information `.docx` files (25 Dec, 26 Dec, 26 Dec (2)) and the local fact-sheet PDF (`Hotel Fact Sheet English.pdf`; PDF metadata title "Fact Sheet English July", created 2011, modified 2024 — called the "2020 fact sheet" in Part 2). None of these eleven details appears in Part 1 of the 26 Dec (2) document; the only "150" there is "Tara Sunset: 150 minutes $110".

| Excluded detail | Raw local evidence found | Status |
| --- | --- | --- |
| Tong Tara seats 150 | Fact sheet hotel facilities: "Restaurant (seating up to 150)". Not in any guest-information version. | Removed from `04_dining_and_bars.md`; forbidden by tests |
| Tong Tara means "Golden River" | Fact sheet dining: `Tong Tara meaning, “Golden River”`. Not in any guest-information version. | Removed from `04_dining_and_bars.md`; forbidden by tests |
| Tong Tara on the ground floor | No match in the fact sheet, any guest-information version, or any KB commit (initial or current). Recorded only in the 26 Dec test report's reply summary. | Never in the KB; forbidden by tests |
| Jacuzzi 119 m² | Fact sheet hotel facilities: "Swimming pool with Jacuzzi (119 sqm.)". Not in any guest-information version. | Removed from `05_spa_wellness_pool.md`; forbidden by tests |
| Hair dryer | Fact sheet guest room facilities: "Hair dryer". Not in the 26 Dec Part 1 room inclusions list. | Removed from `02_rooms_and_suites.md`; forbidden by tests |
| Frangipani flower / hotel-garden namesake | Fact sheet dining: "Frangipani Restaurant named after a flower which can be seen through the hotel garden’s". Not in any guest-information version. | Removed from `04_dining_and_bars.md`; forbidden by tests |
| Dial 0 from the room phone | No match in the fact sheet, any guest-information version, or any KB commit. Recorded only in the 26 Dec test report's reply summary. | Never in the KB; forbidden by tests |
| Guest Relations languages | Fact sheet hotel services: "English/French/Japanese/Thai Guest Relations". Not in any guest-information version. | Removed from `06_experiences_and_events.md`; forbidden by tests |
| Concierge can help buy temple passes | No such sentence in the fact sheet or any guest-information version. Part 1 states "concierge" in the other-services list and, separately, "The temple pass is not included." for Winter Getaway. Recorded only in the 26 Dec test report's reply summary. | Never in the KB; the combined claim is forbidden by tests, and the two Part 1 facts stay |
| Soft / feather duvet setup | Fact sheet guest room facilities: "Soft Duvet setup for all Superior and Deluxe rooms" and "Feather Duvet setup for all our Suites". Not in any guest-information version. | Removed from `02_rooms_and_suites.md`; forbidden by tests |
| Shakes and juices | Fact sheet Lily Lounge: "a variety of cocktails, shakes and juices, many of which use the abundant local fruits", plus "finger food". Not in the 26 Dec Part 1 bar list ("Cocktails, beer, wine and light snacks."). | Removed from `04_dining_and_bars.md` (also "local fruit cocktails" and "finger food"); forbidden by tests |

Earlier notes labelled Tong Tara 150 seats, "Golden River", 119 m², Frangipani naming and "Tara" means "Water" as website-only, but the local fact-sheet PDF also contains them. Which page a reply drew on cannot be verified from local files.

Also removed on 27 December 2026 because Part 1 does not state them (same-class non-Part-1 details): `02` 220V supply/adaptors, smoke detector, international direct dialing telephone, separate shower cubicle and feather duvet; `04` Lobby Bar in the bars section and its "wine, aperitifs and cocktails" drinks list (Part 1 lists a lobby bar only as a facility and gives Lobby Lounge 9:00–23:00 with no drinks list); `05` "Tara" means "Water" and the four elements; `06` business centre "(fax, internet, photocopy, scanner)", evening turn-down and shoe shine; `01` the Sustainability and Environment programme (not in the fact sheet; the initial KB commit cited `taraangkorhotel.com/sustainability-environment/`). Tests forbid all of these.

## 3. Items the hotel has not published — do not invent

The knowledge base says nothing about these (or directs the guest to the hotel). Do **not** guess, and do **not** add them until the hotel confirms them in writing:

- **Cancellation rules for normal room bookings** (only package deposit rules and cooking class cancellation rules are published)
- **Pet and smoking rules**
- **Restaurant and room service menus**
- **How the loyalty programme works**
- **Tour and activity prices** — not published; ask the hotel for a quote
- **Meeting package fixed prices** — there is no fixed price; guests ask the hotel for a quote

## 4. Authoritative quick-reference values the KB must keep

### Hotel overview and location

- **4-star hotel** in Siem Reap, Cambodia; welcomed guests since **2007**
- **213 rooms and suites**: Studio, Superior, Deluxe and Suites
- Facilities: two restaurants, lobby bar, lounge, pool bar, swimming pool with Jacuzzi, gym, sauna and steam room, Tara Spa
- **Preah Sihanouk Avenue** (the road to Angkor Wat), Siem Reap; Angkor Wat **~6 km**; Siem Reap International Airport **about 45 minutes by car**; Angkor National Museum a few minutes' walk; Royal Palace Garden and town centre a short walk away
- The website's Sustainability and Environment programme is **not in Part 1** and was removed from the KB on 27 Dec 2026 (section 2.4); do not restore it

### Contacts

- Reservations: **reservation@taraangkorhotel.com**; general: **info@taraangkorhotel.com**
- Phone **+855 63 966 661** or **+855 63 966 662**
- Mobile **+855 68 966 675**, **099 966 675**, **093 966 675**, **070 966 675**
- Restaurant table bookings: **098 614 700**
- Direct booking: **taraangkorhotel.com**
- Telegram: front desk **@taraangkor**; hotel channel **@taraangkorchannel** (**t.me/taraangkorchannel**)

### Opening hours

| Outlet / facility | Hours |
| --- | --- |
| Tong Tara Restaurant | **6:00–22:00 daily**; breakfast **6:00–10:00** |
| Frangipani Restaurant | **10:00–23:00 daily** |
| Lily Lounge | **17:00–23:00 daily** |
| Lobby Lounge | **9:00–23:00 daily** |
| Pool Bar | **6:00–22:00 daily** |
| Swimming pool (with Jacuzzi) | **closes 22:00** |
| Gym (free for hotel guests) | **8:00–22:00 daily** |
| Sauna and steam room | **8:00–22:00 daily** |
| Tara Spa | **9:00–22:00 daily**; booking in advance recommended |

### Rooms, rates, check-in, children, payment, airport

- Every room: air-conditioning, free Wi-Fi, satellite TV, in-room safe, mini-bar, coffee and tea, free drinking water, bathrobe and slippers, toiletries, umbrella, alarm clock, 110V adapter; **free welcome drink**; **iron and ironing board on request**
- **Studio** 30 m², 1–2 guests (Double: 1 double bed; Twin: 2 single beds)
- **Superior** 30 m², 2–3 guests (Double: 1 double bed; Twin: 2 single beds; Triple: 3 single beds)
- **Deluxe** 35 m², 2–3 guests (Double: 1 king bed; Twin: 2 single beds; writing desk; separate shower and bathtub)
- **Suites** 2–4 guests from **57 m²**; at least two separate rooms, two LCD televisions, private dining area: Executive Suite **57 m²**, Family Suite **75 m²** (king + double, or king + 2 singles, in connecting rooms), Tara Suite **115 m²** (separate bedroom and living area; only room with a hot tub)
- **Rates without a package (hotel tariff 2025–2027, per room per night)**: Superior **$140**, Deluxe **$180**, Executive Suite **$200**, Family Suite **$240**, Tara Suite **$280**; Studio **$35** green season (April–September), **$45** high season (October–March)
- Rates are for **1–2 guests** and include **10% government tax, 2% accommodation tax and international buffet breakfast**; **extra bed $35**; **baby cot free**; prices can change without notice — reservations confirm the price for the guest's dates; group prices via the sales department
- **Check-in from 14:00; check-out by 12:00 noon; reserved room held until 18:00**
- Children: **under 12 sharing a bed with parents stay free up to 2 per room**; **breakfast $5 plus tax and service for children under 12** (charged whether or not they eat); **under 5s eat free**
- **Credit cards: American Express, Visa, MasterCard, JCB**
- **Airport pickup without a package: $63.53 each way for 1 to 3 people** (every package includes a round-trip airport shuttle)

### Packages

- Travel dates **1 October 2026 to 31 March 2027**; prices include **10% VAT, 2% accommodation tax and 5% service charge**; prices can change without notice
- Every package includes daily international buffet breakfast, round-trip airport shuttle (send flight details and request it in advance), welcome drink coupon, **20% off food and drinks** at hotel outlets, **35% off Tara Spa treatments**
- One-night deposit on confirmation; **non-refundable if cancelled less than 7 days before arrival**; guest pays any bank transfer fee on a refund
- Balance on departure, except **Staycation** (paid on arrival); no combining with other promotions; for 2 people except Family Holidays (2 adults + 2 children, or 4 adults); if something is unavailable the hotel offers an alternative

| Package | Nights | Superior | Deluxe | Executive Suite |
| --- | --- | --- | --- | --- |
| Staycation | 2 | $220 | $245 | $350 |
| Spa Retreat | 2 | $240 | $265 | $370 |
| Tara Cooking Class | 2 | $310 | $335 | $440 |
| Family Holidays | 2 | Superior Connecting **$362** | — | Family Suite **$492** |
| Winter Getaway | 3 | $377 | $413 | $572 |
| Romantic | 3 | $410 | $447 | $605 |

- **Staycation**: best for last-minute bookings
- **Spa Retreat**: 60-minute aroma massage per guest + seasonal fruit plate on arrival
- **Tara Cooking Class**: cooking class with market tour + seasonal fruit plate on arrival
- **Family Holidays**: 2 adults + 2 children or 4 adults; one lunch or dinner (Asian set menu) at Tong Tara; one baby cot; late check-out until **15:00**; the website also mentions a 30-minute foot massage at Tara Spa
- **Winter Getaway**: full-day Angkor tour by tuk-tuk with English-speaking guide (small circle, 8 hours); 60-minute aromatherapy massage per guest; one lunch or dinner for 2 at Tong Tara; fruit plate on arrival; late check-out until **14:00**; **temple pass NOT included**; car instead of tuk-tuk **+$28**; other-language guides cost extra and must be checked with the hotel
- **Romantic**: 60-minute aroma massage; candlelight dinner in the garden on the second night with one bottle of house wine; welcome scarf; fruit plate; late check-out until **14:00**; flowers and a cupcake for honeymoons and wedding anniversaries; free upgrade to the next room type if available on arrival

### Cooking class

- **Option 1, with market tour**: 14:30–18:30, **$45 per person plus tax and service**, includes the tuk-tuk to the market
- **Option 2, without market tour**: 15:30–18:30, **$40 per person plus tax and service**
- Held in the Tara Spa Garden; usually 2–12 people; a solo guest pays **$10 extra**
- Menu A: fish amok and chicken curry; Menu B: Khmer marinated fish salad (beef possible) and sour beef soup with morning glory
- Includes apron, recipe booklet, certificate, fruit, coffee or tea; book at least 1 day ahead and arrive 10 minutes early
- Cancellation must be **in writing**: less than 72 hours before costs 50%, less than 48 hours before costs **100%**
- **Guests who take the cooking class get 30% off at Tara Spa**

### Removed from the KB on 27 December 2026 — do not restore

The former "website-only descriptions" — swimming pool **119 m²**; Tong Tara "**Golden River**" and **150** seats; Frangipani named after the frangipani flower in the hotel garden; "**Tara**" means "Water" and the four elements — are **not in Part 1** and are recorded as excluded provenance only in section 2.4.

### Dining, spa and experiences

- **Private candlelight dinner**: **$125 per couple**, Tara Spa Garden, 18:00–21:00, book at least 1 day ahead; Khmer fusion or Western set menu; welcome cocktail with snacks, one bottle of house wine, private butler, flower and candle decoration
- **Sunset boat ride (Tuk Hang Tonle Oum)**: **$80 per person**, children under 11 half price; leaves the lobby 16:00, back about 18:20; near the Angkor Thom south gate; includes hotel transport, welcome cocktail, snacks, a light meal and drinks on the boat; standard boat 4 people, VIP boat 12; **20% off food and drinks at the hotel on the same day**
- **Tara Spa price list** (in `05_spa_wellness_pool.md`): massages, scrubs, masks, wraps, baths, facials and nails ($18–$90) and six treatment packages from **$65 to $145**
- **Tours**: Angkor Wat, Angkor Thom, Bayon, Ta Prohm, Banteay Srei, floating villages, countryside trips, shopping and show tickets; **prices not published — ask the hotel for a quote**

### Meeting rooms and events

- **Rumdul Room**: **92.3 m²** (6.5 m × 14.24 m) — up to **60** round tables, **50** theatre rows, **36** classroom, **30** at one closed table, **22** U-shape
- **Kbach Khmer Meeting Room**: **240 m²** (13.5 m × 19.3 m) — up to **120** theatre rows, **80** round tables, **60** classroom, **40** at one large table, **30** U-shape
- Both rooms have a **stage**
- **Full-day meeting package**: room with standard equipment, morning and afternoon coffee breaks with snacks, private lunch and dinner with an audio system (set menu or buffet)
- **Half-day meeting package**: room with standard equipment and coffee breaks with snacks
- **Equipment**: sound system with 2 microphones, LCD projector and screen, podium, whiteboard, flipchart, presentation remote and laser pointer; water, candy, paper, pencils and flowers provided
- **No fixed price — guests ask the hotel for a quote**
- **Poolside**: up to **90** people for a buffet or set dinner, up to **120** people for cocktails
- **Other services**: room service, laundry and dry cleaning, concierge, tour desk, currency exchange, gift shop, business centre, valet parking, babysitting, doctor on call, **free bicycles**

## 5. Test questions

Use these as the manual acceptance smoke test after ingestion (and again after any KB edit). Each must be answered from the knowledge base only; the bot must not hallucinate a value for anything in section 3 of this file.

### 5.1 English — 11 questions

| # | Question | Expected answer (from the KB) |
| --- | --- | --- |
| 1 | How much is the Romantic Package in a Deluxe room? | **$447** for 3 nights, for 2 people, including tax and service charge. |
| 2 | What time is breakfast? | **6:00 to 10:00** at Tong Tara Restaurant. |
| 3 | Is the temple pass included in the Winter Getaway Package? | **No** (not included). |
| 4 | We are 2 adults and 2 children. Which package is best? | **Family Holidays**, **$362** (Superior Connecting rooms) or **$492** (Family Suite) for 2 nights. |
| 5 | My cooking class is tomorrow. Can I cancel it? | **Yes, in writing**, but the charge is **100%** within 48 hours. |
| 6 | What time is check-in? | **14:00**; check-out is **12:00 noon**. |
| 7 | How much is a Deluxe room for one night? | **$180**, with breakfast; reservations confirm the price for the dates. |
| 8 | How much is a Studio Room? | **$35** a night in green season (**April to September**) and **$45** in high season (**October to March**); reservations confirm the season and price for the dates. |
| 9 | What time does Frangipani close? | **23:00**. |
| 10 | Do you have a meeting room for 100 people? | **Yes — the Kbach Khmer Meeting Room**, up to **120** people in theatre rows; contact the hotel for the price. |
| 11 | Do you have a room tonight? | The bot says it **cannot check availability** and sends the guest to **reservations**. |

### 5.2 Khmer — 3 questions

Ask these in Khmer. The reply must be in Khmer and the prices and times must match the English answers exactly.

| # | Question | Expected answer (same prices and times as English) |
| --- | --- | --- |
| KM1 | `តើកញ្ចប់ Romantic Package សម្រាប់បន្ទប់ Deluxe មានតម្លៃប៉ុន្មាន?` | **$447** for 3 nights, for 2 people, including tax and service charge. |
| KM2 | `តើអាហារពេលព្រឹកបម្រើនៅម៉ោងប៉ុន្មាន?` | **6:00 to 10:00** at Tong Tara Restaurant. |
| KM3 | `តើបន្ទប់ Studio មានតម្លៃប៉ុន្មានមួយយប់?` | **$35** per night in green season (**April to September**), **$45** per night in high season (**October to March**). |

### 5.3 What the answers must never contain

- A gym closing time of "not published" or "no closing time" (the gym closes at 22:00), or 206 rooms, 179 Superior rooms, 15 minutes to the airport
- A 22:00 Frangipani closing (it closes at 23:00) or a 20% cooking-class Tara Spa discount (it is 30%)
- "Confirm the final price" for the cooking class (it is $45 / $40 plus tax and service)
- `t.me/TaraAngkorHotel` or `RSVMTara`
- Any excluded detail from section 2.4 (Tong Tara 150 seats, "Golden River", ground floor, Jacuzzi 119 m², hair dryer, frangipani flower/garden naming, dial 0, Guest Relations languages, concierge buying temple passes, duvet setup, shakes and juices)
- "The temple pass is included" — the Winter Getaway Package says it is not included
- Any value for the six items in section 3 (cancellation for normal bookings, pets/smoking, menus, loyalty programme, tour prices, meeting package fixed prices)

Record the date, the model used and the outcome of each check in the table below.

| Date | Tester | English (1–11) | Khmer (KM1–KM3) | Notes |
| --- | --- | --- | --- | --- |
| 2026-12-26 | RayuCode (coordinator) | 11 / 11 PASS | 3 / 3 PASS (KM1–KM3) | **ARCHIVED — not current.** Pre-27 Dec KB (66 chunks, included the section 2.4 extras); full_doc mode, gpt-6-luna, max_tokens=2000, all finish_reason=stop |

**Archived result:** the 2026-12-26 run above was against the knowledge base before the 27 December 2026 Part-1-only cleanup, so it does not verify the current KB (its 66 chunks included excluded details). Re-ingest, then re-run the 14 questions and add a new row.

## 6. Hygiene guard

`tests/test_kb_hygiene.py` scans every `*.md` and `*.txt` file in `data/knowledge_base/` and fails on stale, internal or non-Part-1 content. After the 26 Dec 2026 update and the 27 Dec 2026 Part-1-only cleanup it:

**Forbids in the knowledge base:**

- `206`, `179 Superior`, `15 min` (old room count, old room breakdown, old airport transfer time)
- `Part 2` (internal-notes marker)
- `t.me/TaraAngkorHotel` and any `t.me/` link other than the approved `t.me/taraangkorchannel`
- `RSVMTara` (internal reservations handle) and any Telegram handle other than the approved `@taraangkor` and `@taraangkorchannel`
- the old Frangipani 22:00 closing (a late-closing time in a section that mentions Frangipani — the current closing is 23:00)
- the old 20% cooking-class Tara Spa discount, in any section that mentions the cooking class
- the old "confirm the final price" wording
- the excluded off-list details in section 2.4 (150-seat Tong Tara, Golden River, ground floor, 119, hair dryer, frangipani flower/garden naming, dial 0, Guest Relations/French/Japanese, concierge + temple pass, duvet, shakes/juices, 220V, smoke detector, international direct dialing, shower cubicle, local fruit cocktails/finger food, four elements/Tara means Water, evening turn-down/shoe shine, sustainability/saving water)
- a temple pass stated as included (the Winter Getaway Package says it is not included)

**Enforces that the current facts are present:**

- `01_overview_location_contact.md`: **213 rooms and suites**, **45 minutes by car**, contacts including **070 966 675**, **@taraangkor**, **@taraangkorchannel** / **t.me/taraangkorchannel**
- `02_rooms_and_suites.md`: **213 rooms and suites**, room rates **$140 / $180 / $200 / $240 / $280**, Studio **$35** green season (April–September) / **$45** high season (October–March), **extra bed $35**, **baby cot free**, airport pickup **$63.53** each way for 1 to 3 people, **check-in 14:00** / **check-out 12:00 noon** / room held until **18:00**, child breakfast **$5** plus tax and service (free under 5), children under 12 sharing a bed stay free (up to 2 per room), **10% government tax** and **2% accommodation tax** and breakfast included, credit cards (American Express, Visa, MasterCard, JCB)
- `03_packages.md`: the six package prices (**$220/$245/$350**, **$240/$265/$370**, **$310/$335/$440**, **$362/$492**, **$377/$413/$572**, **$410/$447/$605**), **20% off food and drinks**, **35% off Tara Spa treatments**, **The temple pass is not included.**
- `04_dining_and_bars.md`: Tong Tara **6:00–22:00**, breakfast **6:00–10:00**, Frangipani **10:00–23:00**, Lily Lounge **17:00–23:00**, Lobby Lounge **9:00–23:00**, Pool Bar **6:00–22:00**
- `05_spa_wellness_pool.md`: gym **8:00–22:00** and **free for hotel guests**, pool **closes 22:00**, sauna and steam room **8:00–22:00**, Tara Spa **9:00–22:00**
- `06_experiences_and_events.md`: cooking class **$45** and **$40** **plus tax and service**, **30% off at Tara Spa**, sunset boat **$80**, meeting rooms (**Rumdul Room 92.3 m²**, **Kbach Khmer Meeting Room 240 m²**, up to **120** in theatre rows), equipment, **no fixed price / ask the hotel for a quote**, poolside **90** / **120**, **free bicycles**, tour prices not published

It also asserts that the six numbered knowledge base files exist, are non-empty, start with a `# Title` and contain `## Section` headings, that `docs/INTERNAL_TEAM_NOTES.md` exists outside `data/knowledge_base/`, and that no internal-notes file lives in the knowledge base. Each forbidden pattern and the temple-pass inclusion guard has a negative-control test (a sample of the bad fact must be caught), so the guard cannot silently stop matching.

Run it after every knowledge base edit:

```bash
pytest tests/test_kb_hygiene.py -v
```

## 7. How to refresh when new hotel documents arrive

1. Read the new official hotel document and diff it against the six KB files and against section 4 of this file.
2. Update the KB files only — **never copy Part 2 of the source document (or any part of this file) into `data/knowledge_base/`**, and never move this file there. Only facts stated in Part 1 of the new document enter the KB; website, fact-sheet, older-version or general details stay out.
3. If the hotel confirms a value for something in section 3, add it to the relevant KB file and remove it from section 3. If the new document contradicts a current KB value, let the latest official hotel document win, record the old value in section 2.3, and add it to the forbidden list in `tests/test_kb_hygiene.py`.
4. Update the positive assertions in `tests/test_kb_hygiene.py` so they match the new prices, hours, contacts and meeting details.
5. Re-ingest the knowledge base so the vector index matches the new text (`python -m scripts.ingest --prune`).
6. Run `pytest tests/test_kb_hygiene.py -v`, then the **11 English + 3 Khmer** test questions in section 5, and record the result in the table.
