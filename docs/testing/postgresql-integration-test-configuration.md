# Isolated PostgreSQL Integration Test Configuration

## Purpose

This test-only maintenance accompanies the TimeWise Elaboration
Release corrective validation. It makes PostgreSQL integration
tests reproducible against dedicated test databases without
external source adaptations.

No production application behaviour or database migration was
changed by this maintenance.

## Execution contract

Integration tests remain explicitly opt-in. The application
database URL and the suite-specific test database URL must
identify the same dedicated database.

Use PostgreSQL with the psycopg driver, host 127.0.0.1,
an explicitly configured non-default port, a dedicated
database and username, and a non-empty password.

The ordinary development database and port 5432 are rejected.
URL query overrides and inherited PG-prefixed environment
variables are also rejected.

Provision a disposable database and migrate it to the current
Alembic head before running integration tests. The database
must contain no student records. Seeded reference learning
resources may remain present.

### Configuration profiles

| Suite | Explicit test URL variable | Database | Username |
|---|---|---|---|
| General PostgreSQL | TIMEWISE_PG_TEST_DATABASE_URL | timewise_pg_test | timewise_pg_test |
| FA2 recovery | TIMEWISE_FA2_RECOVERY_TEST_DATABASE_URL | timewise_fa2_recovery_test | timewise_fa2_test |
| FA2 locking | TIMEWISE_FA2_LOCK_TEST_DATABASE_URL | timewise_fa2_recovery_test | timewise_fa2_test |
| S23/S24 | TIMEWISE_S23_TEST_DATABASE_URL | timewise_s23_test | timewise_s23_test |

Set TIMEWISE_DATABASE_URL to the same URL as the selected
suite-specific variable.

Each group should run in a separately configured process.
Do not enable unrelated PostgreSQL groups against the same
database configuration.

### Existing execution gates

- General PostgreSQL: TIMEWISE_PG_TESTS=1
- FA2 recovery: TIMEWISE_FA2_RECOVERY_PG_TESTS=1
- FA2 locking: TIMEWISE_FA2_LOCK_PG_TESTS=1
- S23 concurrency: TIMEWISE_S23_PG_TESTS=1
- S24 external identity: TIMEWISE_S24_PG_TESTS=1
- Hybrid recommendations: TIMEWISE_HYBRID_TESTS=1
- Standalone real-model tests: TIMEWISE_RUN_MODEL_TESTS=1

Hybrid recommendation tests additionally require the general
PostgreSQL execution gate.

Real-model execution may retrieve the public embedding model.
TIMEWISE_MODEL_CACHE_DIR can designate an external cache.

The existing M9 concurrency test retains its separate
disposable-database contract.

Run pytest from the backend directory using the project's
existing Python environment and the desired test selection.
Leave unrelated opt-in gates disabled.

## Permanent fixture corrections

### FA2 temporal reporting

The recovery fixture synchronizes the repository reporting
clock with the simulated recovery clock. It verifies rejection
one second before the retained session ends and restores the
clock to the session-end boundary for valid reporting.

Original historical reporting and repeated recovery assertions
are preserved.

### S23 revision-aware cleanup

The concurrency fixture removes revision-scoped session reports,
historical blocks and plan revisions before removing the parent
plan. Additional cleanup is restricted to the synthetic fixture
owner and plan.

Production foreign-key constraints are unchanged.

### Shared safety helper

The test-only helper validates explicit URL configuration,
database identity, authenticated role, current schema,
migration head and absence of student data.

Sixteen offline safety tests cover accepted configuration,
rejected configuration and prevention of a connection attempt
when the target is invalid.

The helper is not a replacement for disposable database
provisioning or operating-system isolation.

## Validation evidence

Validation date: 2026-12-07.

Production candidate:
ba95143f5a00ed18d701898906f1e085287280ad

Shared develop baseline:
5964cf550beec659a7e9b617f048e2134f32e5e7

Verified migration head: e4b8a2c6f1d3.

Final regression checkpoint: VR.10.3F.2C.6D.

| Validation group | Passing scenarios |
|---|---:|
| Standard backend | 1366 |
| New offline safety tests | 16 |
| General PostgreSQL and real-model tests | 36 |
| FA2 recovery and transaction locking | 14 |
| S23/S24 integration | 2 |
| Previously verified unchanged M9 concurrency | 1 |
| Total distinct scenarios with passing evidence | 1435 |

A total of 1434 scenarios passed during the final maintenance
regression. One unchanged M9 scenario carries forward its
previous passing evidence.

All newly provisioned integration databases passed table-count
reconciliation. No unexpected PostgreSQL connections were
recorded. All 19 modified or newly created test-source hashes
were verified.

The earlier 101 evidence files were preserved, and 15 new
regression evidence files were hash-verified.

The previous six supplemental TIM-313 PostgreSQL security
checks remain separate from the distinct test inventory.

Historical fixture failures and their passing retests remain
preserved in the external validation evidence.

## Limitations

Passing the complete test inventory does not establish complete
source-code coverage, full requirements compliance, independent
user acceptance or production readiness.

The final regression was performed against the validated
production candidate plus the exact test-only working-tree
changes recorded in its evidence manifest.
