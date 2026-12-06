# TimeWise — Local Development Guide

Sheridan College | INFO 49635 | Architectural Release

## 1. Purpose

This guide explains how to run the TimeWise Proof of Concept
on a developer's own computer.

The supported local development architecture is:

- React 18 and Vite 5 — frontend, port 5173
- Python and FastAPI — backend, port 8000
- PostgreSQL 18 — database, Docker, port 5432
- Alembic — database schema migrations
- Local-demo bearer authentication — development only
- S24 backend OIDC/JWT verifier and identity-mapping code (not a configured
  frontend login or public deployment)

React and FastAPI run on the host computer. PostgreSQL runs in
Docker.

This is a local development configuration, not a production
deployment or production authentication system.

## 2. Prerequisites

Install:

- Git
- Docker Desktop or Docker Engine with Docker Compose
- Python 3.12 or newer, with venv support
- Node.js 20 or newer and npm

Python 3.14.6 has been used successfully during development.
Other environments should be verified through the project tests.

Verify your tools:

```powershell
git --version
docker --version
docker compose version
python --version
node --version
npm --version
```

Ensure Docker is running before starting PostgreSQL.

## 3. Clone and install dependencies

### Windows PowerShell

```powershell
git clone https://github.com/TimeWise-Capstone/TimeWise-PoC.git
cd TimeWise-PoC

python -m venv backend/.venv

.\backend\.venv\Scripts\python.exe -m pip install `
    -r backend/requirements.txt

npm ci --prefix frontend
```

### macOS / Linux

```bash
git clone https://github.com/TimeWise-Capstone/TimeWise-PoC.git
cd TimeWise-PoC

python3 -m venv backend/.venv

backend/.venv/bin/python -m pip install \
    -r backend/requirements.txt

npm ci --prefix frontend
```

Check out the team's designated working branch or an approved
integration branch before continuing.

All subsequent commands assume the repository root unless stated
otherwise.

## 4. Configure the local environment

TimeWise uses up to three local files. The servers read them
automatically, so nothing has to be loaded into the terminal.

| File | Holds | Read by |
| --- | --- | --- |
| `.env` (repository root) | `TIMEWISE_POSTGRES_PASSWORD` | Docker Compose |
| `backend/.env` | Mode switch, database URL, demo token and student, Auth0 (OIDC) settings | FastAPI, Alembic and the Vite dev server |
| `frontend/.env` | `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE` | Vite. Only needed for Auth0 login mode |

Copy the templates.

Windows:

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env
```

macOS / Linux:

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

If you already have a filled-in root `.env` from before, copy it
to `backend/.env` instead. The extra variables do no harm.

In the root `.env`, set `TIMEWISE_POSTGRES_PASSWORD`.

In `backend/.env`, set:

- TIMEWISE_DATABASE_URL
- TIMEWISE_DEMO_STUDENT_ID
- TIMEWISE_DEMO_TOKEN

Keep the mode switch on demo mode for normal development:

```dotenv
TIMEWISE_ENVIRONMENT=development
TIMEWISE_AUTH_MODE=local-demo
```

See the README's "Running locally: demo or Auth0 login" section
for the Auth0 login mode.

Use a unique random password, UUID, and token for your local
workspace.

Generate a UUID and random hexadecimal values.

Windows PowerShell:

```powershell
[guid]::NewGuid().Guid

$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($bytes)
$rng.Dispose()

[BitConverter]::ToString($bytes).Replace("-", "")

[Array]::Clear($bytes, 0, $bytes.Length)
```

Run the random-value generation again to obtain a separate
password and token.

macOS / Linux:

```bash
python3 -c 'import uuid; print(uuid.uuid4())'
python3 -c 'import secrets; print(secrets.token_hex(32))'
```

Use the second command twice to obtain a separate password
and token.

For a hexadecimal password, the local connection URL is:

```text
postgresql+psycopg://timewise_dev:PASSWORD@127.0.0.1:5432/timewise_dev
```

Replace PASSWORD with the same value used for
TIMEWISE_POSTGRES_PASSWORD.

Passwords containing URL-reserved characters must be URL-encoded
in TIMEWISE_DATABASE_URL.

Keep the student UUID stable across server restarts. Changing it
selects a different development student identity.

Do not commit `.env`, reveal tokens in screenshots, or put the
bearer token in any `VITE_` environment variable.

### How the servers read these files

- FastAPI: started with `--env-file .env` from the `backend`
  folder (Section 8).
- Alembic: reads `TIMEWISE_DATABASE_URL` from `backend/.env`.
- Vite dev server: reads the mode switch and demo token from
  `backend/.env`, and the `VITE_AUTH0_*` values from
  `frontend/.env`.

A variable set in the terminal still wins over the file. Older
instructions that loaded `.env` into the terminal keep working,
but they are no longer needed.

