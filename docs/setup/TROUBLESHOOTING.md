# TimeWise — Local Development Troubleshooting

Sheridan College | INFO 49635 | Elaboration Release Candidate

This guide covers common problems when running the TimeWise
Proof of Concept locally.

Start with [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md) for
the complete installation and startup procedure.

The supported development environment uses:

- React and Vite on 127.0.0.1:5173
- FastAPI on 127.0.0.1:8000
- PostgreSQL 18 on 127.0.0.1:5432
- Docker Compose for PostgreSQL
- Development-only local-demo authentication
- Configured Auth0/OIDC authentication and student registration

All commands assume the TimeWise-PoC repository root unless
otherwise specified.

## 1. Git reports "not a git repository"

### Symptom

```text
fatal: not a git repository
```

### Cause

Your terminal is outside the Git repository.

### Resolution

Check your location:

```powershell
Get-Location
```

Navigate to the folder containing .git, backend, frontend,
README.md, and compose.yaml.

Example:

```powershell
Set-Location .\TimeWise-PoC
git status --short
git branch --show-current
```

Do not run `git init` to fix this problem.

## 2. Docker is installed but not running

### Symptoms

- Cannot connect to the Docker daemon.
- Docker Compose cannot start PostgreSQL.
- Docker commands report an unavailable engine.

### Resolution

Start Docker Desktop or the Docker Engine.

Verify:

```bash
docker info
docker compose version
```

Only proceed when Docker can communicate with its engine.

## 3. PostgreSQL port 5432 is already allocated

### Symptom

```text
bind: address already in use
```

### Cause

Another PostgreSQL process or container already uses port 5432.

### Diagnosis

```bash
docker ps -a
```

On Windows PowerShell:

```powershell
Get-NetTCPConnection -LocalPort 5432 -State Listen `
    -ErrorAction SilentlyContinue
```

### Resolution

If the existing container is `timewise-postgres` and it
contains your development database, continue using that
container instead of starting a second one.

Do not delete or recreate the existing database to resolve
a port conflict.

Do not run two PostgreSQL servers against the same volume.

## 4. Docker Compose reports an external volume is missing

### Symptom

```text
external volume "timewise-postgres-data" not found
```

### Cause

The Compose configuration deliberately uses an external
Docker named volume.

### Resolution

For a fresh installation only:

```bash
docker volume create timewise-postgres-data
docker compose up -d postgres
```

If a database already exists in another volume, investigate
that existing volume before creating or switching anything.

Never delete an existing volume just to make Compose start.

## 5. PostgreSQL rejects the password

### Symptoms

```text
password authentication failed
```

or:

```text
connection to server failed
```

### Possible causes

- Incorrect database password.
- Incorrect connection URL.
- Special characters in the URL were not encoded.
- The database was initialized with a different password.
- PostgreSQL is not yet ready.

### Diagnosis

For a standalone container:

```bash
docker exec timewise-postgres \
    pg_isready -U timewise_dev -d timewise_dev
```

For a Compose-managed container:

```bash
docker compose exec postgres \
    pg_isready -U timewise_dev -d timewise_dev
```

The connection URL should use this format:

```text
postgresql+psycopg://timewise_dev:PASSWORD@127.0.0.1:5432/timewise_dev
```

Replace PASSWORD with the actual database password.

Do not paste credentials into Jira issues, GitHub discussions,
terminal screenshots, or support messages.

### Important

Changing `TIMEWISE_POSTGRES_PASSWORD` does not reset the
password of an existing initialized PostgreSQL database.

Do not delete a database volume as a password-reset method.

## 6. FastAPI reports that the database is not configured

### Symptom

```text
Database is not configured.
```

### Cause

The backend process does not have TIMEWISE_DATABASE_URL
configured.

### Resolution

Load the local environment variables into the same terminal
that starts FastAPI.

Windows PowerShell:

```powershell
Test-Path Env:\TIMEWISE_DATABASE_URL
```

macOS / Linux:

```bash
test -n "$TIMEWISE_DATABASE_URL" && echo "Configured"
```

These checks do not print the connection password.

Creating `.env` alone does not automatically configure
the FastAPI process.

Refer to Section 4 of LOCAL_DEVELOPMENT.md.

## 7. Alembic migrations fail

### Possible causes

- PostgreSQL is not running.
- TIMEWISE_DATABASE_URL is missing.
- The database credentials are incorrect.
- The database schema has an unexpected migration history.

### Diagnosis

From the backend directory:

Windows:

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic heads
```

macOS / Linux:

```bash
.venv/bin/python -m alembic current
.venv/bin/python -m alembic heads
```

### Resolution

After confirming the database connection:

```bash
python -m alembic upgrade head
```

