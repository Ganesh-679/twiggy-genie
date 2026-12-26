# Phase 3 · Menu recommendations and group quantities

## What to demonstrate

1. Ask for dinner for four under ₹1,200, open a result and compare group prices.
2. Pick for me checks the signed menu and cart version. It compares the displayed dishes using remaining saved budget, the active priority, counts from up to 20 delivered orders for this account, then dish rating, ETA and price. No order history is sent to the model.
3. Try something new prefers an unseen dish ID and a change from the previous suggestion within the same budget category. Variants may share a name. This is a heuristic, not a trained taste model.
4. Show the difference between a per-meal search limit and the saved cart budget. An over-budget suggestion includes a warning. The menu buttons add one or the exact group quantity. Checkout still requires independent confirmation.
5. A stale cart or changed price requires reopening the menu. Replaying an old group add after a successful edit must fail.

## Checklist and AI usage

- [x] ChatGPT assisted with ranking logic, UI, integration tests, browser checks and debugging on 26 December 2026.
- [x] Isolated SQLite run of selected tests, 334 passed, 1 skipped and 109 deselected. The client emitted a deprecation warning.
- [x] Production frontend build and simulated browser flows on Chromium 138 and 149 at 1366, 390 and 320 pixels.
- [ ] Run the installed app against the test database and inspect menu prices, group edits and profile isolation.
- [ ] Review changes and commit the intended Phase 3 files. Exclude secrets and local datasets.

These checks did not call the live planner or establish contest performance.