Use unquoted simple values in these files. Keep them local
and private.

### Configure FA2 recovery acceptance

Explicit recovery acceptance requires the backend process
environment variable `TIMEWISE_RECOVERY_SIGNING_KEY_HEX`.

Use exactly 64 lowercase hexadecimal characters representing
32 bytes of cryptographically random secret key material.

From the repository root, Windows PowerShell:

    $env:TIMEWISE_RECOVERY_SIGNING_KEY_HEX = (
        & .\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
    ).Trim()

For macOS/Linux:

    export TIMEWISE_RECOVERY_SIGNING_KEY_HEX="$(backend/.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"

Run this in the backend terminal before starting FastAPI.
Alternatively, generate a key once and save it as
`TIMEWISE_RECOVERY_SIGNING_KEY_HEX` in `backend/.env`, which keeps
it stable across restarts.

These commands generate a local-development signing key without
printing it. Keep the key stable while reviewing and accepting
proposals. A changed key invalidates outstanding unaccepted
signed references.

Never commit signing keys or expose them through React source,
VITE_ variables, screenshots or logs.

A missing signing key permits unsigned recovery previews,
but acceptance is unavailable. A malformed key is rejected.

The acceptance-capable proposal has a five-minute validity
window and a further one-minute scheduling margin.
Generate a fresh preview when the proposal expires or
relevant evidence changes.

Production key storage and rotation require separate
deployment review.

## 5. Start PostgreSQL with Docker

### Option A — Fresh developer installation

Use this option when no existing PostgreSQL container is using
the local port 5432.

Create the named volume:

```bash
docker volume create timewise-postgres-data
```

Start the database:

```bash
docker compose up -d postgres
```

Verify the service:

```bash
docker compose ps
```

The PostgreSQL image is version 18.

The database uses:

- Database: timewise_dev
- Username: timewise_dev
- Host: 127.0.0.1
- Port: 5432
- Named volume: timewise-postgres-data

The volume stores database files across normal container restarts.

The shared compose.yaml deliberately declares the volume as
external. Create it before the first Compose startup.

### Option B — Existing standalone PostgreSQL container

Some developers may already have a standalone container named
`timewise-postgres`.

Inspect it:

```bash
docker ps -a --filter name=timewise-postgres
docker volume inspect timewise-postgres-data
```

If that container is already running and using port 5432, continue
using it. Do not run `docker compose up` against the same volume
while the existing PostgreSQL server is running.

The application's database URL remains the same if the existing
database uses the documented name, username, password, and port.

Never attach two active PostgreSQL servers to the same data
directory or named volume.

### Existing database passwords

POSTGRES_PASSWORD configures the PostgreSQL user when a new
database cluster is first initialized.

Changing TIMEWISE_POSTGRES_PASSWORD later does not automatically
change the password inside an existing initialized database.

Use the existing database password when reconnecting.

### Database safety

Do not use the following command against a volume containing
data you wish to keep:

```text
docker compose down -v
```

Do not delete or recreate the PostgreSQL volume as a
troubleshooting shortcut.

## 6. Apply database migrations

Ensure PostgreSQL is running and `TIMEWISE_DATABASE_URL` is set in
`backend/.env`. Alembic reads it from there.

Windows PowerShell:

```powershell
Push-Location backend

.\.venv\Scripts\python.exe -m alembic upgrade head

Pop-Location
```

macOS / Linux:

```bash
cd backend

.venv/bin/python -m alembic upgrade head

cd ..
```

The November 25 M9.6.8 isolated PostgreSQL validation used
Alembic revision **`d9e63f2a718b`**, including historical planning
and session-report persistence. Acceptance reuses existing
revision snapshots; no acceptance-specific migration was added.

Earlier November 17 development verification used
`a4f7c2e91b3d`. The protected development database was not
migrated during M9.6.8.

Check the selected branch's tracked migration heads and current
database revision before applying any migration. Back up and
review existing databases before upgrading.

Alembic applies the tracked database migrations.

Run migrations after a fresh installation and when the repository
introduces new migration revisions.

Do not use automatic table creation as a substitute for migrations.

## 7. Provision the local demo student

The authenticated course and persistent planning endpoints require
the configured student UUID to exist in the students table.

Run this step after migrations have completed.

The commands below use the student UUID from your terminal. Read
it from `backend/.env` first, from the repository root.

Windows PowerShell:

```powershell
$env:TIMEWISE_DEMO_STUDENT_ID = (Select-String -Path backend\.env -Pattern '^TIMEWISE_DEMO_STUDENT_ID=(.+)$').Matches[0].Groups[1].Value.Trim()
```

macOS / Linux:

```bash
export TIMEWISE_DEMO_STUDENT_ID="$(sed -n 's/^TIMEWISE_DEMO_STUDENT_ID=//p' backend/.env)"
```