Use the correct virtual-environment Python executable.

Do not manually delete tables, modify alembic_version, or
run `alembic stamp` without reviewing the actual schema.

## 8. Python virtual environment problems

### Symptoms

```text
ModuleNotFoundError
```

```text
No module named fastapi
```

or the expected Python executable is missing.

### Resolution

Confirm that the virtual environment exists.

Windows PowerShell:

```powershell
Test-Path .\backend\.venv\Scripts\python.exe
```

macOS / Linux:

```bash
test -f backend/.venv/bin/python
```

If it has not been created, follow Section 3 of
LOCAL_DEVELOPMENT.md.

Install the tracked backend dependencies:

Windows:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install `
    -r backend/requirements.txt
```

macOS / Linux:

```bash
backend/.venv/bin/python -m pip install \
    -r backend/requirements.txt
```

Use the virtual environment's interpreter rather than
assuming the system Python has the required packages.

## 9. React or Vite cannot start

### Symptoms

- npm reports missing dependencies.
- Vite fails to start.
- The application cannot find a React package.

### Resolution

From the repository root:

```bash
npm ci --prefix frontend
npm --prefix frontend run build
```

Then start Vite using LOCAL_DEVELOPMENT.md.

The frontend uses the tracked package-lock.json.

Do not delete the lockfile to fix installation problems.

Check your Node.js version:

```bash
node --version
npm --version
```

## 10. Port 8000 or 5173 is already in use

### Cause

A previous FastAPI or Vite process may still be running.

### Diagnosis — Windows

```powershell
Get-NetTCPConnection -LocalPort 8000,5173 `
    -State Listen -ErrorAction SilentlyContinue
