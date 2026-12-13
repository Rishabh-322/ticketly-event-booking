# Ticketly — Event Ticket Booking System

[![CI/CD](https://github.com/Rishabh-322/ticketly-event-booking/actions/workflows/ci.yml/badge.svg)](https://github.com/Rishabh-322/ticketly-event-booking/actions/workflows/ci.yml)


A full-stack event booking kata with secure user and admin workflows, a persistent SQLite database and an automated delivery pipeline. Built for the Incubyte Event Ticket Booking System assessment.

## Features

- Register and sign in; signed, expiring JWT access tokens and PBKDF2-HMAC-SHA256 password hashing with unique salts.
- Browse upcoming events and filter by event name, venue, category, date range and price range.
- Book positive whole-number ticket quantities, view confirmed/cancelled reservations and cancel eligible bookings.
- Administrator-only event creation, editing, deletion and seat additions. Public registration cannot assign the admin role.
- Unique event codes, UTC timestamps, integer minor-unit currency arithmetic, atomic inventory updates and cancellation.
- React SPA with responsive Tailwind UI, validation feedback, sold-out states and seeded demo data.
- Docker packaging, API integration tests, coverage threshold, and GitHub Actions continuous integration/delivery.

## Architecture

```mermaid
flowchart LR
  UI[React + Tailwind] -->|REST / JWT| API[FastAPI routes]
  API --> S[Ticket service]
  S --> DB[(SQLite / persistent volume)]
  API --> AUTH[JWT + password hashing]
```

The service owns business rules; Pydantic validates request shape, route dependencies enforce access, and SQLite enforces persistent uniqueness and foreign keys. `BEGIN IMMEDIATE` acquires the write transaction before inventory is read, so concurrent bookings cannot oversell. The booking price is captured in integer minor units at reservation time. Cancellation changes status and returns seats within the same transaction. Deleting events with booking history is rejected to preserve the audit record. Admin updates specify the absolute available inventory; incremental restocking should use add-seats. For high-scale deployments, consider PostgreSQL row locking and inventory version checks.

## Quick start — Docker (recommended)

Requires Docker Engine with the Compose plugin. From the repository root:

```bash
cp .env.example .env
sed -i "s/^JWT_SECRET=.*/JWT_SECRET=$(openssl rand -hex 32)/" .env
docker compose up --build -d
docker compose logs -f ticketly
```

Open [http://localhost:8080](http://localhost:8080). API docs: [http://localhost:8080/docs](http://localhost:8080/docs). Health: `/api/health`. Ctrl+C exits the log view, not the container. Register a normal user through the UI. For local administrator demonstration use `admin@ticketly.local` and `TicketlyAdmin123!` (example configuration only). Set your own `ADMIN_PASSWORD` before the first startup if not using the demo. Changing the environment later does not reset an existing admin's password. `.env` is ignored by Git. Do not expose the example credentials on a public deployment.

```bash
bash scripts/smoke-test.sh http://localhost:8080
docker compose down    # keeps data
docker compose up -d   # resumes existing data
```

`docker compose down -v` deletes all local application data. The app uses an automatically seeded set of six illustrative events dated relative to initial startup. No payment processing is implemented or required; totals are reservation amounts.

## Native development (without Docker)

Requires Python 3.12+ and Node.js 22. In terminal 1:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export JWT_SECRET=$(openssl rand -hex 32)
export ADMIN_EMAIL=admin@ticketly.local ADMIN_PASSWORD='TicketlyAdmin123!' SEED_DEMO=true
uvicorn app.main:app --reload --port 8000
```

In terminal 2 from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). Vite proxies `/api` to port 8000; Swagger is at `http://localhost:8000/docs`. Run `npm run build` to compile the SPA. The Docker image serves the compiled SPA and API together. SQLite persists at `backend/data/tickets.db` in native mode.

## API

All event/booking routes require `Authorization: Bearer <access_token>`. In Swagger, use **Authorize** and paste the token (without the `Bearer` prefix). Registration and login are public; the health endpoint is public.

| Method | Endpoint | Access |
|---|---|---|
| POST | `/api/auth/register` | Public |
| POST | `/api/auth/login` | Public |
| GET | `/api/events` | Authenticated |
| GET | `/api/events/search` | Authenticated |
| POST | `/api/events` | Admin |
| PUT | `/api/events/{id}` | Admin |
| DELETE | `/api/events/{id}` | Admin |
| POST | `/api/events/{id}/book` | Authenticated |
| POST | `/api/events/{id}/add-seats` | Admin |
| GET | `/api/bookings/me` | Authenticated |
| POST | `/api/bookings/{id}/cancel` | Owner |

Search parameters: `name`, `venue`, `category`, `date_from`, `date_to` (ISO 8601 timestamps with offset), `min_price`, `max_price`. Example event body:

```json
{"event_code":"EV-101","name":"Design Meetup","venue":"Bengaluru","category":"conference","date_time":"2027-01-20T18:00:00+05:30","ticket_price":499.50,"seats_available":100}
```

Booking body: `{"tickets":2}`. Add-seats body: `{"seats":50}`. Error responses use HTTP 401 (invalid authentication), 403 (forbidden), 404 (not found), 409 (business conflict) or 422 (invalid inputs) with a detail message.

## Testing and TDD

```bash
cd backend
python -m pytest -q --cov=app --cov-report=term-missing --cov-fail-under=90
```

The suite uses isolated temporary **on-disk** SQLite databases. It covers authentication, admin permissions, uniqueness, event CRUD and filters, invalid ticket quantities, sold-out inventory, cancellation ownership and deadline, concurrency, persistence and price snapshots. The included [test report](docs/test-report.txt) records 16 passing tests and 96.74% statement coverage in the generation environment. [TDD evidence](docs/tdd-evidence.txt) contains the actual initial failing run and final passing run. The initial red commit preceded API implementation; the subsequent green and refactor commits reflect actual execution, not reconstructed history. Run the tests again locally using the pinned dependencies to confirm.

## CI/CD

GitHub Actions runs on pushes to `main`, pull requests and manual dispatch. The pipeline first runs tests with a 90% coverage gate, then builds the multi-stage Docker image (including the Vite frontend), launches it, and smoke-tests the running API and served frontend HTML. On main/manual runs it publishes a compressed Docker image artifact for continuous delivery. Test reports are downloadable under the Actions run. No AWS, paid infrastructure, registry credentials, or deployment secrets are required.

```text
Push / pull request → Test + coverage → Docker build → Live smoke test → Delivery artifact
```

To run a downloaded image artifact:

```bash
gunzip -c ticketly-image.tar.gz | docker load
# Use the image tag shown by docker load instead of <commit-sha>.
docker run --rm -p 127.0.0.1:8080:8000 -e SEED_DEMO=true \
  -e JWT_SECRET="$(openssl rand -hex 32)" \
  -e ADMIN_EMAIL=admin@ticketly.local -e ADMIN_PASSWORD='TicketlyAdmin123!' \
  -v ticketly-delivered-data:/data ticketly:<commit-sha>
```

GitHub Pages only hosts static files and cannot run FastAPI or SQLite. This project therefore delivers a runnable container rather than claiming a Pages-hosted full-stack deployment. A publicly deployed API would require a persistent hosted service and production credentials.

## Screenshots

Capture real screenshots of the running application and save them using the names below. See [capture instructions](docs/screenshots/README.md). These image links will render on GitHub after the screenshots are added.

| Dashboard | Booking history |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Booking history](docs/screenshots/bookings.png) |

![Administrator controls](docs/screenshots/admin.png)

## My AI Usage

ChatGPT was used extensively for requirements analysis, architecture selection, generating the initial test suite and backend implementation, React/Tailwind UI, Docker and GitHub Actions configuration, documentation, and debugging/refactoring. The backend tests were executed during generation, including a failing initial run and successful green/refactor runs. The generated project is provided for local review, validation and adaptation; the frontend dependency install and Docker build could not be executed in the generation environment because the npm registry was unreachable and Docker was unavailable. The workflow and local run commands provide a way to verify these independently.

AI accelerated implementation and helped identify edge cases, notably concurrent bookings, cancellation authorization, and integer currency arithmetic. Its output still requires human review: a passing test suite does not guarantee that every UI or deployment path is correct. Before submission, the candidate should run and inspect the application, verify the pipeline, understand the transaction and authorization design, and add their own reflection based on that experience. AI-assisted commits include a co-author trailer. Full conversations must be added under `prompts/` as required by the assessment.

## Scope and limitations

This is a local assessment application, not a production payment platform. JWTs are stored in browser session storage and expire after eight hours. Production would require TLS, rate limiting, stronger admin provisioning, migrations, operational monitoring and a deployment-specific secret management policy. SQLite is appropriate for this single-instance kata but a distributed deployment would need a shared transactional database. The frontend build and end-to-end browser interaction still need local or CI verification. Dependency versions are pinned directly; generate and commit the npm lockfile when the registry is available.
