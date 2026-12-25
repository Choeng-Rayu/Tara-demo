# Tara Angkor Hotel Knowledge Base

This folder is the guest-facing knowledge base for the Tara Angkor Hotel Telegram chatbot. Every markdown file here is chunked, embedded and retrieved by the RAG pipeline, so anything written here can end up in a reply to a guest.

This README is a maintainer guide for the hotel team, not guest-facing hotel information. The guest content is the six numbered files listed below.

## How the knowledge base is organised

| File | Topics covered |
| --- | --- |
| `01_overview_location_contact.md` | Hotel overview, facilities, location and distances, contact details, chatbot limits |
| `02_rooms_and_suites.md` | Room and suite types, sizes, occupancy, bed setups, in-room amenities |
| `03_packages.md` | Package rules, prices and inclusions |
| `04_dining_and_bars.md` | Restaurants, bars and lounges, opening hours, private candlelight dinner |
| `05_spa_wellness_pool.md` | Pool, gym, sauna and steam room, Tara Spa treatments and prices |
| `06_experiences_and_events.md` | Cooking class, sunset boat ride, tours, meetings and events, other services |

## How these files are maintained

The files in this folder summarise official Tara Angkor Hotel documents: the hotel website (taraangkorhotel.com) and the hotel fact sheet. Where the website and the fact sheet disagreed, the website was treated as correct and only the website value is recorded here.

When the hotel sends updated official documents, those documents replace the summary text in these files. Update the relevant file (or add a new numbered file), keeping the same structure:

- One `# Title` per file, then `## Section` headings that stand on their own, because the chunker stores heading breadcrumbs with each chunk.
- Concise, factual sentences written for guests. No internal notes, no commentary about where a fact came from.
- If the hotel has not published something (rates outside packages, standard check-in and check-out times, cancellation terms, menus), say that guests should contact the hotel instead of guessing.

## What must NEVER be placed in this folder

Never add internal team notes, source comparisons or working notes to `data/knowledge_base/`. In particular this folder must never contain:

- Notes about conflicts between the website and the 2020 fact sheet
- Internal contact handles, staff Telegram links or internal chat references
- Discount or pricing assumptions the hotel has not confirmed
- Drafts, questions for the hotel, or to-do lists

All internal material belongs in `docs/INTERNAL_TEAM_NOTES.md`, which lives outside this folder and is never ingested. The test in `tests/test_kb_hygiene.py` scans every file here and fails if internal or conflicting content appears.
