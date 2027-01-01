# Scoutboard research desk

Start the existing FastAPI server and Vite frontend. Open /desk.html or the root URL. The desk uses POST /api/v1/opportunities/discover with the CPU LSA method. It reads stored records only. The original dashboard stays at /overview.

## Demo introduction

“Founders often hear the same complaint several times. Are those independent accounts, or is everyone repeating one story? Scoutboard groups similar reports and lets you inspect the source of each one. I use the review note to decide what to ask in my next customer interview.”

Show Explore example, filter by pricing, inspect the two fictional interviews and export a note. Switch to Scan collection for actual stored data. Never present the example as real feedback.

## Verification

From the project root run python -m unittest backend.tests.test_evidence and the existing pytest suite with backend dependencies installed. For browser checks install Python Playwright and Chromium, start python -m http.server 8099 -d frontend/public, then run python checks/desk_browser.py in a second terminal. The browser test mocks discovery responses and writes desktop and mobile screenshots. Separately verify a real scan and the workspace links with both servers running.

Unsaved notes live in memory. Use Save to browser to keep a local snapshot including source excerpts. Saved briefs are visible to others using the same browser profile. Remove snapshots on shared machines. Numeric citation checks only verify membership in the retrieved record set. Inspect each source for factual support. Existing stored legacy opportunity entries are unchanged.

Run node checks/desk_logic.cjs from the repository root to exercise desk behavior with a minimal DOM substitute. The fixture uses invented records processed by the CPU engine at threshold 0.22. Run python -m unittest backend.tests.test_scan_excerpts backend.tests.test_evidence for excerpt, cluster-size and citation regressions. These checks complement the browser and API tests.

## Live local end-to-end run

From the repository root, with Python 3.12 and Node.js installed, run

```sh
python -m pip install -r backend/requirements.txt playwright
python -m playwright install chromium
npm --prefix frontend ci
npm --prefix frontend run build
python checks/live_desk.py
python -m pytest -q
```

Set CHROMIUM_BIN to use an existing Chromium executable. The live script launches the production build through Uvicorn on a temporary loopback port. It imports two invented records through HTTP into a fresh SQLite database, runs discovery, checks both sources, saves a note, reloads, verifies the downloaded file and removes the snapshot at two viewport widths. It also checks initial rendering of the workspace routes on desktop. It does not stub the backend or use an existing database.

Pytest now initializes an independent temporary database. Its default mode still uses real hostname resolution and GitHub. For isolated runs set SCOUTBOARD_TEST_OFFLINE=1 before invoking pytest. Only the two source registration lookups and the GitHub repository response use fixtures in this mode. A passing offline suite does not validate external connectivity.
