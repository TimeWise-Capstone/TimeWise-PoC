# TimeWise - FA2 Recovery Foundation Validation

**Project:** INFO 49635 - Computer Science Capstone

**Functional area:** FA2 - Scheduling and Adaptive Recovery

**Checkpoint:** M9.6.2J.3A

**Evidence date:** November 25, 2026

**Branch:** `feature/m9-fa2-adaptive-recovery`

**Committed parent baseline:** `3f535d1a5af7e8cdb416e73788cb869f60494024`

**Status:** Local technical foundation validation passed;
documentation and Git checkpoint closure in progress.
Recovery acceptance is not implemented or formally accepted.

## 1. Scope

This record supplements the historical November 17 Architectural
Release and November 24 M9.5.5 validation baselines.

M9.6.2 establishes the evidence, security and transaction
coordination required for a future explicit recovery acceptance
workflow. It does not introduce an acceptance endpoint, accepted
plan persistence, new database migrations or automatic recovery.

The four-layer modular monolith and existing deterministic
recovery calculation remain the architectural foundation.

## 2. Completed foundation responsibilities

| Checkpoint | Implemented responsibility |
| --- | --- |
| A | Shared student-scoped SQLAlchemy transaction-lock helper |
| B | Real PostgreSQL lock, commit, rollback and student-isolation tests |
| C | Persistent plan generation uses the shared lock |
| D | Task, availability and commitment mutations use the shared lock |
| E | Historical session reporting uses the shared lock before block access |
| F | Course and assessment mutations use the same student lock |
| G | Coherent evidence collection and current-plan/revision eligibility |
| H | Versioned canonical evidence and proposal fingerprints |
| I | Authenticated tokens, configuration, issuance and freshness verification |
| J.1 | Backend/frontend regression and optional-token compatibility |
| J.2 | Real PostgreSQL signed recovery and cross-endpoint concurrency |

## 3. Transaction coordination

The production helper `lock_student_for_update` requires an
explicit active outer transaction. It locks the authenticated
student row using PostgreSQL `SELECT ... FOR UPDATE`.

The cooperating HTTP mutation endpoints are:

- `PUT /api/v1/planning/plans/{plan_id}`
- `PUT /api/v1/scheduling-inputs/tasks/{task_id}`
- `PUT /api/v1/scheduling-inputs/availability/{window_id}`
- `PUT /api/v1/scheduling-inputs/commitments/{commitment_id}`
- `PUT /api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report`
- `PUT /api/v1/courses/{course_id}`
- `PUT /api/v1/courses/{course_id}/assessments/{assessment_id}`
- `POST /api/v1/courses/{course_id}/assessments/{assessment_id}/confirm`
- `DELETE /api/v1/courses/{course_id}/assessments/{assessment_id}`

The read-only recovery preview also acquires the shared lock
before collecting evidence and retains it through response
construction and optional signing.

This coordinates the participating transactions. It does not
prevent changes made by unrestricted external SQL or another
writer that bypasses this locking contract.

## 4. Authenticated proposal contract

Existing endpoint:

`POST /api/v1/planning/revisions/{revision_id}/recovery/preview`

The request accepts the original evaluation timestamp and
optional positive maximum block duration. The authenticated
student, revision and generated proposal identity are controlled
by the backend.

The response has an additional nullable `proposal_token` field.
No acceptance route is introduced.

Token properties:

- Versioned HMAC-SHA256 authentication.
- Purpose-specific token claims.
- Student, plan, revision and proposal identity binding.
- Binding to evaluation settings and proposal status.
- SHA-256 fingerprints of canonical evidence and computed output.
- 300-second provisional validity.
- Trusted server-clock checks.
- Maximum encoded length of 4096 characters.
- No default signing secret.

Signing configuration uses `TIMEWISE_RECOVERY_SIGNING_KEY_HEX`.
The key must be securely generated and encoded as exactly 64
lowercase hexadecimal characters.

Only an absent configuration variable disables issuance normally.
An explicitly empty or malformed value is invalid.

The token is authenticated rather than encrypted. Do not expose
it in the UI or logs, and do not treat it as an access token or
a persisted acceptance receipt.

A review-required proposal cannot receive a token. Future
evaluation timestamps and elapsed proposed-session starts also
prevent issuance.

Successful preview responses use `Cache-Control: no-store`.

## 5. Reconstruction and freshness

The application-layer reconstruction service:

1. Authenticates the token before repository access.
2. Reloads current student-owned evidence.
3. Reconstructs the original proposal using signed settings.
4. Compares canonical evidence and proposal fingerprints.
5. Samples the trusted server clock again.
6. Rechecks expiry, temporal classification, proposed-session
   starts and relevant crossed deadlines.
7. Returns a verified in-memory result or rejects stale evidence.

The reconstruction service performs no persistence.

Its caller must acquire and retain the shared student lock.
Future acceptance must perform final validation immediately
before writes and retain the transaction through atomic commit.

## 6. Executed verification

### Standard and frontend regression

| Test group | Cases passed | Most recent evidence |
| --- | ---: | --- |
| Standard backend | 1012 | J.2B, 19.00 seconds |
| Isolated PostgreSQL | 9 | J.2B, 9.20 seconds |
| Frontend API-client | 26 | J.1-R1 |
| Non-live Chromium | 75 | J.1-R1 |
| Total distinct passing cases | 1122 | Consolidated |

Production frontend build: passed in J.1-R1.