### Fresh Compose-managed database

Windows PowerShell:

```powershell
docker compose exec -T postgres psql `
    -U timewise_dev -d timewise_dev `
    -c "INSERT INTO students (id) VALUES ('$env:TIMEWISE_DEMO_STUDENT_ID') ON CONFLICT (id) DO NOTHING;"
```

macOS / Linux:

```bash
docker compose exec -T postgres \
    psql -U timewise_dev -d timewise_dev \
    -c "INSERT INTO students (id) VALUES ('$TIMEWISE_DEMO_STUDENT_ID') ON CONFLICT (id) DO NOTHING;"
```

### Existing standalone container

Windows PowerShell:

```powershell
docker exec timewise-postgres psql `
    -U timewise_dev -d timewise_dev `
    -c "INSERT INTO students (id) VALUES ('$env:TIMEWISE_DEMO_STUDENT_ID') ON CONFLICT (id) DO NOTHING;"
```

macOS / Linux:

```bash
docker exec timewise-postgres \
    psql -U timewise_dev -d timewise_dev \
    -c "INSERT INTO students (id) VALUES ('$TIMEWISE_DEMO_STUDENT_ID') ON CONFLICT (id) DO NOTHING;"
```

The insert is idempotent: the same student is not created twice.

Do not use a shared production identity or real student
credentials for this local-demo procedure.

## 8. Run the FastAPI backend

Open a terminal at the repository root. `--env-file .env` reads
`backend/.env`, so no variables need to be loaded first.

Windows PowerShell:

```powershell
Push-Location backend

.\.venv\Scripts\python.exe -m uvicorn `
    app.main:app `
    --host 127.0.0.1 `
    --port 8000 `
    --env-file .env
```

macOS / Linux:

```bash
cd backend

.venv/bin/python -m uvicorn app.main:app \
    --host 127.0.0.1 \
    --port 8000 \
    --env-file .env
```

Add `--reload` to restart automatically when code changes.
Restart the server after editing `backend/.env`.

Keep this terminal running.

API health:

http://127.0.0.1:8000/api/v1/health

Interactive API documentation:

http://127.0.0.1:8000/docs

Authenticated endpoints require the development bearer token.

## 9. Run the React frontend

Open a second terminal at the repository root. Vite reads the
mode switch and demo token from `backend/.env` by itself.
Restart Vite after editing `backend/.env` or `frontend/.env`.

Then run:

```bash
npm --prefix frontend run dev -- \
    --host 127.0.0.1 \
    --port 5173 \
    --strictPort
```

On Windows PowerShell the same command can be entered on one line:

```powershell
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open:

http://127.0.0.1:5173

The local Vite development proxy forwards `/api` requests to
FastAPI and attaches the development-only bearer token when
local-demo mode is configured.

Never expose this development proxy publicly. Do not use this
authentication mechanism in production. The unauthenticated
`/api/v1/demo/planning/generate` route is registered **only** when
`TIMEWISE_ENVIRONMENT=development` and `TIMEWISE_AUTH_MODE=local-demo`.

## 10. Verify application connectivity

Verify backend health first.

Windows PowerShell:

```powershell
Invoke-RestMethod `
    -Uri "http://127.0.0.1:8000/api/v1/health"
```

Then verify authenticated course retrieval through Vite:

```powershell
$response = Invoke-WebRequest `
    -Uri "http://127.0.0.1:5173/api/v1/courses" `
    -UseBasicParsing

Write-Host $response.StatusCode
Write-Host $response.Content
```

macOS / Linux:

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:5173/api/v1/courses
```

Expected results:

- API health reports status `ok`.
- Authenticated course retrieval returns HTTP 200.
- A new student initially has an empty course list (`[]`).

A 401 usually means the development token is missing or does not
match between the FastAPI and Vite processes.

A 404 with "Student record not found" means the configured UUID
has not been provisioned in the connected database.

A connection error may mean a server is not running.

## 11. Run automated tests

Backend:

Windows:

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
```

macOS / Linux:

```bash
cd backend
.venv/bin/python -m pytest -q
cd ..
```

PostgreSQL-dependent tests require an appropriately configured
local test environment and the relevant opt-in test switch. S23 uses
`TIMEWISE_S23_PG_TESTS=1`; S24 uses `TIMEWISE_S24_PG_TESTS=1`.
The S24 PostgreSQL identity test is guarded for the isolated
`timewise_s23_test` database at Alembic revision `61bb8a94db37`.
Never set these switches casually against `timewise_dev`.

Do not enable PostgreSQL integration tests against a database
containing data you need to preserve without reviewing their
fixtures and cleanup behavior.

Frontend production build:

```bash
npm --prefix frontend run build
```

