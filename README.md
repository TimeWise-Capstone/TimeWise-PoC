# TimeWise — Academic Planning & Workload Management

**Sheridan College | INFO 49635 — Computer Science Capstone**
**Elaboration Release Candidate | Fall 2026**

TimeWise is a cloud-oriented academic workload and time-management
application designed for post-secondary students.

It helps students organize courses, academic tasks, deadlines,
grade weights, estimated effort, study availability, and existing
commitments.

Its deterministic scheduling engine uses this information to
prioritize academic work and allocate feasible study blocks.
The integrated application also supports academic-document
intake, explainable study planning, confirmed session progress,
adaptive recovery, workload analytics and learning-resource
recommendations. A personalized effort-estimation backend
also provides read-only suggestions based on student history.

Implementation and verification maturity vary by functional
area. Consult the project status and limitations below.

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

**Last reviewed:** December 7, 2026.

**Validated FA2 corrective candidate:**
`48292e189ba118fdf70208e98f90c7f0def007a1`.

**Verified corrective integration:** [PR #39](https://github.com/TimeWise-Capstone/TimeWise-PoC/pull/39),
merged into `develop` at
`e02c83b402db253990a02a1458d58da555f829bb`.

**Subsequent shared integration:** [PR #40](https://github.com/TimeWise-Capstone/TimeWise-PoC/pull/40),
merged at `f58583b67874c0265ecc42d2b190a123ecd35d5a`.
It changed two browser-test/configuration files without
changing the production application source in PR #39.

TimeWise is an integrated local proof of concept being
prepared for its Elaboration Release. It is not represented
as a completed, independently accepted or publicly deployed
production application.

The FA2 corrective release contains three validated defect
corrections and supporting documentation. All eight corrective
commits were preserved in the approved PR #39 merge, whose
Git tree exactly matches the validated candidate.

### Current implementation by functional area

| Functional area | Source-backed implementation | Remaining boundary |
| --- | --- | --- |
| FA1 - Academic Intake (Marcel) | Student-scoped courses and assessments; restricted course and draft-assessment deletion; text-based syllabus PDF extraction; draft review and confirmation; confirmed assessment handoff to FA2 | Scanned-document OCR and unsupported document formats remain outside the verified scope; independent-user acceptance remains outstanding |
| FA2 - Scheduling and Recovery (Nawaf) | Deterministic priority scoring and explanations; feasible persistent study plans; revision history; confirmed session reporting; read-only recovery previews; explicit recovery acceptance; atomic persistence and progress lineage | Initial plan acceptance before persistence, manual block adjustment, autonomous recovery policies and independent-user acceptance remain outstanding |
| FA3 - Student Experience and Analytics (Rowan) | Workload dashboard, scheduled-block heatmap, study-time summary, adherence and streak analytics, persisted reminder preferences and in-app reminders | Elapsed scheduled activity and scheduled-date streaks are not direct measurements of confirmed completion; external notification delivery, full cross-FA validation and independent-user acceptance remain outstanding |
| FA4 - Personalization and Recommendations (Zain) | Student-scoped recommendation and feedback APIs; keyword and hybrid semantic ranking with fallback; read-only personalized effort-estimation backend using student history | Frontend consumption of effort suggestions has not been established; bounded effort-history measurement, full live validation and independent-user acceptance remain outstanding |

Shared infrastructure includes SQLAlchemy engine/session
management, PostgreSQL transaction coordination, student-scoped
authorization, provider-neutral JWT/OIDC verification, Auth0
frontend authentication and student self-registration.

The presence of these capabilities in source does not establish
that every workflow has passed formal acceptance or that cloud
deployment is complete.

### FA2 Elaboration corrective validation

| Defect | Correction |
| --- | --- |
| TIM-311 | Historical revision retrieval exposes original stored priority explanations and allocations without recalculation or persistence changes |
| TIM-312 | New session reports must satisfy session_end <= reported_at <= current_server_time; invalid reports are rejected without recording progress |
| TIM-313 | Malformed recovery acceptance requests return sanitized HTTP 422 responses with Cache-Control: no-store and without exposing submitted proposal tokens |

The three corrections have passed their recorded targeted
automated validation. TIM-311 and TIM-312 have also passed
dedicated formal corrective retests.

Consolidated regression evidence and exact PR #39 merge
verification are complete. The three corrective Jira defects
are Done. Post-merge CI confirmation and PR #40 browser-test
execution evidence remain separate verification items.

Supporting references:

- [TIM-311 validation](docs/testing/TIM-311-historical-explanation-retrieval.md)
- [TIM-312 validation](docs/testing/TIM-312-temporal-report-validation.md)
- [TIM-313 validation](docs/testing/TIM-313-recovery-validation-redaction.md)
- [FA2 wireframe inventory](docs/inception-reference/wireframes/FA2_WIREFRAMES.md)
- [API contract matrix](docs/architecture/API_CONTRACT_MATRIX.md)

### Development milestones and historical evidence

| Milestone / workstream | Evidence |
| --- | --- |
| M0-M8 | Foundations, deterministic scheduling and persistent React planning implemented |
| S22-S24 | Database lifecycle, transaction concurrency and provider-neutral authentication foundation integrated |
| FA1 | Persistent assessment intake, confirmation handoff and text-based PDF extraction present in the reviewed source |
| FA3 | Dashboard and workload visualization extended with analytics and reminder functionality |
| FA4 | Resource recommendation, feedback and personalized effort-estimation capabilities present in the reviewed source |
| M9 | Explicit adaptive recovery acceptance and transactional persistence technically validated |
| VR.10 corrective work | Three corrections, design/API/wireframe reconciliation and consolidated regression evidence completed; PR #39 merged with exact candidate-tree equivalence |
| Production deployment and independent-user acceptance | Not established by this README |

Earlier Architectural Release and M9 results remain historical
engineering evidence. They are not current consolidated
regression totals.

See the [Architectural Release source status](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md)
and the [November 25 FA2 completion record](docs/architecture/FA2_M9_COMPLETION_2026-11-25.md).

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

TimeWise follows a four-layer modular-monolith architecture.

| Logical layer | Implementation responsibilities |
| --- | --- |
| User Interface | React/Vite student-facing pages, shared components, authentication UI and API clients |
| Application Logic | FastAPI controllers and validation schemas, use-case orchestration, application services and repository contracts |
| Domain | Academic models, scheduling constraints, deterministic priority scoring, allocation, progress reconciliation and resource-related business rules |
| Infrastructure | SQLAlchemy repositories and ORM models, PostgreSQL persistence, database sessions, transaction coordination, Alembic migrations and external integration adapters |

The FastAPI HTTP boundary belongs within Application Logic.
It does not constitute a separate fifth logical layer.

Shared security components support student authentication,
authorization and recovery proposal protection.

Auth0 is an external identity provider accessed through the
configured authentication integration.

The four functional areas represent logical responsibilities
within the integrated application, not four independently
deployed microservices.

The formal Software System Architecture and associated
structural, behavioural and deployment models remain
maintained in the team's shared Visual Paradigm model.

### Important architecture references

- [ADR-001 — Layered Modular Monolith](docs/architecture/ADR-001-layered-modular-monolith.md)
- [ADR-002 — Digital Paper UI](docs/architecture/ADR-002-digital-paper-ui.md)
- [Model-to-Code Traceability](docs/architecture/model-traceability.md)
- [Visual Paradigm / Jira Defence Traceability Register](docs/architecture/VPP_JIRA_DEFENCE_TRACEABILITY.md)
- [Architectural Release Source Status — November 17](docs/architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md)
- [Architectural Release Test Plan](docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md)
- [Priority Policy](docs/architecture/m3-priority-policy.md)
- [API Contracts and Cross-Functional Integration](docs/architecture/API_CONTRACT_MATRIX.md)
- [FA2 Recovery Acceptance Design](docs/architecture/FA2_RECOVERY_ACCEPTANCE_DESIGN.md)
- [FA2 Elaboration Wireframe Inventory](docs/inception-reference/wireframes/FA2_WIREFRAMES.md)
- [FA4 Effort Estimator Contract](docs/architecture/FA4_EFFORT_ESTIMATOR_CONTRACT.md)
- [Current architecture illustration (V3)](docs/TimeWise%20Software%20System%20Architecture%20V3.png)
- [Historical architecture illustration (V2)](docs/TimeWise%20Software%20System%20Architecture%20V2.png)
- [Historical architecture illustration (V1)](docs/TimeWise%20System%20Architecture%20Diagram%20V1.png)
- [S24.6 shared authentication integration](docs/architecture/S24.6-production-auth-integration.md)
- [Architectural Release team handoff](docs/team/TimeWise_Architectural_Release_Team_Handoff.md)

### TimeWise Software System Architecture - V3

![TimeWise Software System Architecture V3](docs/TimeWise%20Software%20System%20Architecture%20V3.png)

V3 is the current high-level architecture illustration.
V1 and V2 are retained as historical architecture references.

The illustration is a simplified communication aid, not a
replacement for the authoritative Visual Paradigm Software
System Architecture or Deployment Model.

Use the formal four-layer model, current source traceability
and implementation limitations to interpret the illustration.
Visual grouping does not establish additional logical layers,
completed feature acceptance or verified cloud deployment.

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
|   |-- inception-reference/ # Historical references and shared wireframes
|   |   `-- wireframes/      # Current FA2 and existing team UI references
|   |-- testing/             # Test plans and corrective validation records
|   |-- setup/               # Team installation and troubleshooting
|   |-- TimeWise System Architecture Diagram V1.png
|   |-- TimeWise Software System Architecture V2.png
|   `-- TimeWise Software System Architecture V3.png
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
| GET | `/api/v1/planning/revisions/{revision_id}` | Retrieve historical schedule and original planning evidence |
| GET | `/api/v1/planning/revisions/{revision_id}/reports` | List session reports |
| GET | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | Retrieve a session report |
| PUT | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | Record temporally eligible confirmed progress |
| POST | `/api/v1/planning/revisions/{revision_id}/recovery/preview` | Calculate recovery without persisting it |
| POST | `/api/v1/planning/revisions/{revision_id}/recovery/accept` | Explicitly accept an eligible signed proposal |

Recovery acceptance requires server-side signing configuration.
See the [Local Development Guide](docs/setup/LOCAL_DEVELOPMENT.md).

Historical revision responses include the original stored
planning evidence where available.

New reports require the archived session to have ended and
must satisfy:

    session_end <= reported_at <= current_server_time

Existing exact retries retain their established idempotent
semantics.

Malformed recovery acceptance requests receive sanitized
HTTP 422 responses with Cache-Control: no-store. This
protection is specific to acceptance request validation.

### Additional registered API areas

| Functional area | Representative endpoint | Purpose |
| --- | --- | --- |
| FA1 | `POST /api/v1/syllabus/extract` | Extract reviewable suggestions from a text-based syllabus PDF |
| FA3 | `GET /api/v1/analytics/study-time-summary` | Retrieve study-effort summary |
| FA3 | `GET /api/v1/analytics/plan-adherence` | Retrieve adherence metrics |
| FA4 | `POST /api/v1/resources/recommendations` | Retrieve learning-resource recommendations |
| FA4 | `POST /api/v1/resources/feedback` | Submit recommendation feedback |
| FA4 | `GET /api/v1/effort-estimates/tasks/{task_id}` | Retrieve a read-only personalized effort suggestion |
| Shared | `POST /api/v1/account` | Provision an eligible authenticated student account |

The December 7 source-derived API inventory contains 40
always-registered application operations:

| Functional responsibility | Operations |
| --- | ---: |
| FA1 - Academic Intake | 9 |
| FA2 - Scheduling and Recovery | 16 |
| FA3 - Analytics and Reminders | 8 |
| FA4 - Recommendations and Estimation | 4 |
| Shared Health and Account Management | 3 |
| Total | 40 |

One additional stateless planning operation is registered
only in explicit development/local-demo mode.

The tables above show representative endpoints. The complete
inventory is maintained in the API contract matrix.

Framework documentation routes are excluded from these
counts. Fresh runtime OpenAPI comparison remains part of
consolidated integration verification.

Consult the running application's generated OpenAPI
documentation at `http://127.0.0.1:8000/docs` for the routes
registered in the active configuration.

See the [API contract matrix](docs/architecture/API_CONTRACT_MATRIX.md)
for documented contracts, historical integration evidence and
the three FA2 corrective amendments.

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

PostgreSQL integration tests are opt-in and require explicitly
isolated database configurations. Dedicated test profiles
validate the database URL, database name, username, non-default
host port and additional safety conditions.

See the [PostgreSQL integration-test configuration](docs/testing/postgresql-integration-test-configuration.md)
before enabling database-gated tests.

Never point integration-test fixtures at a valuable development
or production database.

### Frontend production build

```powershell
npm --prefix frontend run build
```

### Elaboration corrective verification - December 7, 2026

| Corrective scope | Recorded passing results |
| --- | --- |
| TIM-311 historical explanation retrieval | 199 targeted backend cases; 40 frontend unit cases; 9 browser cases; successful frontend build |
| TIM-311 formal corrective retest | 6/6 procedures passed using the real React, FastAPI and isolated PostgreSQL workflow |
| TIM-312 temporal reporting validation | 189 targeted automated cases |
| TIM-312 formal corrective retest | 7/7 procedures passed through the real API and isolated PostgreSQL |
| TIM-313 acceptance validation protection | 342 targeted automated cases |

The corrective suites overlap and were executed at different
checkpoints. Their results must not be added together or
presented as a fresh consolidated regression total.

TIM-313 supplemental real-PostgreSQL HTTP validation passed
all six recorded malformed-request scenarios, including safe
HTTP 422 responses, no-store, no proposal-token reflection
and unchanged database snapshots.

The original formal validation records and failed-case
evidence are retained. Corrective retests are separate
evidence, not retroactive changes to the original execution.

See the individual corrective validation documents linked
in Section 1.

### Consolidated corrective regression evidence

| Test group | Distinct scenarios with passing evidence |
| --- | ---: |
| Backend, including separately executed opt-in profiles | 1435 |
| Frontend unit tests | 40 |
| Playwright browser tests | 103 |
| Total | 1578 |

The production frontend build passed. These results reconcile
distinct passing scenarios across multiple recorded checkpoints;
they do not represent one simultaneous test-suite execution.

The original formal FA2 execution recorded 18 Pass and 2 Fail
across 20 cases. Separate corrective retests subsequently passed
TC-FA2-09 (6/6 procedures) and TC-FA2-10 (7/7 procedures).
The latter used the real API and isolated PostgreSQL rather
than repeating every original browser procedure.

All 20 FA2 Jira Test Cases now have current Pass dispositions.
Original failures and subsequent retest evidence are preserved.

PR #39 was approved and merged with exact validated tree
equivalence. Both pre-merge GitHub Actions jobs passed as
reported by the tester. Post-merge CI confirmation remains
outstanding in this evidence record.

PR #40 subsequently changed Playwright configuration and added
one authentication scenario. Its integrated browser results
are not included in the 1578 passing scenarios above.

Independent-user acceptance and production deployment have
not been established.

### Historical development verification - November 25, 2026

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

The following boundaries distinguish implemented source
capabilities from outstanding requirements and verification.

- **FA1:** Text-based syllabus PDF extraction, persistent
  assessments and confirmation handoff are implemented.
  Scanned-document OCR and unsupported input formats are not
  established within the verified scope.
- **FA2:** Persistent plan generation, historical explanations,
  confirmed reporting and explicit adaptive recovery acceptance
  are implemented. Initial study-plan acceptance before saving
  and manual study-block adjustment remain outstanding
  requirements. Ordinary plan generation currently persists
  its result directly.
- **FA2 / FA4 integration:** Confirmed academic progress is
  bounded by the planned study-session duration. It must not be
  represented as an unrestricted measurement of actual elapsed
  study effort for personalized effort-estimation training.
  TIM-314 records the agreed deferred correction targeted
  for the second week of January 2027.
- **FA3:** Analytics and reminder preferences are implemented
  in source. Study-time consumption is derived from estimated
  effort minus remaining effort. The activity heatmap uses
  elapsed scheduled blocks for its actual-minute field,
  while study streaks use scheduled study dates. These are
  not direct measurements of confirmed session completion.
  In-app reminders do not establish external notification
  delivery.
- **FA4:** Hybrid resource ranking and keyword fallback are
  implemented. The personalized effort-estimation backend
  returns read-only suggestions, but frontend consumption
  has not been established in the reviewed source.
  Model availability, historical sample sufficiency and
  effort-history measurement limitations affect the available
  suggestions. Feedback-driven model training is not
  established by the current recommendation implementation.
- **Shared infrastructure:** Auth0 authentication and account
  provisioning are implemented. Cloud deployment, production
  operational readiness and complete cross-FA live acceptance
  remain outside the verified scope.
- **Validation:** FA2 corrective regression evidence and
  PR #39 integration verification are complete. All 20 formal
  FA2 cases have passing dispositions across original and
  corrective executions. Independent-user acceptance,
  post-merge CI confirmation, PR #40 browser validation and
  final administrative closure remain outstanding.

TimeWise remains an integrated local proof of concept.
Source implementation, automated test results, formal
validation and production readiness are separate evidence
categories.

The historical Architectural Release records are retained
for provenance. Consult the dated corrective validation
documents for the latest FA2 defect-specific evidence.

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
- [TIM-311 - Historical explanation retrieval](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-311)
- [TIM-312 - Temporal reporting validation](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-312)
- [TIM-313 - Recovery acceptance validation protection](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-313)

These links are tracking references, not assertions that
the linked work items have been completed.

### Historical Inception materials

The original frontend-focused Inception prototype is
preserved separately in the team's PSPI repository.

The [Inception Reference Directory](docs/inception-reference/)
contains historical project reference material.

The existing shared
[wireframe directory](docs/inception-reference/wireframes/)
now also contains the reconciled FA2 Elaboration wireframes.

See the [FA2 wireframe inventory](docs/inception-reference/wireframes/FA2_WIREFRAMES.md)
for the twelve FA2 HTML screens, historical explanation PNG,
model traceability and implementation limitations.

Superseded FA2 wireframe versions remain available through
Git history. Existing Team, FA3 and FA4 wireframes were
preserved during consolidation.

These materials do not replace the implemented application
or the authoritative Visual Paradigm models.

---

**TimeWise — Elaboration Release Candidate**

Designed and developed as a Sheridan College Computer
Science Capstone project.
