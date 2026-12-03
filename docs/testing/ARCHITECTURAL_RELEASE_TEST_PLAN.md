# TimeWise — Architectural Release Test Plan (Working Baseline)

> **S25 execution update (November 17, 2026):** See [S25 validation evidence](../architecture/S25_VALIDATION_2026-11-17.md). The earlier `de5af28` checkpoint and its pending statements are historical; 417 backend tests passed (14 skipped), the build passed and 43 Playwright tests passed. FA1 edit persistence was checked against the local database. This is not formal team or independent-user acceptance.

> **M9 execution update (November 24, 2026):** The subsequent FA2 adaptive recovery-preview checkpoint passed standard backend, API-client, non-live browser, production-build and dedicated PostgreSQL recovery verification. See the M9 validation section below. The November 17 Architectural Release baseline remains historical; this update is not formal team or independent-user acceptance.

> **M9.6.2 execution update (November 25, 2026):**
> Standard backend: 1012 passed, 24 skipped. Nine separate
> isolated PostgreSQL cases passed, including four actual
> cross-endpoint concurrency cases. Frontend API client:
> 26 passed; non-live Chromium: 75 passed; build: passed.
> See [foundation validation](../architecture/FA2_RECOVERY_FOUNDATION_VALIDATION.md).
> These are scoped local technical results, not formal product
> acceptance.

> **Current M9.6.8 execution update (November 25, 2026):**
> All 1198 established regression cases passed freshly.
> The production build and separate live FA2 recovery journey
> also passed at `f404e88`. See the final validation section
> and [FA2 completion record](../architecture/FA2_M9_COMPLETION_2026-11-25.md).

**Checkpoint:** November 17, 2026
**Reference:** clean `develop` at `de5af28eb0b6f81305e31d96d673d4ac5e4f12ea`
**Coordinator:** To be confirmed by the team; FA owners provide case-specific evidence.
**Status:** Test-plan baseline, **not a signed-off acceptance report**.

## 1. Purpose and acceptance boundary

Define how the team verifies implemented functional-area workflows, API contracts, student ownership, time-zone handling, persistence and error states. The Capstone Report should summarize **executed** results, while this plan records the scenarios and where their evidence is stored. An authored test is not a passing test; source integration is not live database acceptance.

Out of scope as completed features: production AWS deployment, live OIDC/PKCE login, full PDF extraction, manual study-block adjustment, autonomous plan replacement, reminder delivery, machine-learned embeddings and longitudinal adherence analytics. Historical reporting, read-only recovery previews and explicit transactional recovery acceptance are implemented and locally validated through M9.6.8.

## 2. Test environment and safety

- **Local browser:** React/Vite frontend with the documented FastAPI proxy configuration; never put a demo bearer token in committed React source.
- **Backend:** Python/pytest against isolated fixtures; `python -m pytest -q` from `backend/`.
- **Database:** PostgreSQL 18 for approved integration tests only; review Alembic heads, fixtures and backup before migrations. Do not migrate, truncate or reset `timewise_dev` merely to run this plan.
- **Frontend:** `npm --prefix frontend run build` and the Playwright suite with its documented server/test configuration. Mocked API tests must be labelled **mocked**.
- **Privacy/security:** Use synthetic student records and no live credentials or private academic data in evidence screenshots.

## 3. Case matrix

