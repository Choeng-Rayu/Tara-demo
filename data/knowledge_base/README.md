# Tara Angkor Hotel Knowledge Base

This folder is the guest-facing knowledge base for the Tara Angkor Hotel Telegram chatbot. Every markdown file here is chunked, embedded and retrieved by the RAG pipeline, so anything written here can end up in a reply to a guest.

This README is a maintainer guide for the hotel team, not guest-facing hotel information. The guest content is the six numbered files listed below.

## How the knowledge base is organised

| File | Topics covered |
| --- | --- |
| `01_overview_location_contact.md` | Hotel overview, facilities, location and distances, contact details, chatbot limits |
| `02_rooms_and_suites.md` | Room and suite types, sizes, occupancy, bed setups, room inclusions, room prices without a package, check-in and check-out, children and payment |
| `03_packages.md` | Package rules, prices and inclusions for the six packages |
| `04_dining_and_bars.md` | Restaurants, bars and lounges, opening hours, private candlelight dinner |
| `05_spa_wellness_pool.md` | Pool, gym, sauna and steam room, Tara Spa treatments and prices |
| `06_experiences_and_events.md` | Cooking class, sunset boat ride, tours, meetings and events, other services |

## How these files are maintained

The source of truth is the guest-facing part of the hotel's guest information dated 26 December 2026 (the version with the Studio Room season months). These files contain only facts stated in that guest information. Details from other sources — the hotel website, the older fact sheet, earlier versions of the document or general knowledge — are not included here and must not be added back, even when they look correct.

When the hotel sends updated official documents, those documents replace the summary text in these files. Update the relevant file (or add a new numbered file), keeping the same structure:

- One `# Title` per file, then `## Section` headings that stand on their own, because the chunker stores heading breadcrumbs with each chunk.
- Concise, factual sentences written for guests. No internal notes, no commentary about where a fact came from.
- If the hotel has not published something, say that guests should contact the hotel instead of guessing.

## What the hotel has not published yet

For these topics the hotel has not published details, so guests should be sent to the hotel's contact details:

- Cancellation rules for normal room bookings
- Pet and smoking rules
- Restaurant and room service menus
- How the loyalty programme works

## What must NEVER be placed in this folder

Never add internal team notes, source comparisons or working notes to `data/knowledge_base/`. In particular this folder must never contain:

- Notes about conflicts between earlier sources or internal answers
- Facts that are not stated in the hotel's current guest information document, even if they appear on the hotel website, in an older fact sheet or in an earlier version of the document
- Internal contact handles, staff Telegram links or internal chat references
- Discount or pricing assumptions the hotel has not confirmed
- Drafts, questions for the hotel, or to-do lists

All internal material belongs in `docs/INTERNAL_TEAM_NOTES.md`, which lives outside this folder and is never ingested. The test in `tests/test_kb_hygiene.py` scans every file here and fails if internal or conflicting content appears.
