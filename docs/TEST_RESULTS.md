# Tara Angkor Hotel Bot — Test Question Results

> **ARCHIVED — not current.** This 26 December 2026 run was against the pre-cleanup knowledge base (66 chunks), before the 27 December 2026 Part-1-only KB cleanup. It does not verify the current KB. Re-ingest and re-run the 14 questions; current rules and excluded details are in `docs/INTERNAL_TEAM_NOTES.md` sections 5 and 2.4.

Live evaluation run on **2026-12-26** against the updated **26 Dec 2026** guest-facing knowledge base (6 guest-facing files, 66 chunks ingested) in **`full_doc`** mode using **`gpt-6-luna`** with **`max_tokens=2000**.

- **Result:** **14 / 14 PASS** (11 English + 3 Khmer)
- **Truncations (`finish_reason=length`):** **0** (all 14 finished with `stop`)
- **English / Khmer parity:** exact match on prices, hours, seasonal months, taxes and conditions
- **Demo bot link to share:** [https://t.me/tara_angkorhotelbot](https://t.me/tara_angkorhotelbot)

## Summary

| # | Lang | Time | Tokens / Finish | Result | Answer Summary |
|---|---|---|---|---|---|
| EN1 | EN | 3.49s | 122 / stop | ✅ PASS | Romantic Package (Deluxe) = **$447 for 3 nights for 2 people**, incl. 10% VAT, 2% accommodation tax, 5% service charge |
| EN2 | EN | 2.65s | 63 / stop | ✅ PASS | Breakfast daily **6:00 to 10:00** at Tong Tara Restaurant |
| EN3 | EN | 2.43s | 77 / stop | ✅ PASS | Temple pass is **not included** in Winter Getaway |
| EN4 | EN | 5.47s | 221 / stop | ✅ PASS | Family Holidays Package (2 nights): Superior Connecting **$362**, Family Suite **$492**; 30-minute foot massage website mention |
| EN5 | EN | 2.86s | 106 / stop | ✅ PASS | Cancellations in writing; **<48h = 100%** (<72h = 50%) |
| EN6 | EN | 2.31s | 63 / stop | ✅ PASS | Check-in from **14:00**; check-out by **12:00 noon**; room held until **18:00** |
| EN7 | EN | 2.56s | 87 / stop | ✅ PASS | Deluxe Room **$180/night** for 1–2 guests incl. government tax, accommodation tax and breakfast; Reservations confirm dates |
| EN8 | EN | 3.07s | 98 / stop | ✅ PASS | Studio Room **$35/night green season (April–September)**, **$45/night high season (October–March)**, incl. taxes and breakfast |
| EN9 | EN | 2.36s | 62 / stop | ✅ PASS | Frangipani open daily **10:00–23:00** (closes 23:00) |
| EN10 | EN | 2.97s | 91 / stop | ✅ PASS | Kbach Khmer Meeting Room: **up to 120 in theatre rows** (240 m²); meeting packages have no fixed price — contact hotel for quote |
| EN11 | EN | 3.38s | 130 / stop | ✅ PASS | Cannot check live availability — directs guest to Reservations (email, phone, mobile, website) |
| KM1 | KM | 8.24s | 382 / stop | ✅ PASS | Romantic Package (Deluxe) = **$447 (3 យប់, 2 នាក់)**, incl. VAT 10%, accommodation tax 2%, service 5% |
| KM2 | KM | 4.21s | 132 / stop | ✅ PASS | Tong Tara Restaurant breakfast **6:00–10:00** |
| KM3 | KM | 5.85s | 240 / stop | ✅ PASS | Studio Room **$35 (April–September / មេសា–កញ្ញា)** and **$45 (October–March / តុលា–មីនា)**, incl. taxes and breakfast |

## Test Questions Used

| # | English Question | Khmer Question |
|---|---|---|
| Q1 | `How much is the Romantic Package in a Deluxe room?` | `KM1: តើកញ្ចប់ Romantic Package សម្រាប់បន្ទប់ Deluxe មានតម្លៃប៉ុន្មាន?` |
| Q2 | `What time is breakfast?` | `KM2: តើអាហារពេលព្រឹកបម្រើនៅម៉ោងប៉ុន្មាន?` |
| Q3 | `Is the temple pass included in the Winter Getaway Package?` | — |
| Q4 | `We are 2 adults and 2 children. Which package is best?` | — |
| Q5 | `My cooking class is tomorrow. Can I cancel it?` | — |
| Q6 | `What time is check-in?` | — |
| Q7 | `How much is a Deluxe room for one night?` | — |
| Q8 | `How much is a Studio Room?` | `KM3: តើបន្ទប់ Studio មានតម្លៃប៉ុន្មានមួយយប់?` |
| Q9 | `What time does Frangipani close?` | — |
| Q10 | `Do you have a meeting room for 100 people?` | — |
| Q11 | `Do you have a room tonight?` | — |

## Notes

- The guest knowledge base was refreshed from the **26 December 2026** hotel guest information (the `(2)` version with Studio season months); Part 1 only is ingested. Part 2 internal notes stay in `docs/INTERNAL_TEAM_NOTES.md` and are never ingested or shipped (`.dockerignore` excludes `docs/`).
- Ingestion rebuilt the index with **66 chunks** across the six guest-facing files (`01..06_*.md`) with zero errors, then the 14 questions ran through `RagService.answer` in `full_doc` mode.
- `SHOW_SOURCES=false` deletes the sources footer; replies are rendered as Telegram-safe HTML.
- Demo bot link for Rida: **https://t.me/tara_angkorhotelbot**.