| ID | Workflow | Expected outcome | Evidence status at checkpoint |
| --- | --- | --- | --- |
| FA1-01 | Save and reload a course | Same student retrieves course; another student cannot access it | Course API/backend test coverage exists; live cross-FA run pending |
| FA1-02 | Create, edit and confirm an assessment | Assessment persists after refresh; confirmation gates FA2 intake | Implemented; edit persisted after local browser refresh; backend confirmation/handoff regression passed; independent end-to-end handoff sign-off pending |
| FA1-03 | Upload, extract, review and confirm PDF candidate | Candidate is corrected and explicitly confirmed before scheduling | **Planned, not implemented** |
| FA2-01 | Rank tasks and explain scores | Deterministic contribution reasons and stable priority order | Backend tests implemented and part of passing isolated suite |
| FA2-02 | Allocate feasible time | No scheduled block overlaps confirmed commitments or exceeds deadline/capacity | Backend tests implemented; historical PostgreSQL evidence exists |
| FA2-03 | Generate, reload and regenerate a persistent plan | Saved blocks, priority reasons and allocations persist after F5 | Historical November 9 single-student PostgreSQL/browser demonstration; new full scenario pending |
| FA2-04 | Missed-session adaptive recovery and manual adjustment | Recovery respects availability and student decisions | **Core recovery technically validated:** explicit reporting, preview, acceptance, transactional persistence and live integration passed in M9.6.8; manual adjustment remains separate |
| FA3-01 | Dashboard uses saved courses, tasks and plan | Values match APIs, not hardcoded sample data | Mocked Playwright cases passed in the S25 43-test browser suite; independent real-data acceptance pending |
| FA3-02 | Missing plan and API failure | Accessible empty, error and partial-data states | Mocked Playwright cases passed in S25 |
| FA3-03 | Seven-day heatmap and responsive views | Scheduled-minute totals split across midnight; no horizontal overflow at phone/tablet/desktop | Mocked Playwright cases passed in S25 |
| FA3-04 | Completed-session adherence/reminders | Persisted completion records and actual delivery | **Planned, not implemented** |
| FA4-01 | Request relevant resources | Typed authenticated response, deterministic ranking and source URLs | Backend test coverage exists; live browser/PostgreSQL evidence pending |
| FA4-02 | Unmatched topic | Explicitly identified general fallback, not fabricated personalized match | Backend test coverage exists; live browser/PostgreSQL evidence pending |
| FA4-03 | Save feedback and reload | Student-scoped feedback persists, no duplicate per resource | Backend regression passed; local PostgreSQL returned 1 saved feedback item; independent browser acceptance pending |
| SEC-01 | Student authorization isolation | Missing/invalid token rejected; cross-student IDs hidden | Backend security coverage exists; production IdP setup not complete |
| DB-01 | Apply FA4 migration in safe test database | Schema at `a4f7c2e91b3d`, active curated catalogue available | PASS in backed-up local `timewise_dev`; migrated to head with 43 learning resources; not production deployment |
| SYS-01 | FA1 → FA2 → FA3/FA4 demonstration | A confirmed assessment drives real plan, dashboard and resource context | Partial: assessment edit/refresh and saved feedback retrieval observed; latest saved plan has 0 blocks. Full nonzero-block linked student journey and independent-user acceptance pending |

## 4. Reported verification history (not newly rerun by this plan)

- **November 9 M8:** single development-student live React → FastAPI → PostgreSQL generation and F5 recovery, 120 minutes/two blocks; previously reported backend/Playwright regressions. This does not substitute for FA1/FA3/FA4 acceptance.
- **November 12 S24:** 354 passing backend tests and 14 skipped; separate isolated PostgreSQL identity-mapping test against `timewise_s23_test`.
- **November 17 source review:** an isolated backend suite reported **395 passed, 14 skipped**. This source dump includes **19 defined FA3 Playwright cases**; **no new passing browser run** is established here.
- **PostgreSQL caution:** earlier isolated SQLite migration evidence does not establish that the FA4 schema migration has been run on any protected or production PostgreSQL database.

## 5. Execution log and traceability

For each executed case, record: **case ID, tester, date/time, source commit, environment/database, command or UI steps, expected result, actual result, pass/fail/skip, screenshot/log location, and Jira issue**. Keep private tokens, student identifiers and production credentials out of shared evidence.

| Checkpoint | Outcome | Evidence link / owner |
| --- | --- | --- |
| Backend regression at `de5af28` | Previously reported: 395 passed, 14 skipped | Attach preserved output / Nawaf or test coordinator |
| FA3 mocked Playwright at `de5af28` | Historical source-only baseline; newer S25 browser suite passed 43/43 (includes FA3 mocked tests) | S25 local output / Nawaf |
| Frontend production build at `de5af28` | New S25 Vite production build passed (48 modules) | S25 local output / Nawaf |
| FA4 browser + PostgreSQL feedback round trip | One feedback record retrieved from local PostgreSQL; full independent browser scenario pending | S25 local output / Zain review pending |
| FA1 persisted assessment flow | Assessment edit persisted after local refresh; FA2 task handoff covered by backend regression; owner acceptance pending | S25 local output / Marcel review pending |
| Full workflow, model and report sign-off | **Pending** | Team / release coordinator |

## 6. Acceptance criteria and ownership

- All claims in the Capstone Report must be reproducible and bounded to the tested environment; no skipped test is a pass.
- FA owners validate their workflow, identify deferred requirements and attach reproducible evidence to the existing Jira issues.
- Cross-functional student-owned data must be consistent through the shared APIs; do not confuse a UI preview or mock with server persistence.
- A coordinator reviews results and reconciles them with the Visual Paradigm models before any final acceptance declaration.

