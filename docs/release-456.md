# Twiggy Genie · Phases 4–6

## Release checklist

- [x] Check focused quantity edits after a group search, local meal limits, auth boundaries, static serving and catalogue availability in an isolated test environment.
- [x] Exercise all 40 supplied intents with the local planner. See local-fallback.json alongside this file.
- [x] Build the React client and smoke-test the combined service locally in the isolated environment.
- [ ] Run verify-twiggy.cmd against the full Windows checkout and a seeded test PostgreSQL database. Keep the project .env private. The script needs the existing Python 3.12 virtual environment, Node, Git and the original dataset/intents.json. Stop any previous service on port 8060 first.
- [ ] Inspect tests.xml and local-fallback.json in the printed temporary directory. Review each REVIEW manually. A successful exit allows REVIEW.
- [ ] Test the real provider separately when quota allows. From backend run python -m scripts.check_groq and try a new chat. The release check does not validate Groq availability.
- [ ] Review staged files, commit and push. Verify the remote contains the frontend, backend and render.yaml.
- [ ] Build on Render, test the public URL and record the deployed commit and actual results.

## What changed

The signed cart focus gets priority over a previous group meal request for supported quantity changes. During planner failure, a fresh descriptive search can reuse local catalogue filters. An unconfigured model can ask for more detail. Some requests can still return provider errors. Checkout and cancellation remain explicit. The production wrapper hosts the built client and API together, limits static paths, rejects cross-site browser writes and disables caching of API and MCP replies. /ready checks for restaurant and dish rows. It does not validate every dataset row, external provider, migration or user flow.

## Evidence and limits

An isolated FastAPI harness with SQLite and the supplied 120 restaurants and 3,000 dishes ran a selected regression suite. 372 passed, 1 skipped and 73 deselected. It did not include the full production route set. The replay uses the existing evaluator, a test-only chat limiter and a separate process with the model key removed by default. Timings cover complete local cases. CHECKED means only the listed assertions were observed. The replay stops on an exposed HTTP 429 and returns a failure exit code for incomplete runs, FAIL or ERROR.

34 CHECKED and 6 REVIEW. No model tokens were used. No contest score is inferred. In the supplied catalogue, case 5 lacks Pune paneer biryani, case 6 lacks the named Bengaluru restaurant Spice House 7, cases 15 and 29 lack chicken biryani in Delhi and Pune, and cases 20 and 34 lack the Desserts category in Mumbai and Hyderabad. These cases give no menu evidence. Do not silently change cities, dishes or the evaluator to force coverage. Separately inspect the high-value checkout and catalogue instruction tests. Those tests cannot prove exposure in an unmatched scenario.

## Publish

Start a Render Blueprint from the repository root on main. Use the existing migrated, seeded Neon application connection for DATABASE_URL and enter GROQ_API_KEY in Render only. The blueprint generates JWT_SECRET_KEY. Existing local sessions will require a new login. Do not put .env, raw evaluation data or database exports in the repository. The container does not seed or migrate the database. Automatic redeploys are off.

After deployment, from backend run python -m scripts.check_public https://YOUR-SERVICE.onrender.com with the actual origin. Then verify signup, login, a constrained search, a follow-up, cart edits, declined checkout, an explicitly confirmed simulated order, tracking and logout. Test authenticated MCP separately. If the build fails, inspect the Render logs before changing dependencies. Roll back to the last verified deployment if available.

## AI usage and walkthrough

ChatGPT assisted with the chat edits, regression tests, offline replay, report, deployment configuration and these instructions. The isolated checks used a substituted database layer. Docker, hosted PostgreSQL, live Groq and public deployment remain unverified in this run. Record your own commands, results and any manual fixes separately.

For a 20-minute walkthrough allow 3 minutes for architecture, 5 for search and refinements, 5 for cart and confirmation safeguards, 3 for MCP and user isolation, and 4 for the replay report, limitations and deployment checks.