```

### Diagnosis — macOS / Linux

```bash
lsof -nP -iTCP:8000 -sTCP:LISTEN
lsof -nP -iTCP:5173 -sTCP:LISTEN
```

Identify the process before stopping it.

Do not terminate unrelated applications or use forceful
process-killing commands without checking their purpose.

## 11. Authenticated API requests return HTTP 401

### Symptom

    401 Unauthorized

### Local-demo mode

Confirm that the backend and frontend development server
use the intended configuration:

    TIMEWISE_ENVIRONMENT=development
    TIMEWISE_AUTH_MODE=local-demo

Verify the configured demo token and student identity in
backend/.env. The token must contain at least 32 characters.

The Vite development proxy attaches the demo bearer token
server-side.

Restart both servers after configuration changes.

### Auth0/OIDC mode

Verify that the application is running in the intended OIDC
configuration and that the student has completed login.

Check the configured issuer, API audience, frontend Auth0
configuration and access-token validity. A missing, expired
or invalid access token can produce HTTP 401.

Do not substitute an ID token for an API access token.

A valid external identity without an internal student
registration is a separate HTTP 403 condition.

### Security precautions

Do not place authentication secrets in React source code,
browser storage or VITE_ environment variables.

Never expose the local-demo proxy to a public network.
Do not disable authentication to resolve a 401 response.

See the root README and LOCAL_DEVELOPMENT.md for the
supported authentication configuration procedures.

## 12. Authenticated API requests return HTTP 503

### Symptom

```text
Student authentication is not configured.
```

or:

```text
Local authentication configuration is incomplete.
```

### Cause

The selected authentication mode may be unsupported, its
required configuration may be incomplete, or the trusted
identity infrastructure may be unavailable.

### Resolution

Check the backend process environment configuration.

Local-demo authentication is intentionally unavailable unless
TIMEWISE_ENVIRONMENT=development and
TIMEWISE_AUTH_MODE=local-demo.

The backend accepts staging or production with
TIMEWISE_AUTH_MODE=oidc when the required OIDC configuration
and identity infrastructure are available.

Auth0 frontend login is implemented, but setting the backend
mode alone does not establish a working authentication flow.

Check the issuer, audience, JWKS configuration and database
availability. Restart the servers after changing configuration.

Unknown but valid external identities may require explicit
account registration, as described in Section 22.

Never bypass these authentication guards.

## 13. Student record not found

### Symptom

```text
404 Student record not found.
```

### Cause

The configured demo student UUID does not exist in the
connected PostgreSQL database.

### Resolution

Verify which local database is being used.

Then perform the demo student provisioning procedure in
Section 7 of LOCAL_DEVELOPMENT.md.

Use the same TIMEWISE_DEMO_STUDENT_ID when restarting the
application.

Do not delete the database or generate a new student ID
during every startup.

## 14. The course API returns an empty array

### Symptom

```json
[]
```

### Explanation

This is normal for a newly provisioned student who has no
saved courses.

An empty array with HTTP 200 means authentication and course
retrieval succeeded.

It is not a database error.

## 15. React cannot reach FastAPI

### Symptom

```text
Cannot reach the TimeWise API.
```

### Diagnosis

Verify the backend health endpoint:

```text
http://127.0.0.1:8000/api/v1/health
```

Verify Vite:

```text
http://127.0.0.1:5173
```

The frontend development proxy forwards `/api` requests
to FastAPI on port 8000.

### Resolution

- Ensure FastAPI is running.
- Ensure Vite is running.
- Confirm the ports match the configuration.
- Check the FastAPI and Vite terminal output.
- Restart Vite after changing its process environment.

A successful Vite production build does not prove that
the backend is running.

## 16. Data disappears when switching student IDs

### Explanation

TimeWise stores courses, tasks, availability, commitments,
and study plans under a student identity.

Changing TIMEWISE_DEMO_STUDENT_ID causes the application
to access a different student's records.

### Resolution

Keep the same demo UUID across restarts.

Verify that the backend connects to the expected database
and that the corresponding student record exists.

Do not remove ownership checks to make data visible.

## 17. Study-plan results differ from the demo endpoint

### Explanation

TimeWise currently has two planning API paths.

The demonstration planning endpoint:

```text
POST /api/v1/demo/planning/generate
```

accepts supplied planning inputs and returns detailed
priorities, explanations, allocations, and study blocks.
It does not persist the generated plan.

The persistent planning endpoint:

```text
PUT /api/v1/planning/plans/{plan_id}
```

loads saved student data and persists a generated study plan.

Since M8 PR #9, the persistent API also returns `evaluated_at`,
`priorities`, `allocations`, and `explanation_available`; it stores
original explanation/allocation snapshots alongside study blocks.
A legacy plan may return `explanation_available=false` and empty
explanations. This is expected when no historical snapshot exists.

`GET /api/v1/planning/plans/latest` returns the most recently
generated plan for the authenticated student, or HTTP 404 if no
saved plan exists. Treat a 404 as a first-use state, but display
other failures (401/503/500) rather than calling them “no plan”.

The demo API still accepts unsaved request-supplied inputs; the
persistent API schedules only PostgreSQL-saved student data.
Do not assume the two request contracts are identical.

## 18. PostgreSQL integration tests are skipped

### Symptom

Pytest reports skipped PostgreSQL integration tests.

### Explanation

Some database integration tests are deliberately gated by:

```text
TIMEWISE_PG_TESTS=1
```

### Resolution

Run normal backend tests first.

Enable PostgreSQL integration testing only after verifying
that the selected local database is appropriate for tests.

Review test fixtures and cleanup behavior before running
tests against a database containing important records.

Skipped PostgreSQL tests are not equivalent to successful
PostgreSQL integration tests.

## 19. Git accidentally detects a credential file

### Resolution

Do not stage or commit the file.

Confirm the ignore rules:

```bash
git check-ignore -v --no-index .env
git status --short
```

If a credential was committed or published, remove it from
future commits and rotate the exposed credential immediately.

Adding a file to .gitignore does not automatically untrack
a file that Git already tracks.

Never send the contents of .env for debugging.

## 20. PostgreSQL data protection

The local Docker volume is:

```text
timewise-postgres-data
```

Do not run destructive database cleanup commands without
reviewing their effects.

In particular, avoid:

```text
docker compose down -v
docker volume rm timewise-postgres-data
docker system prune --volumes
```

A normal application restart should not require deleting
PostgreSQL data.

## 21. Before requesting team support

Collect the following non-secret information:

1. Your operating system.
2. Relevant Python, Node.js, and Docker versions.
3. The command that failed.
4. The complete error message with credentials redacted.
5. Whether the PostgreSQL container is running.
6. The current Git branch and short status.
7. Whether the problem occurs in FastAPI, Vite, or Docker.

Useful commands:

```bash
git status --short
git branch --show-current
docker ps -a
docker compose version
```

Never share passwords, bearer tokens, .env contents,
database dumps, or real student data.

For additional setup guidance, see LOCAL_DEVELOPMENT.md.


## 22. External identity is valid but access is denied (HTTP 403)

In OIDC mode, a valid access token can receive:

    403 Student account is not provisioned.

This means the verified external identity is not linked to
an internal TimeWise student account.

The current application supports explicit account registration
when the operator configures:

    TIMEWISE_SELF_REGISTRATION=enabled

Use the supported account creation interface after Auth0
authentication. The dedicated account endpoint performs
registration; ordinary protected functional-area endpoints
do not automatically create students.

If self-registration is disabled, contact the authorized
TimeWise administrator for identity provisioning.

See:

- [Auth0 integration](../architecture/S24.8-auth0-integration.md)
- [Student self-registration](../architecture/S24.9-student-self-registration.md)

Do not bypass the identity mapping or supply an arbitrary
student UUID from the browser.

## 23. OIDC authentication unavailable (HTTP 503)

Verify the configured authentication mode and backend OIDC
issuer, audience and JWKS URI without exposing secrets.

The frontend Auth0 audience must correspond to the API
audience configured in the backend.

The selected database must have the schema required by the
current checked-out application, including external identity
mapping and account registration support.

Review the selected database before running Alembic migrations.
Do not downgrade, reset or recreate a valuable database simply
to resolve an authentication error.

Identity-storage failures can also result in HTTP 503.

See:

- [Local development configuration](LOCAL_DEVELOPMENT.md)
- [Auth0 integration](../architecture/S24.8-auth0-integration.md)
- [Student registration](../architecture/S24.9-student-self-registration.md)

Configured local Auth0 authentication is not evidence of a
public production deployment.

## 24. Planning demo endpoint returns HTTP 404

The unauthenticated demo endpoint is intentionally **not mounted**
except when both `TIMEWISE_ENVIRONMENT=development` and
`TIMEWISE_AUTH_MODE=local-demo` are set before application creation.
A 404 in production, staging, or an unconfigured environment is
expected. Do not expose this demo route publicly to work around it.

## 25. Historical study-plan explanations are unavailable

Historical revision retrieval now returns the selected
revision's original archived blocks and stored planning
evidence where available.

Legacy revisions without generation snapshots can return:

    explanation_available=false

This is an expected historical-data limitation, not a reason
to regenerate or modify the archived revision.

Historical priority scores are not recalculated using
current inputs.

A missing or inaccessible revision returns HTTP 404.
Invalid stored generation evidence encountered during
serialization may return HTTP 500.

Preserve the historical records and investigate the relevant
source and validation evidence. Do not fabricate a missing
snapshot.

## 26. A study-session report returns HTTP 422

A new report is eligible only after the scheduled historical
study session has ended.

Its timestamp must satisfy:

    session_end <= reported_at <= current_server_time

Typical rejection details include:

- Study session has not ended.
- Report timestamp must not precede the study session end.
- Report timestamp must not be in the future.

Check the selected historical block, the reported timestamp
and the server clock.

Do not alter official historical session times or disable
validation merely to submit a report.

Rejected reports do not insert confirmed progress or apply
remaining-effort changes.

Existing exact retries retain their idempotent behaviour.
Conflicting reports remain prohibited.

## 27. A recovery acceptance request returns HTTP 422

Malformed recovery acceptance requests return sanitized
validation messages and Cache-Control: no-store.

This protection avoids returning submitted proposal tokens
or raw request-validation information.

Verify that the request contains the required proposal
reference and explicit confirmation.

Do not manually modify signed proposal tokens or share them
in support messages.

A well-formed request without affirmative confirmation
is also rejected under the explicit-confirmation contract.

HTTP 409 for a stale or otherwise ineligible proposal is a
separate condition. Retrieve a fresh recovery preview and
review it before confirming again.

## 28. Recovery acceptance is unavailable

Read-only recovery previews can operate without a signing key.

Explicit acceptance requires a valid backend
TIMEWISE_RECOVERY_SIGNING_KEY_HEX configuration.

Follow the signing-key setup in LOCAL_DEVELOPMENT.md.
Do not print, transmit or commit signing material.

A review-required proposal cannot be accepted simply by
changing the signing configuration.

If an acceptance response is uncertain, inspect the latest
saved plan and remaining academic effort before initiating
another recovery operation.

## 29. Recommendation ranking falls back to keyword matching

The default hybrid recommendation strategy can use semantic
embeddings and keyword ranking.

If the embedding model cannot be loaded, the application
can fall back to keyword ranking.

The supported keyword-only configuration is:

    TIMEWISE_RESOURCE_RANKING=keyword

This avoids the embedding-model download requirement.

Review backend configuration and model availability before
diagnosing this as a recommendation failure.

Do not describe a keyword-fallback result as evidence that
semantic ranking executed successfully.

## 30. Historical and current validation evidence

Earlier Architectural Release and M9 test totals describe
their original execution checkpoints.

For the current FA2 corrective contracts, consult:

- [API contract matrix](../architecture/API_CONTRACT_MATRIX.md)
- [Historical retrieval validation](../testing/TIM-311-historical-explanation-retrieval.md)
- [Temporal reporting validation](../testing/TIM-312-temporal-report-validation.md)
- [Acceptance validation protection](../testing/TIM-313-recovery-validation-redaction.md)

Consolidated corrective integration verification remains
a separate release checkpoint.