## M9 validation update - November 24, 2026

**Branch:** `feature/m9-fa2-adaptive-recovery`.

**Source checkpoint:** `bde58f5d0d05c5c7bedfd6470f31950b4df1ba93` plus eight validated pending source/test files.

**Scope:** Read-only adaptive recovery preview, persistent historical session reporting and regression preservation. This record does not establish production readiness, formal team acceptance or independent-user acceptance.

### Executed validation

| Checkpoint | Result | Evidence boundary |
| --- | --- | --- |
| M9.5.5E.5B-R1 | 1 passed, 1 warning (2.83 seconds) | Real FastAPI/PostgreSQL integration using disposable test database |
| M9.5.5E.5C | 753 passed, 16 skipped, 1 warning (16.50 seconds) | Standard backend suite; PostgreSQL opt-in cases disabled |
| M9.5.5E.5C | 22 passed, 0 failed, 0 skipped | Frontend history/reporting/recovery API-client tests |
| M9.5.5E.5C | Production build passed (1.96 seconds) | Vite production compilation |
| M9.5.5E.5C | Initial browser run: 68 passed, 3 failed | Existing responsive test lacked API fixtures |
| M9.5.5E.5C-R1 | Focused responsive run: 3 passed | API fixtures added; existing assertions preserved |
| M9.5.5E.5C-R1 | Full non-live browser run: 71 passed | Includes all nine recovery tests and all three responsive tests |
| M9.5.5E.5D | Source audit passed | Eight pending source hashes and whitespace checks verified |

The consolidated passing inventory is 847 test cases across these distinct test groups (753 standard backend + 1 real recovery integration + 22 API-client + 71 non-live browser cases). Focused reruns and recovery-specific subsets are not counted twice.

One of the 16 opt-in backend skips was separately executed successfully as the recovery integration test. The remaining 15 opt-in cases were not rerun during this checkpoint. The two stateless live browser API cases were excluded from the 71-test non-live run.

### FA2 recovery integration evidence

- Disposable PostgreSQL 18 container: `timewise-fa2-recovery-pg`.
- Database: `timewise_fa2_recovery_test`.
- Alembic revision: `d9e63f2a718b`.
- Authenticated plan generation persisted three 60-minute study blocks.
- An unreported past session produced a review-required result.
- A confirmed 30-minute partial-session report persisted and was retrievable using a new database session.
- Exact report retries were idempotent; conflicting retries were rejected.
- Recovery proposed 30 minutes of new study effort and protected 120 minutes in two future sessions.
- Repeated previews left saved plans, tasks and revision history unchanged.
- Another student's access to reports and recovery proposals was rejected.
- All ten inspected fixture tables were empty before and after execution.
- The development and isolated PostgreSQL container identities and running state were preserved.

### Browser recovery evidence

The recovery preview tests cover explicit request initiation, ready/partial/needs-review states, proposal reconciliation, rejection of unsafe or unrelated responses, retry handling, revision-switch invalidation and successful-report invalidation.

The responsive tests verified the existing Study Plan form at 375px, 768px and 1440px after adding isolated API fixtures. No application layout or safety mechanism was modified to obtain these passes.

### Known limitations and follow-up

- Starlette TestClient emitted a dependency deprecation warning; dependencies were not upgraded as part of M9 validation.
- Some existing navigation tests emitted proxy connection-refused messages with the live backend intentionally offline. Their assertions passed; complete fixture isolation remains a testing improvement.
- Windows Git line-ending normalization warnings were observed; tracked and untracked whitespace checks passed.
- Browser fixtures do not establish a full live browser-to-PostgreSQL recovery journey.
- Recovery preview is not acceptance. A future acceptance transaction must revalidate current inputs, reports, ownership and revision/proposal freshness.
- The response-schema handling of proposal identity in review-required states remains a defensive-hardening opportunity; the existing endpoint emits a null proposal identifier.
- Manual overrides, accepted-plan persistence, automatic recovery policies, independent-user testing and complete live cross-FA acceptance remain outstanding.

Relevant tests: `backend/tests/infrastructure/test_fa2_recovery_preview_pg.py`, `frontend/src/services/planningApi.recovery.test.mjs`, `frontend/e2e/study-plan-recovery-preview.spec.js` and `frontend/e2e/study-plan-responsive.spec.js`.

## M9.6.2 - Foundation execution evidence

