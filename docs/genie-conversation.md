# Twiggy Genie conversation changes

## Walkthrough

1. The API authenticates the user and verifies the signed context. Explicit commands go to the existing order, checkout and cart handlers. The model cannot approve a transaction.
2. Common greetings, support questions and obvious unrelated requests use local responses. Saved preferences come from the authenticated profile. A change to the search price leaves the saved budget alone.
3. Other messages can use a tool-calling planner. It can select read operations or an approved help topic. The server supplies guidance text. The model can misclassify a message, so try new phrases before the demo.
4. The catalogue fallback handles a subset of requests during provider outages. Menu comparison rechecks the displayed dish IDs. A comparison picks among displayed items only.
5. New chat clears local chat and context. It leaves the server cart and existing orders intact.

## AI usage and progress

ChatGPT assisted with analysing user-reported failures, implementing routing, tools, contextual comparisons and the React chat, and writing regression tests. Local tests used a SQLite test setup and mocked provider replies. Browser checks used simulated API responses. These checks do not establish a competition score.

- [x] Local greeting, topic boundary and help tests
- [x] Simulated provider failure and signed-context tests
- [x] Production frontend build and desktop/mobile browser checks
- [ ] Verify the installed patch on Windows with the project database and Groq
- [ ] Try previously unseen paraphrases and record incorrect answers
- [ ] Review the diff and commit only the intended source, test and documentation files

## Conversation follow-up, 25 December

ChatGPT helped implement and test local clarification for incomplete requests, catalogue lookup for short names and a dedicated non-veg filter. The saved profile still controls eligibility. Restaurant prices and delivery estimates use the filtered dishes. The menu and cart recheck the restriction. A short diet change keeps the prior price and delivery limits.

- [x] Replayed greetings, vague search, unknown name, veg budget and non-veg switch with the provider disabled on the sample catalogue.
- [x] Tested the reverse switch and refusal for incompatible profiles.
- [ ] Verify on the installed Windows app with the actual profile and check paraphrases.

## Catalogue-backed conversation, 25 December

ChatGPT helped diagnose lost meal and timing details during rate limits, implement catalogue matching, grounded examples and comparisons, and design tests. The code reads dish names for constrained requests, validates against the profile, and keeps the signed search context for changes to price or delivery time. Model-assisted comparisons accept a fixed set of criteria. The server rechecks the displayed choices. No model response authorises checkout.

- [x] Replay the submitted chat with a simulated provider outage and the sample dataset.
- [x] Catch restaurants whose names match a dish but whose returned items do not.
- [ ] Check fresh user phrasing against the installed Windows application, Neon and live Groq.

The offline path handles a subset of food requests. It does not run a full language model. Matching a similar spelling may be wrong. Display the dish and ask the user to review it. The price and ETA are catalogue estimates. The comparison covers the shown examples only.

## Genie Studio · 26 December 2026

AI usage log — ChatGPT generated the read-only advice tool, local recommendation logic, group cost calculation, chat interface and regression tests. The developer still needs to verify the installed application with Neon and Groq. No competition score is inferred.

For the walkthrough, show a group search, change the spending limit, then open a result. The signed conversation stores the group size, priority and budget. For one portion each the price cap is the lower of the saved individual cap and the total divided by the number of people, rounded down. Cards use the example dish's own price and ETA. Each Add button adds one portion. The customer can change quantity and must review checkout.

Groq selects a validated read operation for less familiar requests. Common searches use the catalogue directly. General dish descriptions come from a small glossary and cannot certify ingredients. Outages reduce language coverage. A model suggestion never authorises a purchase.

- [x] Exercise selected backend cases in an isolated SQLite harness with a seeded catalogue and mocked provider responses.
- [x] Build the frontend and replay sample search, menu, add and reset flows in mobile and desktop Chromium.
- [ ] Run on Windows with a separate test account and check fresh requests, no matches, and a real provider request.
- [ ] Review the full changes and commit the intended source, tests and documentation only.

