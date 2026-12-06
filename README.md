# TimeWise — Academic Planning & Workload Management

**Sheridan College | INFO 49635 — Computer Science Capstone**
**Architectural Release | Fall 2026**

TimeWise is a cloud-oriented academic workload and time-management
application designed for post-secondary students.

It helps students organize courses, academic tasks, deadlines,
grade weights, estimated effort, study availability, and existing
commitments.

Its deterministic scheduling engine uses this information to
prioritize academic work and allocate feasible study blocks.
The longer-term product direction includes academic-document
intake, explainable recommendations, progress analytics, and
adaptive scheduling.

This repository contains the integrated TimeWise Proof of
Concept (PoC), including the React frontend, FastAPI backend,
database migrations, automated tests, and local development
infrastructure.

## Commands to run locally

Frontend terminal (in the `TimeWise-PoC` root):

```powershell
npm run dev --prefix frontend
```

Backend terminal (in `TimeWise-PoC/backend`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

## Running locally: demo or Auth0 login

First-time setup (dependencies, PostgreSQL, migrations, demo
student) is in the [Local Development Guide](docs/setup/LOCAL_DEVELOPMENT.md).
After that, the servers read their settings from `.env` files,
so you do not need to load variables into the terminal.

Backend terminal, from the repository root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

Frontend terminal, from the repository root:

```powershell
npm run dev --prefix frontend
```

Open http://127.0.0.1:5173.

### The mode switch

Set the mode with two lines in `backend/.env`. The Vite dev
server reads the same file, so the frontend always matches the
backend. Restart both servers after changing it.

The values only work as pairs:

| Mode | `TIMEWISE_ENVIRONMENT` | `TIMEWISE_AUTH_MODE` |
|---|---|---|
| Demo, no login | `development` | `local-demo` |
| Real Auth0 login | `production` or `staging` | `oidc` |

Any other combination returns 503 "authentication is not
configured". For example, `development` + `oidc` does not work.

- **Demo mode** skips the login screen. Every request acts as
  the single demo student in `TIMEWISE_DEMO_STUDENT_ID`.
- **Auth0 login mode** shows the real Auth0 login page. It also
  needs the `TIMEWISE_OIDC_*` values in `backend/.env` and the
  `VITE_AUTH0_*` values in `frontend/.env`. Ask the Auth0 tenant
  owner for these.

> **Use Auth0 login mode with caution.** It is not a sandbox.
> "Create account" creates a real user in the team's Auth0
> tenant, and everything you enter is saved to your local
> database under that account. If you sign in with the same
> account again later, you get the same data back. Use a
> dedicated test account, and delete test users in the Auth0
> dashboard when you no longer need them.

## 1. Project Status

**Last reviewed:** November 25, 2026 - M9.6.8 final FA2 validation on `feature/m9-fa2-adaptive-recovery`, commit `f404e880e61ff27076c5da908051724df9dcc024`. All 1,198 established regression cases passed freshly, the frontend production build passed, and a separate live React-FastAPI-PostgreSQL recovery journey passed. See the [FA2 technical completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md). Formal team and independent-user acceptance remain pending.

TimeWise is an integrated **local proof of concept**, not a completed or publicly deployed product. The shared FastAPI application, React UI and PostgreSQL persistence expose implemented workflows with differing levels of end-to-end verification.

### Current implementation by functional area

| Functional area | Source-backed implementation | Remaining boundary |
| --- | --- | --- |
| FA1 — Academic Intake (Marcel) | Authenticated persistent courses and assessments; FA1 React CRUD/confirmation; confirmed assessment creates an FA2 academic task; edit persistence regression locally verified | PDF upload/extraction and formal FA-owner/independent-user acceptance remain outstanding |
| FA2 - Scheduling & Recovery (Nawaf) | Student-scoped scheduling inputs; deterministic priorities and explanations; feasible persistent study plans; historical revisions; confirmed session reporting; read-only recovery previews; authenticated student-confirmed recovery acceptance; atomic effort reconciliation, lineage and exact retries | Manual block overrides, autonomous recovery policies, independent-user acceptance and complete live cross-FA validation remain outstanding |
| FA3 — Student Experience & Analytics (Rowan) | API-backed home/analytics dashboard, planned workload heatmap; applicable mocked Playwright tests passed in the 43-test run | Completion/adherence history and reminder delivery remain future work; full live multi-FA acceptance pending |
| FA4 — Recommendations (Zain) | Authenticated recommendation/feedback endpoints, keyword ranking and fallback, 43-resource PostgreSQL catalogue, saved feedback and React page | Semantic embeddings, feedback-driven reranking, independent-user acceptance and full cross-FA demonstration remain outstanding |

Shared infrastructure includes app-scoped SQLAlchemy engine/session lifecycle (S22), PostgreSQL same-student planning serialization (S23), provider-neutral backend JWT/OIDC validation plus mapped student identities (S24), and Auth0 frontend sign-in with student self-registration (S24.8, S24.9). Auth0 sign-in has not been deployed to the cloud. The unauthenticated demo planning endpoint is mounted only in explicit `development` + `local-demo` mode.

### Architectural Release milestones

| Milestone / workstream | Evidence in this snapshot |
| --- | --- |
| M0–M8: foundations, scheduling, persistent React planning | Implemented; historical M8 PostgreSQL/F5 checks documented below |
| S22–S24: database lifecycle, concurrency and backend identity foundation | Integrated into `develop`; real IdP and browser login remain separate |
| FA3: saved-plan-backed dashboard | Integrated; mocked browser coverage passed in local 43-test Playwright run (separate from real database end-to-end acceptance) |
| FA4: curated recommendation and feedback vertical slice | Source integrated in FastAPI/React; keyword ranker, fallback, resource migration and student-scoped feedback present |
| FA1: confirmed assessment intake and PDF extraction | Manual assessment CRUD/confirmation and FA2 task handoff implemented; edit persistence locally verified; PDF extraction deferred |
| M9: responsible adaptive recovery | Core FA2 recovery implemented and technically validated, including explicit confirmation, durable acceptance, protected sessions, repeated recovery and live browser-to-PostgreSQL persistence |
| AWS production deployment and formal end-user acceptance | Not verified |

The current status combines source-backed implementation and scoped local validation evidence. Live FA2 recovery has passed. This does not establish complete live cross-FA acceptance, formal team approval, rubric completion or production readiness. The [Architectural Release Source Status](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md) remains historical evidence; see the [current FA2 completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md) for the November 25 implementation and verification.

### M9 adaptive recovery and explicit acceptance

Students can inspect immutable historical study-plan revisions,
record confirmed session outcomes and request explainable
recovery previews.

The recovery workflow:

- Distinguishes unreported sessions from confirmed missed sessions.
- Reconciles remaining effort using confirmed progress.
- Protects active and future study sessions.
- Returns ready, partial or needs-review results.
- Explains priorities, proposed blocks and any unscheduled effort.
- Requires explicit student confirmation before accepting recovery.
- Revalidates authoritative evidence and proposal freshness.
- Atomically persists effort, the revised plan and a durable receipt.
- Preserves original revision history and retained-session lineage.
- Refreshes saved academic effort and schedule data after acceptance.

Previewing is read-only. Review-required results cannot be accepted.
Cancellation does not submit an acceptance request.

Real PostgreSQL verification demonstrated repeated recovery from
180 to 150 to 130 minutes of remaining effort without duplicate
progress deductions.

Partial recovery preserved 150 minutes of required academic work,
scheduled 130 minutes and explicitly recorded a 20-minute shortfall.

The live browser journey verified progress reporting, review-required
recovery, cancellation, explicit acceptance and persistence after reload.

See the [API contract matrix](docs/architecture/API_CONTRACT_MATRIX.md),
[model traceability](docs/architecture/model-traceability.md) and
[FA2 completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md).
## 2. Functional Areas

TimeWise is organized around four functional areas.

| Area                                    | Champion | Responsibilities                                                                         |
| --------------------------------------- | -------- | ---------------------------------------------------------------------------------------- |
| FA1 — Academic Intake                   | Marcel   | Courses, assessments, academic information intake, validation and confirmation           |
| FA2 — Scheduling & Recovery             | Nawaf    | Deterministic prioritization, study capacity, block allocation and adaptive regeneration |
| FA3 — Student Experience & Analytics    | Rowan    | Student dashboard, workload visualization, progress and analytics                        |
| FA4 — Personalization & Recommendations | Zain     | Learning-resource recommendations, feedback and personalization                          |

The functional areas share application infrastructure and
a common student data model.

Features described in the team's requirements and design
models are not necessarily fully implemented in the PoC.
Consult the implementation status and limitations below.

## 3. Technology Stack

| Component             | Technology                                                  |
| --------------------- | ----------------------------------------------------------- |
| Frontend              | React 18, Vite 5, React Router                              |
| Backend               | Python, FastAPI, Pydantic                                   |
| Application services  | Python application-layer modules                            |
| Domain                | Framework-independent Python scheduling and academic models |
| Persistence           | PostgreSQL 18, SQLAlchemy 2                                 |
| Database migrations   | Alembic                                                     |
| Local infrastructure  | Docker and Docker Compose                                   |
| Backend testing       | Pytest and FastAPI TestClient                               |
| Frontend testing      | Playwright                                                  |
| Architecture modeling | Visual Paradigm and supporting PlantUML references          |

The current development configuration runs React and
FastAPI on the host computer, with PostgreSQL in Docker.

A custom application Dockerfile is not required for this
local configuration. Containerizing the application services
remains a possible later deployment step.

## 4. Architecture

TimeWise follows a layered, modular-monolith approach.

The current code is organized around these boundaries:

1. **User interface:** React pages and API client.
2. **API boundary:** FastAPI routers, validation contracts and
   development authentication.
3. **Application services:** Planning orchestration and
   persistence-facing application workflows.
   Shared student authentication is exposed via the FastAPI dependency
   and backed by security and infrastructure components.
4. **Domain:** Academic rules, priorities, availability,
   commitments, study capacity and allocation.
5. **Infrastructure:** SQLAlchemy repositories, PostgreSQL
   models, sessions and Alembic migrations.

These are implementation boundaries, not a claim that the
formal Visual Paradigm architecture contains five UML layers.

The formal architecture diagrams and their canonical layer
organization are maintained separately in the team's shared
Visual Paradigm model.

The backend is a modular monolith, not four deployed
microservices.

### Important architecture references

- [ADR-001 — Layered Modular Monolith](docs/architecture/ADR-001-layered-modular-monolith.md)
- [ADR-002 — Digital Paper UI](docs/architecture/ADR-002-digital-paper-ui.md)
- [Model-to-Code Traceability](docs/architecture/model-traceability.md)
- [Architectural Release Source Status — November 17](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md)
- [Architectural Release Test Plan](docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md)
- [Priority Policy](docs/architecture/m3-priority-policy.md)
- [Current architecture overview (V2)](docs/TimeWise%20Software%20System%20Architecture%20V2.png)
- [Previous architecture overview (V1)](docs/TimeWise%20System%20Architecture%20Diagram%20V1.png)
- [S24.6 shared authentication integration](docs/architecture/S24.6-production-auth-integration.md)
- [Architectural Release team handoff](docs/team/TimeWise_Architectural_Release_Team_Handoff.md)

The architecture PNG is an illustrative implementation-and-roadmap
overview, **not** the authoritative Visual Paradigm Software System
Architecture or Deployment Model. The illustration predates the November 17 FA3/FA4 integrations; use current code and the dated source status
to distinguish verified implementation from future components. The formal Visual Paradigm
model remains authoritative for the graded UML deliverables.

Architectural decisions and diagrams must be reconciled with
actual implementation and team review before being described
as formally approved.

## 5. Repository Structure

```text
TimeWise-PoC/
|
|-- backend/
|   |-- app/
|   |   |-- api/v1/           # HTTP endpoints and schemas
|   |   |-- application/      # Application services and ports
|   |   |-- domain/           # Academic and scheduling rules
|   |   |-- infrastructure/   # SQLAlchemy models and repositories
|   `-- security/         # Provider-neutral JWT verification
|   |-- migrations/          # Alembic migrations
|   |-- tests/               # Backend automated tests
|   `-- requirements.txt
|
|-- frontend/
|   |-- src/
|   |   |-- pages/           # Student-facing interface
|   |   |-- components/      # Shared UI components
|   |   `-- services/        # Frontend API client
|   |-- e2e/                 # Playwright tests
|   `-- package.json
|
|-- docs/
|   |-- architecture/        # Architecture decisions and references
|   |-- team/                # Architectural Release handoff / owners
|   |-- inception-reference/ # Historical prototype references
|   |-- setup/               # Team installation and troubleshooting
|   |-- TimeWise System Architecture Diagram V1.png
|   `-- TimeWise Software System Architecture V2.png
|
|-- scripts/                 # Repository utilities
|-- compose.yaml             # Local PostgreSQL service definition
|-- .env.example             # Non-secret configuration template
|-- .gitignore
`-- README.md
```

## 6. Getting Started

### Prerequisites

Install:

- Git
- Docker with Docker Compose
- Python 3.12 or newer
- Node.js 20 or newer, with npm

The team's current development environment has successfully
used Python 3.14.6. Other Python versions and operating
systems require normal installation and test verification.

### Complete setup instructions

**Follow the [Local Development Guide](docs/setup/LOCAL_DEVELOPMENT.md).**

That guide covers:

1. Cloning the repository and installing dependencies.
2. Creating the local environment configuration.
3. Starting PostgreSQL 18 using Docker Compose.
4. Applying Alembic database migrations.
5. Provisioning a development student.
6. Starting the FastAPI and React servers.
7. Verifying authenticated API connectivity.
8. Running backend and frontend tests.

### Fresh-installation overview

From the repository root, install the dependencies.

Windows PowerShell:

```powershell
python -m venv backend/.venv

.\backend\.venv\Scripts\python.exe -m pip install `
    -r backend/requirements.txt

npm ci --prefix frontend

Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Configure the root `.env` (PostgreSQL password) and
`backend/.env` according to the Local Development Guide
before starting any services.

For a fresh database installation only:

```powershell
docker volume create timewise-postgres-data
docker compose up -d postgres
```

If a PostgreSQL container is already running on port 5432,
do not start a second database. Follow the existing-container
procedure in the setup guide instead.

You must also apply migrations and provision the development
student before using the persistent APIs.

### Local development URLs

| Service                           | URL                                 |
| --------------------------------- | ----------------------------------- |
| React frontend                    | http://127.0.0.1:5173               |
| FastAPI health                    | http://127.0.0.1:8000/api/v1/health |
| FastAPI interactive documentation | http://127.0.0.1:8000/docs          |
| PostgreSQL                        | 127.0.0.1:5432                      |

These addresses apply only when the respective services
are running.

For setup errors, see the
[Troubleshooting Guide](docs/setup/TROUBLESHOOTING.md).

## 7. API Overview

### Health and demonstration

| Method | Endpoint                         | Purpose                                             |
| ------ | -------------------------------- | --------------------------------------------------- |
| GET    | `/api/v1/health`                 | API health status                                   |
| POST   | `/api/v1/demo/planning/generate` | **Local-demo mode only**; nonpersistent scheduling demonstration |

### Authenticated academic courses

| Method | Endpoint                      | Purpose                         |
| ------ | ----------------------------- | ------------------------------- |
| GET    | `/api/v1/courses`             | List the student's courses      |
| GET    | `/api/v1/courses/{course_id}` | Retrieve a student-owned course |
| PUT    | `/api/v1/courses/{course_id}` | Create or update a course       |

### Authenticated scheduling inputs

| Method | Endpoint                                                | Purpose                                 |
| ------ | ------------------------------------------------------- | --------------------------------------- |
| GET    | `/api/v1/scheduling-inputs/tasks`                       | Retrieve academic tasks                 |
| PUT    | `/api/v1/scheduling-inputs/tasks/{task_id}`             | Create or update an academic task       |
| GET    | `/api/v1/scheduling-inputs/availability`                | Retrieve study availability             |
| PUT    | `/api/v1/scheduling-inputs/availability/{window_id}`    | Create or update an availability window |
| GET    | `/api/v1/scheduling-inputs/commitments`                 | Retrieve commitments                    |
| PUT    | `/api/v1/scheduling-inputs/commitments/{commitment_id}` | Create or update a commitment           |

### Authenticated study plans

| Method | Endpoint                           | Purpose                                        |
| ------ | ---------------------------------- | ---------------------------------------------- |
| PUT    | `/api/v1/planning/plans/{plan_id}` | Generate or regenerate a persistent study plan |
| GET    | `/api/v1/planning/plans/{plan_id}` | Retrieve the saved plan and original explanations |
| GET    | `/api/v1/planning/plans/latest` | Retrieve the latest saved student-owned plan (404 when none exists) |

The demonstration API accepts request-supplied inputs and returns
priorities, explanations, allocations, and study blocks without saving.
The persistent API instead loads **saved student-owned inputs** and
stores a versioned explanation/allocation snapshot alongside study
blocks. Its response includes `plan_id`, `blocks`,
`total_scheduled_minutes`, `evaluated_at`, `priorities`, `allocations`,
and `explanation_available`. Historical legacy plans may legitimately
report `explanation_available=false`; do not reconstruct their old
scores from newer inputs.

The persistent APIs require authenticated student identity.
They do not trust a client-supplied student ID.

### Authenticated history, reporting and recovery

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/api/v1/planning/plans/{plan_id}/revisions` | List historical revisions |
| GET | `/api/v1/planning/revisions/{revision_id}` | Retrieve historical schedule |
| GET | `/api/v1/planning/revisions/{revision_id}/reports` | List session reports |
| GET | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | Retrieve a session report |
| PUT | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | Record confirmed progress |
| POST | `/api/v1/planning/revisions/{revision_id}/recovery/preview` | Calculate recovery without persisting it |
| POST | `/api/v1/planning/revisions/{revision_id}/recovery/accept` | Explicitly accept an eligible signed proposal |

Recovery acceptance requires server-side signing configuration.
See the [Local Development Guide](docs/setup/LOCAL_DEVELOPMENT.md).

The complete 27-operation inventory is in the
[API contract matrix](docs/architecture/API_CONTRACT_MATRIX.md).

## 8. Authentication Modes

TimeWise has two authentication modes, selected by the mode switch
in `backend/.env` (see "Running locally: demo or Auth0 login" above).
Accounts and passwords live in Auth0. TimeWise never sees a password
and stores no email or name.

### Demo mode (`development` + `local-demo`)

- No login screen. The Vite dev server attaches a shared demo token
  to every API call, and the backend maps it to the single student
  in `TIMEWISE_DEMO_STUDENT_ID`.
- Needs `TIMEWISE_DATABASE_URL`, `TIMEWISE_DEMO_STUDENT_ID` and
  `TIMEWISE_DEMO_TOKEN` (random, at least 32 characters), plus the
  demo student row in the `students` table.
- The token stays in `backend/.env` and the Vite proxy. It never
  reaches browser code and must never go in a `VITE_` variable.
- For local development only. Never expose it on a network.

### Auth0 login mode (`staging` or `production` + `oidc`)

- **Login:** the React app sends the student to Auth0's hosted login
  page (Authorization Code + PKCE, no client secret). It keeps the
  returned access token in the browser tab's `sessionStorage` and sends
  it as `Authorization: Bearer <token>` on every API call.
- **Backend check:** every request verifies the token's signature
  against Auth0's public keys (JWKS), plus its issuer, audience and
  expiry. It then looks up the Auth0 user in `external_identities` to
  find the TimeWise student. An unknown user gets 403.
- **Account creation:** "Create account" opens Auth0's sign-up screen.
  On return, `POST /api/v1/account` creates the TimeWise student and
  its identity link, and logs it in `account_registration_events`.
  This needs `TIMEWISE_SELF_REGISTRATION=enabled`. Otherwise accounts
  are linked by hand with `python -m scripts.provision_auth0_identity`.
- **Sessions:** the server keeps none. Each request is checked on its
  own. Logging out clears the token and signs out of Auth0.
- **Settings:** `TIMEWISE_OIDC_ISSUER`, `TIMEWISE_OIDC_AUDIENCE` and
  `TIMEWISE_OIDC_JWKS_URI` in `backend/.env`, and `VITE_AUTH0_DOMAIN`,
  `VITE_AUTH0_CLIENT_ID` and `VITE_AUTH0_AUDIENCE` in `frontend/.env`.
  The Auth0 application must allow `http://127.0.0.1:5173/auth/callback`
  as a callback URL for local use.

Known gaps: refresh tokens are not stored, so a student signs in
again when the access token expires. The token in `sessionStorage`
can be read by scripts on the page.

Details: [S24.8 Auth0 integration](docs/architecture/S24.8-auth0-integration.md),
[S24.9 self-registration](docs/architecture/S24.9-student-self-registration.md),
[Auth0 tenant notes](docs/architecture/auth0-tenant-notes.md) and
[S24.6 backend identity contract](docs/architecture/S24.6-production-auth-integration.md).

## 9. Testing and Verification

### Backend tests

From the repository root on Windows:

```powershell
Push-Location backend

.\.venv\Scripts\python.exe -m pytest -q

Pop-Location
```

PostgreSQL-specific integration tests use the additional
`TIMEWISE_PG_TESTS=1` setting and require a configured
local PostgreSQL test environment.

Do not run database integration tests against valuable data
without reviewing their fixtures and cleanup.

### Frontend production build

```powershell
npm --prefix frontend run build
```

### Latest reported development verification - November 25, 2026

M9.6.8B final regression at `f404e88`:

| Test group | Passing cases |
| --- | ---: |
| Standard backend | 1077 |
| Isolated PostgreSQL | 13 |
| Frontend API client | 28 |
| Non-live Chromium | 80 |
| Total | 1198 |

All four groups were freshly executed with zero failures.
The frontend production build passed.
Total regression elapsed time was 141.73 seconds.

Of the 28 standard backend skips, 13 were separately executed
successfully against isolated PostgreSQL. Fifteen other opt-in
backend cases and two legacy live browser API cases remain
outside this regression inventory.

M9.6.8A separately verified the actual browser-to-PostgreSQL
recovery workflow without mocked responses.

See the [FA2 technical completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md).

### Historical M8 development verification

The November 9 M8 checkpoint recorded:

- Standard backend regression: **292 passed, 12 skipped** (database-gated tests were not enabled in this run).
- S21.12S real PostgreSQL HTTP workflow: **passed with full outer-transaction rollback** and fresh-connection record preservation in the approved existing local database.
- React/Vite production build: **passed**.
- Chromium Playwright regression: **22 passed, 2 skipped** (legacy `@live` cases).
- Live React → FastAPI → PostgreSQL generation: **passed** for one development-student plan (two 60-minute blocks; 120 minutes total).
- `GET /plans/latest`, `GET /plans/{plan_id}`, and F5 browser recovery: **passed**, preserving the saved explanation snapshot.
- M8 backend and frontend changes merged through GitHub **PR #9** at `develop` commit `7a45b86`.

**Newer S22–S24 verification (November 12, 2026):**

- **S22:** 297 passed, 12 skipped; real PostgreSQL read-only verification passed.
- **S23:** 298 passed, 13 skipped; isolated PostgreSQL concurrent-generation test passed.
- **S24:** 66 focused security tests passed; full backend regression **354 passed, 14 skipped**, with one nonblocking Starlette/httpx warning.
- **S24 database:** external identity migration `61bb8a94db37` and one rollback-only PostgreSQL mapping integration test passed against **`timewise_s23_test`**. Existing `timewise_dev` was **not migrated** during S24 verification.
- S22, S23 and S24 were merged through PRs #11, #12 and #13; synchronized `develop` is `7d92579`.

These are local development results, not a claim that
continuous integration, a real OIDC provider, public deployment, or all teammate
operating systems have been verified.

### November 17 integrated-source checkpoint

- Reviewed **clean `develop` at `de5af28`** (212-file manifest). Relative to the November 17 `41097b7` snapshot, the changes were the FA3 home/analytics pages and three FA3 Playwright spec files; FA1/FA2/FA4 implementation files did not change in that comparison.
- An isolated backend regression run recorded **395 passed, 14 skipped** against the November 17 source. The skipped tests must not be counted as passes or as live PostgreSQL acceptance.
- The three new FA3 Playwright spec files define **19 mocked-API cases** (9 dashboard + 4 home + 6 responsive viewport cases); their execution is **not verified by this source dump**.
- FA4 has API/application/repository/frontend integration and a seeded catalog migration. Previous review used an isolated SQLite migration; actual FA4 PostgreSQL migration and browser request → feedback → refresh require separate verification.
- No new frontend production-build result, full cross-FA live run, real OIDC login, or public cloud deployment is certified by this documentation checkpoint.

For the versioned per-FA evidence and test matrix see [Source Status](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md) and [Test Plan](docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md).

### Historical November 25, 2026 - M9.6.2 recovery foundation

The recovery foundation has completed its planned local technical
validation on `feature/m9-fa2-adaptive-recovery`, based on
`3f535d1` plus the verified pending foundation changes.

- FA1 and FA2 evidence mutations and recovery previews cooperate
  through a shared student-scoped transaction lock.
- Recovery previews can issue an optional authenticated,
  five-minute proposal reference when signing is configured and
  the proposal is eligible.
- Canonical evidence and computed-proposal fingerprints support
  read-only reconstruction and stale-evidence rejection.
- PostgreSQL tests observed actual blocking between competing
  session-report, task-update, generation and preview endpoints.
- The existing React interface remains read-only. Recovery
  acceptance and automatic plan replacement are not enabled.

Verified local regression evidence:

| Test group | Passing cases |
| --- | ---: |
| Standard backend | 1012 |
| Isolated PostgreSQL | 9 |
| Frontend API client | 26 |
| Non-live Chromium | 75 |
| Consolidated | 1122 |

The production frontend build also passed. The standard backend
suite skipped 24 opt-in cases, of which nine were separately
executed successfully. Fifteen other opt-in cases and two live
browser tests remain outside this passing total.

See the [M9.6.2 foundation validation record](docs/architecture/FA2_RECOVERY_FOUNDATION_VALIDATION.md)
for scope, security contracts, test environments and remaining work.

## 10. Current Limitations

The following remain **unimplemented or incompletely verified** at this checkpoint:

- FA1: full PDF upload, extraction and review-before-confirmation; manual assessment CRUD and confirmation are implemented, with edit persistence locally verified.
- FA1: actual PDF parsing/extraction with a review-before-use path.
- FA2: explicit recovery acceptance, confirmation lead-time policy, accepted-plan composition, progress lineage, durable receipts and transactional persistence are implemented and locally validated. Manual study-block adjustment and autonomous recovery policies remain separate capabilities. Ordinary saved-plan regeneration remains distinct from recovery acceptance.
- FA3: persisted completion/adherence histories and real reminders. The current seven-day heatmap is computed from **scheduled blocks**, not a claim of completed study time.
- FA4: semantic embeddings and learned ranking from stored feedback remain unimplemented. Local PostgreSQL schema/catalog and feedback retrieval were verified, but full end-to-end and independent-user acceptance remain outstanding.
- Shared: Auth0 login and self-registration are implemented but run only locally. Refresh tokens, cloud operations and public deployment remain outstanding.
- Verification: M9.6.8 recorded 1,198 fresh passing regression cases, a successful production build and a separate successful live FA2 recovery journey. Independent-user acceptance, complete live cross-FA integration and formal team approval remain outstanding. Earlier M9 and S25 results remain historical evidence.

This remains an integrated local PoC. Use the [current FA2 completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md) for M9.6 implementation claims and the [dated source status](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md) for historical Architectural Release claims.

## 11. Contribution and Branching Workflow

The team uses the following repository workflow:

- `main`: stable, reviewed integration baseline.
- `develop`: shared development integration branch.
- Feature branches: focused implementation work.
- Pull requests target `develop` for review and testing.
- Avoid direct feature development on `main`.
- Coordinate cross-functional changes with the appropriate
  FA champion.
- Run relevant tests before committing.
- Use descriptive commit messages and document important
  architecture changes.

Never commit environment credentials, access tokens,
private student data, dependency directories, generated
build artifacts or database dumps.

## 12. Project Tracking and Documentation

Architectural and development work is tracked in the team's
Jira projects and shared Visual Paradigm VPository.

Relevant tracking references:

- [TIM-37 — Software Architecture](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-37)
- [TIM-176 — Scheduling Integration](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-176)
- [TIM-177 — Academic Intake Integration](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-177)
- [TIM-178 — Student Experience Integration](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-178)
- [TIM-179 — Recommendation Integration](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-179)

These links are tracking references, not assertions that
the linked work items have been completed.

### Historical Inception materials

The original frontend-focused Inception prototype is
preserved separately in the team's PSPI repository.

The [Inception Reference Directory](docs/inception-reference/)
contains historical README and wireframe materials.

Those references are preserved for provenance and design
traceability. They do not replace the current implementation
or the graded Visual Paradigm models.

---

**TimeWise — Architectural Release Proof of Concept**

Designed and developed as a Sheridan College Computer
Science Capstone project.
