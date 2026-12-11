# TimeWise — QA and Testing Approach

**Project:** TimeWise | INFO 49635 - Computer Science Capstone
**Jira:** TIM-61 (Define QA & Testing Approach), under TIM-19 (SUP-03 Quality Assurance & Reviews)
**Last updated:** December 8, 2026

This document describes how the team verifies TimeWise: which kinds of tests exist, when they
run, how regressions are handled and where evidence is recorded. Scenario-level cases and
historical results live in the
[Architectural Release Test Plan](ARCHITECTURAL_RELEASE_TEST_PLAN.md); formal test cases are
tracked in the Jira Test Plan project (TWTP). How to run each suite is in
[Local Development §11](../setup/LOCAL_DEVELOPMENT.md#11-run-automated-tests).

## 1. Principles

- A written test is not a passing test. Only executed results count as evidence.
- Skipped tests are reported as skipped, never as passed.
- Mocked tests are labelled as mocked. They prove UI behaviour against an API contract, not
  live persistence.
- Results are bounded to the commit and environment they ran on.
- Test data is synthetic. No real student data, live credentials or tokens in tests or evidence.

## 2. Test levels

| Level | What it checks | Tooling | Location | Needs backend/DB? |
| --- | --- | --- | --- | --- |
| Domain and application unit tests | Scoring, allocation, recovery, estimation and ranking rules in isolation | pytest | `backend/tests/` | No |
| API and integration tests | FastAPI routes, request validation, student ownership, persistence through SQLAlchemy | pytest + FastAPI TestClient on temporary SQLite | `backend/tests/` | No (SQLite fixtures) |
| Security and auth tests | Missing/invalid/expired tokens, wrong audience/issuer, cross-student isolation, self-registration rules | pytest with locally signed RS256 tokens and a stubbed JWKS | `backend/tests/test_production_student_auth.py`, `test_account_registration_api.py`, `test_security_boundaries.py` | No |
| PostgreSQL integration tests | Behaviour that depends on PostgreSQL (locking, concurrency, migrations) | pytest, opt-in switches | `backend/tests/infrastructure/*_pg.py`, `test_postgres_*.py` | Yes, isolated test database only. See [PostgreSQL test configuration](postgresql-integration-test-configuration.md) |
| Frontend API-client unit tests | Request building, error mapping and helpers in `frontend/src/services` | Node test runner | `frontend/src/services/*.test.mjs` | No |
| Browser end-to-end tests (mocked) | Pages, loading/empty/error states, responsive layout, accessibility roles | Playwright (Chromium), `page.route()` mocks | `frontend/e2e/*.spec.js` | No |
| Login gate and Auth0 flow (mocked) | PKCE redirect parameters, callback, sign-up account creation, signed-out redirect | Playwright against mocked Auth0, on a dev server with the login gate on | `frontend/e2e/auth.spec.js` | No |
| Live browser/API checks | Selected journeys against a real local backend | Playwright `@live` specs (`TIMEWISE_LIVE_API=1`) or a manual run | `frontend/e2e/planning-workflow.live.spec.js` | Yes |
| Production build | The frontend compiles with no errors or CSS warnings | `npm --prefix frontend run build` | n/a | No |
| Manual live identity check | Real Auth0 sign-up, login and sign-out against the team tenant | Manual, local backend in OIDC mode | Recorded in Jira (TIM-297, TIM-303) | Yes |
| Usability testing | Whether students can complete core tasks without help | Moderated sessions (see §5) | Planned | Yes |

## 3. When tests run

| Moment | Required checks |
| --- | --- |
| During development | The tests for the area being changed |
| Before opening a pull request | Full backend suite, frontend unit tests, full Playwright suite and the production build, on the branch rebased on the latest `develop` |
| Pull request review | Reviewer checks that new behaviour has tests and that the PR states its test results |
| After merging to `develop` | Integrated regression run by the test coordinator; results recorded against the `develop` commit |
| Before a release submission | Full regression on the release commit, plus live checks where the release claims them |

There is no hosted CI pipeline yet; these checks are run locally and their results are written
into the PR description or the Jira ticket.

## 4. Regression and defect handling

1. Whoever finds a failure records it in Jira as a **Bug** with the commit, environment, steps
   to reproduce, actual vs expected result and the failing output (for example TIM-323).
2. The bug is assigned to the owner of the affected area.
3. The fix is made on its own branch (`fix/...`) from the latest `develop`, with a test that
   would have caught it when practical.
4. The PR lists the bug key and the before/after test results.
5. After merge, the reporter re-runs the relevant suite and the full regression, and the bug is
   closed with a comment linking the PR and results.
6. A test that fails because its expectations are out of date (not because of a product defect)
   is updated in a separate, clearly described commit, so the history shows it was not hidden.

## 5. Usability testing approach (planned, not yet executed)

Purpose: check that the planner saves more effort than it costs (risk PRM-8) and that
explanations and reminders are understood and trusted (PRM-7, PRM-9).

- **Participants:** 3–5 students outside the team, using synthetic course data.
- **Format:** moderated think-aloud sessions of about 20 minutes, in person or by video call.
- **Tasks:**
  1. Create an account and sign in.
  2. Add a course and an assessment, and confirm it.
  3. Generate a study plan and explain why the top task is ranked first.
  4. Find today's study blocks and the busiest day on the workload heatmap.
  5. Change the reminder lead time and recognise an in-app reminder.
  6. Request learning resources for a task.
- **Measures:** task completion (yes / with help / no), time on task, errors, and a short
  post-session questionnaire (ease of use and trust in recommendations, 1–5 scale).
- **Evidence:** anonymised notes and results per participant, attached to the related Jira
  tickets. No recordings without consent.
- **Exit:** issues that block a task are logged as Jira bugs; other findings feed the backlog.

## 6. Evidence and traceability

For each executed check, record: case or suite, tester, date, commit, environment, command or
steps, expected vs actual result, pass/fail/skip counts, and where the output or screenshots are
kept. Link it from the Jira ticket. Scenario-level results go in the execution log of the
[test plan](ARCHITECTURAL_RELEASE_TEST_PLAN.md#5-execution-log-and-traceability);
model-to-code links go in
[model-traceability.md](../architecture/model-traceability.md).

## 7. Latest recorded baseline

December 8, 2026, clean `develop` at `1c34dbe` (local macOS run, mocked browser tests):

| Suite | Result |
| --- | --- |
| Backend (pytest) | 1382 passed, 53 skipped (opt-in PostgreSQL and environment-specific cases) |
| Frontend unit tests | 40 passed |
| Playwright | 102 passed, 2 skipped (`@live`) — 104 tests in 17 files |

This is a technical regression baseline, not formal team or independent-user acceptance.
