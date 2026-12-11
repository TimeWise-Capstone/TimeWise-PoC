# TimeWise - FA2 M9 Technical Completion Record

**Project:** Sheridan College INFO 49635 - TimeWise Capstone

**Functional area:** FA2 - Scheduling and Adaptive Recovery

**Date:** November 25, 2026

**Status:** Core FA2 recovery implementation and local technical
validation complete. Formal requirements and team acceptance,
model reconciliation and branch integration remain separate.

## 1. Validated source baseline

- Branch: `feature/m9-fa2-adaptive-recovery`
- Commit: `f404e880e61ff27076c5da908051724df9dcc024`
- Git tree: `d63e512efab135e85761cd5e9341d3ef6cca1b9a`
- Working tree at validation: clean
- Local and remote synchronization: verified
- Isolated database migration: `d9e63f2a718b`

These identifiers refer to the source validated by M9.6.8A/B.
Subsequent documentation-only commits do not change that
tested implementation baseline.

## 2. Completed core implementation

- Student-owned academic tasks and scheduling constraints.
- Deterministic priority scores and contribution explanations.
- Feasible persistent study-plan generation and retrieval.
- Immutable historical revision access.
- Explicit historical session reporting.
- Explainable read-only recovery previews.
- Ready, partial and review-required outcomes.
- Protected active and future study sessions.
- Authenticated, expiring proposal references.
- Explicit student-confirmed recovery acceptance.
- Transaction-safe freshness reconstruction and persistence.
- Exactly-once remaining-effort reconciliation.
- Durable acceptance receipts and retained-session lineage.
- Exact successful retries and refreshed React saved-plan state.

Recovery is not autonomous plan replacement.

## 3. Milestone and commit traceability

| Milestone | Evidence |
| --- | --- |
| M9.6.1 | Original FA2 recovery acceptance design |
| M9.6.2 | `349d7a1` - authenticated proposal foundation and shared locking |
| M9.6.3 | `287398a` - accepted-plan composition and progress |
| M9.6.4 | `4079efc` - transactional persistence and lineage |
| M9.6.5 | `a10dc47` - authenticated acceptance API |
| M9.6.6 | `0784a34` - explicit React confirmation |
| M9.6.7 | `f404e88` - real PostgreSQL acceptance validation |
| M9.6.8 | Live integration and final complete regression passed |
| M9.6.9 | Documentation and traceability reconciliation |

## 4. Architecture and requirements correspondence

The existing four-layer modular monolith is preserved.

| Acceptance invariants | Implementation and verification evidence |
| --- | --- |
| A01-A02: confirmation and ownership | Authenticated API, strict confirmation, foreign-student rejection and live cancellation/acceptance |
| A03-A06: proposal identity and freshness | HMAC-SHA256 references, canonical fingerprints, current-plan eligibility, trusted server time and reconstruction |
| A07-A09, A11: safe composition | Ready/partial results, protected blocks, same plan identity, consistent allocations and archived revision preservation |
| A10: progress lineage | Canonical retained-session reports, absolute effort reconciliation, repeated recovery and unsafe-regeneration guard |
| A12-A13: transaction and concurrency | Shared student-row locking, actual PostgreSQL cross-endpoint blocking, duplicate concurrent acceptance and injected rollback |
| A14-A15: retries and failure preservation | Durable receipt, exact retry after expiration, conflict rejection and transaction rollback |

This table records grouped technical evidence. It does not assert
that every original RA verification case was individually executed
as a separate live browser or PostgreSQL case.

Relevant implementation sources:

- `backend/app/api/v1/recovery_preview.py`
- `backend/app/api/v1/recovery_preview_schemas.py`
- Recovery modules in `backend/app/application/planning/`
- `backend/app/infrastructure/recovery_acceptance.py`
- `backend/app/infrastructure/student_transaction_lock.py`
- Study-plan and session-report repositories
- `frontend/src/components/StudyPlanRecoveryPreview.jsx`
- `frontend/src/components/StudyPlanHistory.jsx`
- `frontend/src/components/StudySessionProgress.jsx`
- `frontend/src/pages/TaskPriority.jsx`
- `frontend/src/services/planningApi.js`

No separate recovery microservice or acceptance-specific
database migration was introduced.

## 5. Final regression results

All four established regression groups were freshly executed
against the same committed baseline in M9.6.8B.

| Suite | Passed | Scope |
| --- | ---: | --- |
| Standard backend | 1077 | Standard automated regression; 28 opt-in skips |
| Real PostgreSQL | 13 | Isolated FA2 integration and locking |
| Frontend API client | 28 | History, reporting and recovery contracts |
| Chromium | 80 | Complete non-live browser regression |
| Total | 1198 | Zero failures across executed suites |

