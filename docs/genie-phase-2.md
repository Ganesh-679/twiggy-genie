# Phase 2 · Genie interface

- [x] Compare prices and delivery estimates across visible dishes, preserving option numbers. Ties are highlighted. A restaurant example is a single dish. Missing examples disable the comparison.
- [x] Show listed menu allergens, a cart summary against the saved budget and a timeline of reported tracking events.
- [x] Keep checkout behind the existing confirmation process. Starting a new conversation keeps the cart.
- [x] Build with Vite and run the mocked browser flow at widths 1366, 390 and 320 in headless Chromium 138 and 149.
- [ ] Check the installed Windows app against the live local API. Check the displayed totals against Cart.
- [ ] Inspect the changes and commit the Phase 2 files separately.

## AI usage log

26 December 2026. ChatGPT assisted with React components, CSS, browser tests, debugging and documentation. The browser tests intercept API requests using synthetic data. They do not verify Neon, Groq or contest results. No runtime packages were added.

## Optional browser test

From frontend, run npm run build, then python tests/genie_ui.py using Python Playwright with Chromium installed. Set CHROMIUM_PATH to an installed Chromium executable if needed. For the walkthrough, switch between Cards and Compare and show that this operation requires no extra model call. Adding a dish still goes through the chat API.