Frontend Playwright tests are available through the frontend
`test:e2e` script; browser installation and backend prerequisites
depend on the selected test. As of the November 9 M8 checkpoint,
22 mocked Chromium browser tests passed and 2 legacy `@live` tests
were skipped; do not treat the skipped tests as passed.

## 12. Current implementation boundaries

The backend currently supports:

- Persistent authenticated courses
- Persistent academic tasks
- Student availability and commitments
- Deterministic study-plan generation and regeneration
- Persisted study-plan retrieval
- Student-scoped ownership checks

The older demonstration planning endpoint additionally provides
priority explanations and allocation details, but does not
persist its generated plan.

The persistent planning response includes saved study blocks,
scheduled minutes, original `priorities` and `allocations`, the
`evaluated_at` timestamp, and `explanation_available` status.
The snapshot is preserved when a plan is recovered via
`GET /api/v1/planning/plans/{plan_id}` or
`GET /api/v1/planning/plans/latest`. Older plans without snapshot
metadata can report `explanation_available=false`.

Since M8 PR #9, the React Study Plan page generates plans from
*saved* academic inputs, retrieves the latest plan on load, and
blocks generation while edits remain unsaved. The older stateless
demo endpoint is restricted to explicit local-demo applications.
S22 adds reusable application-scoped SQLAlchemy engine lifecycle management;
S23 serializes competing same-student PostgreSQL plan-generation requests.
S24 supplies backend OIDC access-token verification and database-backed
external identity resolution without a production frontend login or automatic
account provisioning.
FA1 manual assessment persistence/confirmation and the FA2 task handoff are implemented; the S25 edit fix passed local regression/refresh checks. PDF upload/extraction remains incomplete.
FA3 now reads saved courses, tasks and plans for its read-only workload dashboard;
FA4 has an authenticated curated keyword recommendation/feedback workflow.
Local S25 verification remains historical evidence.
M9.6.8 now additionally verifies explicit FA2 recovery acceptance,
transactional persistence and actual browser-to-PostgreSQL recovery.

Manual study-block overrides, autonomous recovery, longitudinal
adherence analytics, learned recommendations, production IdP
integration and AWS deployment remain separate capabilities.

See `docs/architecture/FA2_M9_COMPLETION_2026-11-25.md` and
`docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md`.

PDF extraction, a working production frontend login/identity-provider rollout,
and cloud deployment must not be represented as complete without separate
verification. For backend identity contract and operator requirements, see
`docs/architecture/S24.6-production-auth-integration.md`.

## 13. Daily development workflow

1. Start Docker and ensure PostgreSQL is running.
2. Open a backend terminal and start FastAPI with `--env-file .env`.
3. Open a frontend terminal and start Vite.
4. To switch between demo and Auth0 login, edit the mode switch
   in `backend/.env` and restart both servers.
5. Run `alembic upgrade head` when new migrations arrive.
6. Verify the health and authenticated course endpoints.
7. Work on the assigned feature branch.
8. Run relevant tests before committing.

For an existing running PostgreSQL container, do not start a
second database instance.

Use Ctrl+C to stop the local FastAPI and Vite servers.

## 14. Security and collaboration rules

- Never commit `.env`, database passwords, or demo tokens.
- Never expose development authentication on a public network.
- Never commit database dumps containing student data.
- Never delete another developer's Docker volume.
- Keep database schema changes in Alembic migrations.
- Preserve the existing Digital Paper visual design unless a
  team-approved design change is being made.
- Create feature branches and submit pull requests to develop.
- Coordinate changes to FA1–FA4 functionality with their owners.
- Use real authentication before any production deployment.

For architecture details, consult the root README and
docs/architecture/.

## M9.6 recovery workflow verification

With the backend signing key configured:

1. Open the Study Plan page and retrieve the saved plan.
2. Select the current historical revision.
3. Record required session progress explicitly.
4. Generate a recovery preview.
5. Review protected sessions, new allocations and any shortfall.
6. Explicitly confirm and accept an eligible proposal.
7. Check refreshed remaining effort and revision history.
8. Reload the browser and verify the saved result.

Review-required results cannot be accepted.
Cancelling confirmation does not persist recovery.

If an acceptance response is uncertain, retry the exact proposal
while the current interface retains it, or reload to inspect
the authoritative saved result.

Use the guarded, disposable FA2 PostgreSQL environment for
automated integration tests. Never point those tests at
valuable development or production data.

The FA2 PostgreSQL switches are
`TIMEWISE_FA2_RECOVERY_PG_TESTS` and
`TIMEWISE_FA2_LOCK_PG_TESTS`.

Their matching test database URL variables must point only
to the verified isolated test database. Consult the guarded
fixtures before enabling either suite.

The November 25 completion evidence is documented in
[FA2 completion record](../architecture/FA2_M9_COMPLETION_2026-11-25.md).