Frontend production build: PASS; 51 modules transformed.

Total regression elapsed time: 141.73 seconds.

Thirteen of the 28 standard opt-in skips were separately
executed successfully. The other fifteen opt-in backend cases
and two legacy live browser API cases were not rerun.

M9.6.8A separately passed a live recovery journey on the same
source baseline. That journey is not added to the 1198 total.

Relevant automated tests:

- `backend/tests/infrastructure/test_recovery_acceptance.py`
- `backend/tests/infrastructure/test_fa2_recovery_preview_pg.py`
- `backend/tests/infrastructure/test_student_transaction_lock_pg.py`
- `frontend/src/services/planningApi.recovery.test.mjs`
- `frontend/e2e/study-plan-recovery-preview.spec.js`

## 6. Verified recovery scenarios

### Complete acceptance

Original remaining effort: 180 minutes.
Confirmed completed effort: 30 minutes.
Accepted remaining and scheduled effort: 150 minutes.

Two protected future sessions were preserved.
The original historical revision remained intact.

### Partial acceptance

Remaining required academic effort: 150 minutes.
Scheduled effort: 130 minutes.
Explicit unallocated effort: 20 minutes.

Insufficient capacity did not silently reduce the required
academic effort.

### Repeated recovery and lineage

Remaining effort changed from 180 to 150 to 130 minutes
across two accepted recovery cycles.

Historical aliases of a retained session resolved to one
canonical committed report. Previously reconciled progress
was not deducted twice.

### Concurrent acceptance and rollback

Two concurrent submissions of the same confirmed proposal
returned the same accepted revision without duplicate writes.

A deliberately injected failure after repository writes
demonstrated complete PostgreSQL transaction rollback.

Other PostgreSQL concurrency tests observed actual blocking
between relevant endpoints through independent connections.

The duplicate-acceptance case verifies concurrent request
outcomes; it does not independently observe the exact blocking
relationship between those particular acceptance requests.

## 7. Live integrated student journey

M9.6.8A exercised actual Chromium, React, the authenticated
Vite proxy, FastAPI and isolated PostgreSQL without API mocks.

The journey verified:

1. Review-required recovery for an unreported elapsed session.
2. Explicit reporting of 30 completed minutes.
3. Recovery preview and cancellation without acceptance.
4. Explicit student-confirmed acceptance.
5. Refreshed academic effort and saved schedule.
6. Persistent state and revision history after browser reload.

Independent PostgreSQL inspection confirmed:

- 150 remaining academic minutes.
- 150 scheduled minutes.
- Two historical revisions.
- One committed progress report.
- Original revision and protected sessions preserved.
- Durable acceptance receipt present.

Temporary application processes were stopped.
The generated UUID-scoped fixture was removed.

All 15 isolated table counts and the existing migration were
preserved. Both PostgreSQL containers remained intact.
The development database was not accessed.

## 8. Known limitations and remaining responsibilities

- Manual study-block movement and conflict resolution remain
  separate capabilities; reconcile their approved requirement scope.
- Recovery requires explicit confirmation and is not autonomous.
- Five-minute token validity and a one-minute extra scheduling
  margin are documented PoC policy choices.
- The browser retains the current proposal reference in memory.
  Reloading retrieves authoritative saved state, not the previous
  in-memory confirmation token.
- Late reports on independently superseded historical plans do
  not automatically reconcile into unrelated current plans.
- Ordinary regeneration has a guard against discarding relevant
  unreconciled progress from the current recovered plan.
- Production signing-key storage and rotation require review.
- Framework-level validation error redaction, cache-header
  coverage and finer-grained unexpected-error classification
  remain hardening opportunities.
- Existing nonblocking dependency deprecation and offline
  navigation-proxy warnings remain testing improvements.
- Independent-user acceptance, production browser sign-in,
  cloud deployment and a complete live cross-FA student journey
  are not established by this technical completion record.

## 9. Integration and formal acceptance

The feature branch remains subject to team pull-request review
and integration into `develop`.

Reconcile the approved requirements, authoritative Visual
Paradigm diagrams, Jira work items and Capstone Report
with the current implementation and executed evidence.

No team approval, Jira transition, VPository commit or
develop merge is claimed by this record.

## 10. Supporting documentation

- [Recovery acceptance design](FA2_RECOVERY_ACCEPTANCE_DESIGN.md)
- [Recovery foundation validation](FA2_RECOVERY_FOUNDATION_VALIDATION.md)
- [API contract matrix](API_CONTRACT_MATRIX.md)
- [Model traceability](model-traceability.md)
- [Layered modular monolith ADR](ADR-001-layered-modular-monolith.md)
- [Test plan](../testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md)
- [Local development guide](../setup/LOCAL_DEVELOPMENT.md)