The standard backend result includes 24 expected opt-in skips.
Nine of those cases were separately executed in the isolated
PostgreSQL suite; the other 15 were not rerun.

The two live browser cases are excluded from this total.
Focused and earlier regression subsets are not added again.

### Actual PostgreSQL workflow

The J.2A and J.2B fixtures exercised real FastAPI routing,
authentication, SQLAlchemy repositories and PostgreSQL.

The signed workflow established:

- Persistent generation of three 60-minute blocks.
- Review-required handling of an unreported past session.
- Persistent 30-minute partial-session reporting.
- Idempotent report retry and conflicting retry rejection.
- Preservation of 120 minutes in two future sessions.
- Proposal of 30 minutes of new recovery effort.
- Signed HTTP proposal issuance and reconstruction.
- Foreign-student token rejection.
- Stale-token rejection after a committed task-title update.
- Successful reconstruction of refreshed evidence.
- Preservation of plan history and session reports.

### Cross-endpoint concurrency

| Scenario | Owner PID | Waiter PID | Actual result |
| --- | ---: | ---: | --- |
| Report first | 1018 | 1019 | Waiting preview observed committed partial progress |
| Preview first | 1021 | 1022 | Original evidence bound; token stale after update |
| Task first | 1024 | 1025 | Updated evidence bound and reconstructed |
| Generation first | 1027 | 1028 | Superseded revision rejected |
| Lock commit | 1030 | 1031 | Waiting transaction acquired lock after commit |
| Lock rollback | 1033 | 1034 | Waiting transaction acquired lock after rollback |

The different-student scenario also passed.

The backend PIDs identify observed connections during the
recorded run; they are not configuration values.

The four HTTP concurrency cases use test-only synchronization
at the lock boundary and observe PostgreSQL `pg_blocking_pids()`.
The production endpoints, repositories and database locks
remain real.

### Relevant tests

- `backend/tests/infrastructure/test_student_transaction_lock.py`
- `backend/tests/infrastructure/test_student_transaction_lock_pg.py`
- `backend/tests/test_scheduling_inputs_locking_api.py`
- `backend/tests/application/test_recovery_orchestration.py`
- `backend/tests/application/test_recovery_fingerprint.py`
- `backend/tests/application/test_recovery_proposal_fingerprint.py`
- `backend/tests/application/test_recovery_proposal_token.py`
- `backend/tests/application/test_recovery_token_issuance.py`
- `backend/tests/infrastructure/test_fa2_recovery_preview_pg.py`
- `frontend/src/services/planningApi.recovery.test.mjs`
- `frontend/e2e/study-plan-recovery-preview.spec.js`

## 7. Environment and data preservation

- Python 3.14.6.
- SQLAlchemy 2.0.57.
- pytest 9.2.0.
- psycopg 3.3.8.
- Node.js v24.12.0.
- PostgreSQL 18 isolated test container.
- Test database: `timewise_fa2_recovery_test`.
- Test port: localhost 55432.
- Existing migration: `d9e63f2a718b`.

Both PostgreSQL containers retained their identities and
runtime state during J.2B. The development database was not
connected to by the test wrapper.

All 15 isolated public-table row counts matched their initial
values after fixture cleanup. Student-owned records were empty
and the 43 seeded learning resources remained.

These checks are not complete physical database checksums.

The signing key used during signed integration tests was
generated temporarily within the test process. No production
key was configured.

## 8. Development corrections and warnings

- J.1 initially stopped because the wrapper expected TAP output
  while Node.js used its default spec reporter. All 13 in-memory
  API-client tests had passed and no source was written.
- J.1-R1 explicitly selected TAP and completed the full regression.
- Existing Starlette TestClient/httpx deprecation warnings remain.
- Windows Git line-ending normalization warnings remain.
- Some non-live browser navigation tests emitted proxy connection
  errors with FastAPI offline; their assertions passed.
- The J.2B pasted source diff was partially truncated, but the
  individual test outcomes, final hashes and preservation results
  were present.

## 9. Remaining acceptance responsibilities

M9.6.3 and later milestones must implement and verify:

- Separate scheduling-start and confirmation lead-time policy.
- Accepted-plan composition and preservation of protected blocks.
- Exactly-once effort application and progress lineage.
- No-op prevention.
- Transactional plan, revision, progress and receipt persistence.
- Authenticated explicit acceptance HTTP operation.
- Receipt-specific authentication and replay handling.
- Final pre-write freshness checks.
- Student confirmation and cancellation in React.
- Full PostgreSQL acceptance concurrency and rollback verification.
- Final regression, documentation and model reconciliation.

The current foundation is not authorization to enable persistence
before these safeguards are implemented.

## 10. Evidence boundary and formal review

The 1122 passing cases support a scoped local technical
foundation claim, not completion of the entire TimeWise product.

This record does not establish exhaustive cross-endpoint
interleavings, production OIDC login, public cloud deployment,
live browser-to-PostgreSQL acceptance, independent-user testing,
formal FA-owner approval or updated Visual Paradigm diagrams.

The original Architectural Release evidence remains historical.

Related documentation:

- [Recovery acceptance design](FA2_RECOVERY_ACCEPTANCE_DESIGN.md)
- [API contract matrix](API_CONTRACT_MATRIX.md)
- [Model-to-code traceability](model-traceability.md)
- [Architectural Release test plan](../testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md)
- [ADR-001](ADR-001-layered-modular-monolith.md)