| Checkpoint | Actual result | Evidence scope |
| --- | --- | --- |
| J.1-R1 | 1012 backend passes, 19 skips | Standard suite, before additional PostgreSQL variants |
| J.1-R1 | 26 API-client passes | Existing API contracts and four token-compatibility cases |
| J.1-R1 | Production build passed | React/Vite compilation |
| J.1-R1 | 75 non-live Chromium passes | Browser regression, including four token-compatibility cases |
| J.2A | 5 PostgreSQL passes | Signed/unsigned recovery and independent student locking |
| J.2B | 9 PostgreSQL passes in 9.20 seconds | Previous five cases plus four cross-endpoint cases |
| J.2B | 1012 passes, 24 skips, one warning in 19.00 seconds | Final standard backend regression |

Consolidated passing cases: **1122**.

This total counts 1012 standard backend cases, nine separately
executed PostgreSQL cases, 26 API-client cases and 75 non-live
Chromium cases. Earlier subsets and focused reruns are not counted
again. Fifteen other opt-in PostgreSQL cases and two live browser
cases remain excluded.

### Verified concurrency scenarios

| Evidence ID | Scenario | Result |
| --- | --- | --- |
| FA2-FND-01 | Report submission before recovery preview | PASS: waiting preview observes committed progress |
| FA2-FND-02 | Recovery preview before task update | PASS: pre-update proposal becomes stale after commit |
| FA2-FND-03 | Task update before recovery preview | PASS: updated evidence is bound and reconstructed |
| FA2-FND-04 | Regeneration before historical preview | PASS: superseded revision cannot issue a token |
| FA2-FND-05 | Commit and rollback lock release | PASS: waiting transaction acquires lock |
| FA2-FND-06 | Different student transactions | PASS: distinct student rows can be locked simultaneously |

The cross-endpoint tests observe actual PostgreSQL blocking
through `pg_blocking_pids()` while executing the real FastAPI
endpoints, repositories and production locking helper.

### Remaining acceptance verification at the historical M9.6.2 checkpoint

- Confirmation lead-time and scheduling-start policy.
- Accepted-plan composition preserving protected sessions.
- Exactly-once progress application and repeated recovery cycles.
- Historical report lineage and retained-session aliases.
- Atomic plan/revision/progress/receipt persistence and rollback.
- Acceptance retry, expiry and concurrency behavior.
- Explicit React confirmation and cancellation.
- Complete live recovery acceptance and cross-FA student journey.
- Independent-user validation, formal FA-owner review and deployment.

These cases remain pending. The foundation tests do not establish
that recovery acceptance has already been implemented.

## M9.6 final validation update - November 25, 2026

**Validated commit:** `f404e880e61ff27076c5da908051724df9dcc024`

The following results supersede the earlier foundation-only
verification status, while preserving all dated test history.

| Checkpoint | Executed result |
| --- | --- |
| M9.6.7A-R1 | 13 real PostgreSQL tests passed |
| M9.6.8A | Separate live browser-to-database recovery journey passed |
| M9.6.8B standard backend | 1077 passed, 28 skipped, 1 warning; 26.17 seconds |
| M9.6.8B PostgreSQL | 13 passed, 1 warning; 13.06 seconds |
| M9.6.8B API client | 28 passed; no failures or skips |
| M9.6.8B Chromium | 80 passed; approximately 1.4 minutes |
| M9.6.8B production build | Passed; 51 modules transformed |
| M9.6.8B overall | 1198 fresh passes; zero failures; 141.73 seconds elapsed |

Thirteen standard opt-in skips were executed separately.
Fifteen other opt-in backend cases and two legacy live browser
API cases were outside the final regression inventory.

The additional live recovery journey is recorded separately
and is not counted in the 1198 automated regression cases.

PostgreSQL validation covered complete and partial acceptance,
duplicate concurrent requests, injected rollback, exact retry
after expiry, canonical historical report aliases and repeated
recovery from 180 to 150 to 130 remaining minutes.

The live browser demonstrated review-required recovery,
confirmed reporting, cancellation, explicit acceptance,
academic effort refresh and persistence after reload.

Independent database inspection confirmed 150 remaining and
scheduled minutes, two historical revisions, one committed
report and an acceptance receipt.

The isolated PostgreSQL migration remained `d9e63f2a718b`.
All 15 isolated table counts and both container identities
were preserved. No development database connections or
migrations occurred.

Known nonblocking warnings include TestClient dependency
deprecation and offline-navigation proxy messages.

Independent-user validation, native model approval and a
complete live cross-FA journey remain separate responsibilities.

See [FA2 completion record](../architecture/FA2_M9_COMPLETION_2026-11-25.md).