## Menu follow-ups

AI usage log — ChatGPT implemented contextual menu selection, venue lookup, comparison, and regression tests based on a user-reported conversation. The recommendation policy ranks visible options by rating, then delivery time, then price. Restaurant cards use restaurant ratings and menus use dish ratings. This policy cannot predict personal taste.

- [x] In the isolated catalogue harness, check a topic change, pagination, numbered selection, a named restaurant, ambiguous references and cart replay protection.
- [ ] Verify the same flow on Windows with the deployed database. Confirm that ordering still requires checkout approval.

## Search recovery

AI usage log — ChatGPT added and tested medium-spice filtering (2–3 inclusive), typo handling for numbered biryani venues, and one-step recovery from empty catalogue searches. Each recovery runs a fresh authenticated search. No order or cart command is replayed. The morning prompt suggests typical foods and cannot verify breakfast service times.

- [x] Replay a non-veg diet change after medium spice, fastest delivery and a price below ₹400 with model calls blocked.
- [x] Check empty results, previous filters, matching restaurant menu, and a saved vegetarian diet.
- [ ] Check installed Windows behaviour against Neon and review the changes before committing.

## Phase 1 • 26 December 2026

AI usage log — ChatGPT wrote the read-only meal request parser, limited English, Hinglish and Romanised Telugu vocabulary, menu comparison tool, alternative search, automated tests and Windows launcher. Ganesh provided the failing user interactions. The application reads dishes, prices and estimates from the authenticated catalogue. Only the test suite imports the development dialogues.

Walkthrough — Try a group request, change the available time, then change the diet. Each turn updates just the recognised constraints. For a group total the per-person cap is rounded down. With an explicit per-person budget, multiply by group size before using the group logic. One portion per person is assumed. Search and comparison tools cannot place orders. Unknown language can still require a clarification. Catalogue matches and illustrative descriptions cannot certify that a dish is allergen-free.

- [x] Development batch with simulated provider rate limits, 17 of 50 before changes and 50 of 50 after tuning.
- [x] Separate generated combinations, 10 dish terms across 5 two-turn flows. All 50 passed. Tests check search arguments and, when results exist, verify examples against the seeded catalogue.
- [x] Five extra checks for alternatives, conflicts, ungrounded restaurant IDs and menu comparison.
- [x] Selected regression run in an isolated SQLite harness, 326 passed including these 105 checks, 1 skipped, 109 deselected. Live Groq was disabled. The test client emitted a deprecation warning.
- [ ] Run the Windows launcher and check real conversations on the installed backend with Neon and Groq.
- [ ] Review git status and commit only intended changes. Keep credentials and dataset out of the commit.

These are synthetic engineering checks. They allow honest empty results and do not measure overall conversational quality or contest performance. To rerun this phase from backend, run python -m pytest tests/test_auth.py -k test_phase_one -q --tb=short against an isolated test database. No provider credit is needed.

## Phase 1 conversation corrections

- [x] Separate numbers in dish names from prices. Keep the requested main ingredient when offering related dishes.
- [x] Apply a spice change to the current menu. For this implementation, “koncham spicy” means 2–3 out of 5. Support a follow-up search across restaurants if the menu is empty.
- [x] Keep short refinements in context and reset old portions for a fresh personal request.
- [x] Handle the reported multi-step search as a read. Require a separate cart action. Preserve checkout cancellation.
- [ ] Verify the changes on the installed Windows app, review the diff and commit the intended files.

AI usage log, 26 December 2026. ChatGPT assisted with transcript analysis, Python changes and regression tests. The selected suite ran with an isolated SQLite setup. 329 passed, one live test skipped, 109 deselected. The three new conversation tests reject calls to the remote planner. The local rules cover common patterns and do not guarantee understanding of all Telugu or compound requests.
