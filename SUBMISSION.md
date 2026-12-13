# Candidate submission checklist

1. Extract the ZIP, preserving its `.git` directory. The repository already contains the real AI-assisted red, green, refactor, UI and CI commits. Do not reinitialize Git or manufacture commit history.
2. Configure your Git identity for new commits and verify `git log --oneline`.
3. Create `.env` from `.env.example`, replace the JWT secret, and start Docker Compose. Run `scripts/smoke-test.sh`.
4. In the browser, register a test user, filter events, book two tickets, verify history and cancel. Sign out, sign in as the demo admin, create an event, edit it, add seats, and delete an event that has no booking history.
5. Save real dashboard, booking history, and admin screenshots under `docs/screenshots/` as specified in the README. If npm is available, run `npm install --package-lock-only` in `frontend/` and commit the resulting lockfile.
6. Add every assessment-related AI conversation in `prompts/` (complete unedited exports or accessible share links). Do not replace them with summaries. Redact only credentials, personal details and local paths as allowed. Update the README's My AI Usage section with your own actual review, changes and reflection. Do not claim manual implementation or tests you did not perform.
7. Commit your actual changes; AI-assisted commits need `Co-authored-by: ChatGPT <AI@users.noreply.github.com>` as a trailer.
8. Push to a **new** GitHub repository; confirm GitHub Actions succeeds. Public repository link or a verified Git bundle is accepted by the assessment. Do not publish private data or secrets.

## Pipeline explanation

The workflow first runs backend API tests and a 90% coverage gate. It then builds a multi-stage Docker image, starts it, runs a live HTTP smoke test, and saves the tested image as a downloadable artifact. This is continuous delivery, not automatic production deployment. GitHub Pages cannot run a backend or a persistent database.

## Interview preparation

- Explain `BEGIN IMMEDIATE`: SQLite takes its write reservation before reading seats. The second concurrent writer sees the committed inventory and cannot oversell.
- Explain status transitions: a booking is confirmed once, cancellation checks the owner and event deadline and restores seats atomically.
- Explain JWT: signed token holds user identity and expiration; role is read from the DB on protected requests. A public registration request cannot set role.
- Explain money: input is validated as decimal, converted to integer cents, and stored at booking time, protecting historic totals from price changes.
- Explain the Docker stages: Node builds the SPA, Python serves it alongside the API, and a named volume stores SQLite independently of containers.
- Explain TDD honestly: AI-generated tests were run before the API existed, then passed after implementation and a refactor; the included logs document that process.
